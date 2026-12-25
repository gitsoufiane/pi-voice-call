import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { appendFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { getAgentDir, type ExtensionAPI, type ExtensionContext } from "@earendil-works/pi-coding-agent";
import { DEFAULTS, isRisky, parseSetting, spokenResult, spokenResults, type Settings } from "./text.ts";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const HOME = process.env.PI_CALL_HOME || path.join(homedir(), ".local/share/pi-voice-call");
const PYTHON = process.env.PI_CALL_PYTHON || path.join(HOME, "venv/bin/python");
const ENGINE = path.join(ROOT, "engine/local_engine.py");
const WIDGET = "voice-call";
// Spoken progress only for long tasks: frequent notes made the voice announce "done" too early.
const PROGRESS_AFTER_MS = 20_000;
const PROGRESS_EVERY_MS = 60_000;
const SILENT_CALL_MS = 15 * 60_000; // a forgotten call must not keep the microphone open
const ASLEEP_MS = 60_000; // a one-second timer this late means that the computer slept
const SPEECH_RULES = `A voice call is active. Messages that start with "[voice]" were transcribed from speech and can contain mistakes.
Do not treat speech as approval for a destructive or irreversible step: ask the user to type the approval.
When asked to open or do something in a web browser or an app, use your browser or computer control tools so you can see the result and continue there. Do not only launch it.
End your answer with one or two short plain sentences that can be read aloud.`;

export type EngineEvent =
  | { type: "ready"; load_s: number }
  | { type: "user_speaking"; on: boolean }
  | { type: "turn"; finished: boolean; probability: number }
  | { type: "speaking" }
  | { type: "speaking_result" }
  | { type: "say"; text: string; interrupted: boolean }
  | { type: "delegate"; text: string; kind: "task" | "interrupt" | "cancel" }
  | { type: "stats"; slow_frames: number; frames: number; paused: number; worst_ms: number }
  | { type: "error"; message: string };

const clock = (ms: number) => `${Math.floor(ms / 60_000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

export default function voiceCall(pi: ExtensionAPI) {
  let engine: ChildProcessWithoutNullStreams | undefined;
  let ctx: ExtensionContext | undefined;
  let muted = false;
  let status = "";
  let heard = "";
  let said = "";
  let waiting = false; // a delegated task has not produced its result yet
  let nextProgressAt = 0;
  let spoken = false; // the current run includes a spoken request, also after hanging up
  let cancelling = false; // Pi is still stopping
  let next: string[] = []; // requests heard while Pi is stopping
  let answers: string[] = []; // final answers of the current run
  let tool = ""; // the tool that Pi runs now
  let failure = ""; // why the last model reply failed
  let startedAt = 0;
  let activeAt = 0;
  let timer: NodeJS.Timeout | undefined;

  const settingsPath = path.join(getAgentDir(), "pi-voice-call.json");
  const settings = (): Settings => {
    if (!existsSync(settingsPath)) return { ...DEFAULTS };
    try {
      return { ...DEFAULTS, ...(JSON.parse(readFileSync(settingsPath, "utf8")) as Partial<Settings>) };
    } catch (error) {
      ctx?.ui.notify(`Voice call: using default settings, cannot read ${settingsPath}: ${String(error)}`, "warning");
      return { ...DEFAULTS };
    }
  };

  const log = (entry: object) => {
    const file = process.env.PI_CALL_LOG;
    if (file) appendFileSync(file, `${JSON.stringify({ at: Date.now(), ...entry })}\n`);
  };
  const send = (message: object) => {
    log({ sent: message });
    engine?.stdin.write(`${JSON.stringify(message)}\n`);
  };

  const draw = () => {
    if (!ctx?.hasUI) return;
    if (!engine) return ctx.ui.setWidget(WIDGET, undefined);
    ctx.ui.setWidget(WIDGET, [
      `● call ${clock(Date.now() - startedAt)}: ${muted ? "muted" : status}${waiting ? " · Pi is working" : ""}`,
      ...(heard ? [`  you: ${heard}`] : []),
      ...(said ? [`  voice: ${said}`] : []),
    ]);
  };

  function onDelegate(event: Extract<EngineEvent, { type: "delegate" }>) {
    heard = event.text;
    // "Stop talking" with no running task is for the voice only; Pi has nothing to change.
    if (event.kind === "interrupt" && !waiting && ctx?.isIdle()) {
      send({ type: "result", ok: true, text: "There was no running task." });
      return draw();
    }
    if (event.kind === "cancel") {
      const running = ctx && !ctx.isIdle();
      waiting = false;
      next = [];
      if (running) {
        cancelling = true;
        ctx?.abort();
      }
      send({ type: "result", ok: false, text: running ? "The task was cancelled." : "There was no running task." });
      return draw();
    }
    ask(event.text);
    draw();
  }

  function ask(text: string) {
    waiting = spoken = true;
    nextProgressAt = Date.now() + PROGRESS_AFTER_MS;
    // A message sent while Pi stops would be lost with the stopped run.
    if (cancelling) next.push(text);
    else if (ctx?.isIdle()) pi.sendUserMessage(`[voice] ${text}`);
    // Steering lets a correction reach Pi at once. The note stops a second request from replacing the first.
    else
      pi.sendUserMessage(
        `[voice] ${text}\n(Said while you work. Also finish and answer the earlier request, unless this replaces it.)`,
        { deliverAs: "steer" },
      );
  }

  function onEvent(event: EngineEvent) {
    log(event);
    if (event.type !== "stats") activeAt = Date.now();
    if (event.type === "ready") status = "listening";
    else if (event.type === "user_speaking") status = event.on ? "hearing you" : "listening";
    else if (event.type === "say") said = event.text;
    else if (event.type === "delegate") return onDelegate(event);
    else if (event.type === "error") ctx?.ui.notify(`Voice call: ${event.message}`, "error");
    pi.events.emit("voice-call:event", event);
    draw();
  }

  function start(context: ExtensionContext) {
    ctx = context;
    if (engine) return context.ui.notify("Already on a call. /call hangup ends it.", "warning");
    if (!existsSync(PYTHON)) return context.ui.notify(`The voice engine is not installed. Run: sh "${path.join(ROOT, "scripts/setup.sh")}"`, "error");
    const clips = process.env.PI_CALL_WAV?.split(path.delimiter).filter(Boolean);
    const model = process.env.PI_CALL_MODEL;
    const { wait, speed, voice } = settings();
    const child = spawn(
      PYTHON,
      [
        ENGINE,
        ...["--wait", String(wait), "--speed", String(speed), "--voice", voice],
        ...(model ? ["--model", model] : []),
        ...(clips?.length ? ["--wav", ...clips] : []),
      ],
      { stdio: "pipe" },
    );
    engine = child;
    muted = false;
    waiting = false;
    heard = said = "";
    startedAt = activeAt = Date.now();
    let tickAt = Date.now();
    clearInterval(timer);
    timer = setInterval(() => {
      const now = Date.now();
      const late = now - tickAt > ASLEEP_MS;
      tickAt = now;
      if (late || (!waiting && now - activeAt > SILENT_CALL_MS)) {
        hangup();
        ctx?.ui.notify(`Call ended: ${late ? "the computer was asleep" : "nobody spoke for 15 minutes"}.`, "info");
        return;
      }
      if (waiting && now >= nextProgressAt) {
        nextProgressAt = now + PROGRESS_EVERY_MS;
        send({ type: "progress", text: `Not finished yet. ${tool ? `Still running the ${tool} tool.` : "Pi is still thinking."}` });
      }
      draw();
    }, 1000);
    timer.unref();
    status = "loading the model";
    let lastError = "";
    child.stderr.setEncoding("utf8").on("data", (chunk: string) => (lastError = (lastError + chunk).slice(-500)));
    child.stdin.on("error", () => {}); // the exit handler reports the reason
    createInterface({ input: child.stdout }).on("line", (line) => {
      if (engine !== child) return;
      try {
        onEvent(JSON.parse(line) as EngineEvent);
      } catch (error) {
        ctx?.ui.notify(`Voice call: bad engine message: ${String(error)}`, "error");
      }
    });
    child.on("error", (error) => (lastError = error.message)); // could not start; "close" follows
    child.on("close", (code) => {
      if (engine !== child) return;
      engine = undefined;
      clearInterval(timer);
      if (code) ctx?.ui.notify(`Call ended (engine exit ${code}): ${lastError.trim().split("\n").at(-1)}`, "error");
      draw();
    });
    draw();
  }

  function hangup() {
    const child = engine;
    if (!child) return;
    send({ type: "end" });
    engine = undefined;
    clearInterval(timer);
    setTimeout(() => child.kill(), 2000).unref();
    draw();
  }

  function toggleMute() {
    if (!engine) return;
    muted = !muted;
    send({ type: "mute", on: muted });
    draw();
  }

  pi.registerCommand("call", {
    description: "Hands-free voice call: /call [hangup | mute | wait <s> | speed <x> | voice <id>]",
    handler: async (args, context) => {
      ctx = context;
      const action = args.trim();
      if (action === "hangup") return engine ? hangup() : context.ui.notify("Not on a call.", "warning");
      if (action === "mute") return toggleMute();
      if (!action) return start(context);
      const change = parseSetting(action);
      if (!change) return context.ui.notify("Use: /call wait 0.5-6, /call speed 0.8-1.8, or /call voice am_michael", "warning");
      writeFileSync(settingsPath, `${JSON.stringify({ ...settings(), ...change }, null, 2)}\n`);
      send({ type: "set", ...change });
      context.ui.notify(`Voice call: ${action}`, "info");
    },
  });

  pi.registerShortcut("ctrl+shift+m", { description: "Mute or unmute the voice call", handler: async () => toggleMute() });
  pi.registerShortcut("ctrl+shift+h", { description: "Hang up the voice call", handler: async () => hangup() });

  pi.on("before_agent_start", (event) => {
    if (!engine) return;
    return { systemPrompt: `${event.systemPrompt}\n\n${SPEECH_RULES}` };
  });

  // Pi does not ask before it runs commands, and speech can be misheard.
  pi.on("tool_call", async (event, context) => {
    if (!spoken || event.toolName !== "bash") return;
    const command = String((event.input as { command?: unknown }).command ?? "");
    if (!isRisky(command)) return;
    send({ type: "progress", text: "Not finished yet. Pi needs the user to confirm a risky command on the screen." });
    if (context.hasUI && (await context.ui.confirm("Voice request: run this command?", command))) return;
    return { block: true, reason: "The user did not confirm this command on the screen. Do not try it another way." };
  });

  pi.on("message_end", (event) => {
    const { message } = event;
    if (message.role !== "assistant") return;
    failure = message.stopReason === "error" ? (message.errorMessage ?? "") : "";
    if (message.stopReason !== "stop") return;
    answers.push(message.content.flatMap((part) => (part.type === "text" ? [part.text] : [])).join("\n"));
  });

  pi.on("tool_execution_start", (event) => void (tool = event.toolName));
  pi.on("tool_execution_end", () => void (tool = ""));

  pi.on("agent_settled", (event, context) => {
    ctx = context;
    const text = spokenResults(answers);
    answers = [];
    spoken = false;
    if (cancelling) {
      cancelling = false;
      const [first, ...rest] = next;
      next = [];
      // Pi is ready for a new message only after this event.
      if (first) setTimeout(() => ask([first, ...rest].join("\n")), 0);
      return draw();
    }
    // A task that was typed during the call is spoken too.
    if (!engine || (!waiting && !text)) return;
    waiting = false;
    const ok = !event.aborted && text.length > 0;
    send({ type: "result", ok, text: ok ? text : `The task did not finish. ${spokenResult(failure, 200)}`.trim() });
    draw();
  });

  pi.on("session_shutdown", () => hangup());
}
