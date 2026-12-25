import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { type TestContext, test } from "node:test";
import { fileURLToPath } from "node:url";

const dir = mkdtempSync(path.join(tmpdir(), "pi-voice-call-"));
process.env.PI_CODING_AGENT_DIR = dir;
process.env.FAKE_ENGINE_DIR = dir;
process.env.PI_CALL_PYTHON = fileURLToPath(new URL("./fake-engine.mjs", import.meta.url));
const { default: voiceCall } = await import("../src/index.ts");

const until = async (check: () => unknown) => {
  for (let i = 0; i < 400; i++) {
    if (check()) return;
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  assert.fail(`timed out: ${check}`);
};

/** A small Pi: records messages, and lets a test decide when a run ends. */
async function call(t: TestContext, { confirm = true } = {}) {
  writeFileSync(`${dir}/say`, "");
  writeFileSync(`${dir}/got`, "");
  const handlers = new Map<string, Function>();
  const state = { idle: true, aborted: false, messages: [] as { text: string; steer: boolean }[], notes: [] as string[], asked: 0, widget: [] as string[] };
  let command: any;
  const ctx = {
    hasUI: true,
    isIdle: () => state.idle,
    abort: () => (state.aborted = true),
    ui: {
      notify: (text: string) => state.notes.push(text),
      setWidget: (_: string, lines?: string[]) => (state.widget = lines ?? []),
      confirm: async () => (state.asked++, confirm),
    },
  };
  voiceCall({
    on: (name: string, handler: Function) => handlers.set(name, handler),
    registerCommand: (_: string, value: any) => (command = value),
    registerShortcut: () => {},
    events: { emit: () => {} },
    sendUserMessage: (text: string, options?: { deliverAs: string }) => {
      state.messages.push({ text, steer: options?.deliverAs === "steer" });
      state.idle = false;
    },
  } as any);
  const emit = (name: string, event: object = {}) => handlers.get(name)!(event, ctx);
  const hangup = () => command.handler("hangup", ctx);
  t.after(hangup);
  await command.handler("", ctx);
  await until(() => state.widget[0]?.includes("listening"));
  return {
    state, emit, hangup,
    say: (event: object) => appendFileSync(`${dir}/say`, `${JSON.stringify(event)}\n`),
    ask: (text: string, kind = "task") => appendFileSync(`${dir}/say`, `${JSON.stringify({ type: "delegate", text, kind })}\n`),
    answer: (text: string) => emit("message_end", { message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text }] } }),
    settle: async (aborted = false) => ((state.idle = true), emit("agent_settled", { aborted })),
    got: (type: string) => readFileSync(`${dir}/got`, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l)).filter((m) => m.type === type),
  };
}

test("a spoken request reaches Pi and its result is spoken", async (t) => {
  const c = await call(t);
  c.ask("count the files");
  await until(() => c.state.messages.length === 1);
  assert.deepEqual(c.state.messages[0], { text: "[voice] count the files", steer: false });
  await c.answer("Three files.");
  await c.settle();
  await until(() => c.got("result").length === 1);
  assert.deepEqual(c.got("result")[0], { type: "result", ok: true, text: "Three files." });
});

test("a second request during a task keeps both answers", async (t) => {
  const c = await call(t);
  c.ask("count the files");
  c.ask("open the page");
  await until(() => c.state.messages.length === 2);
  assert.ok(c.state.messages[1].steer);
  await c.answer("Three files.");
  await c.answer("Page open.");
  await c.settle();
  await until(() => c.got("result").length === 1);
  assert.equal(c.got("result")[0].text, "Three files.\nPage open.");
});

test("a request right after a cancel is not lost", async (t) => {
  const c = await call(t);
  c.ask("run the tests");
  await until(() => c.state.messages.length === 1);
  c.ask("stop", "cancel");
  c.ask("count the files");
  await until(() => c.state.aborted && c.state.widget[1]?.includes("count the files"));
  assert.equal(c.state.messages.length, 1);
  await c.settle(true);
  await until(() => c.state.messages.length === 2);
  assert.deepEqual(c.state.messages[1], { text: "[voice] count the files", steer: false });
  await c.answer("Three files.");
  await c.settle();
  await until(() => c.got("result").length === 2);
  assert.deepEqual(c.got("result").map((r) => r.text), ["The task was cancelled.", "Three files."]);
});

test("cancel without a task says so", async (t) => {
  const c = await call(t);
  c.ask("cancel that", "cancel");
  await until(() => c.got("result").length === 1);
  assert.equal(c.got("result")[0].text, "There was no running task.");
  assert.ok(!c.state.aborted);
});

test("a risky command from a spoken request needs a confirmation on the screen", async (t) => {
  for (const confirm of [true, false]) {
    const c = await call(t, { confirm });
    const run = (command: string) => c.emit("tool_call", { toolName: "bash", input: { command } });
    assert.equal(await run("rm -rf build"), undefined); // typed work is not touched
    assert.equal(c.state.asked, 0);
    c.ask("clean the folder");
    await until(() => c.state.messages.length === 1);
    assert.equal(await run("ls"), undefined);
    assert.equal((await run("rm -rf build"))?.block, confirm ? undefined : true);
    assert.equal(c.state.asked, 1);
    await c.hangup();
  }
});

test("typed work during a call is spoken too", async (t) => {
  const c = await call(t);
  await c.answer("Build passed.");
  await c.settle();
  await until(() => c.got("result").length === 1);
});

test("broken settings give a message and the defaults", async (t) => {
  writeFileSync(`${dir}/pi-voice-call.json`, "{");
  const c = await call(t);
  assert.match(c.state.notes.join(), /default settings/);
  writeFileSync(`${dir}/pi-voice-call.json`, "{}");
});

test("a failed task says why", async (t) => {
  const c = await call(t);
  c.ask("count the files");
  await until(() => c.state.messages.length === 1);
  await c.emit("message_end", { message: { role: "assistant", stopReason: "error", errorMessage: "Connection error.", content: [] } });
  await c.settle();
  await until(() => c.got("result").length === 1);
  assert.deepEqual(c.got("result")[0], { type: "result", ok: false, text: "The task did not finish. Connection error." });
});

test("the confirmation still applies after hanging up during the task", async (t) => {
  const c = await call(t, { confirm: false });
  const run = () => c.emit("tool_call", { toolName: "bash", input: { command: "rm -rf build" } });
  c.ask("clean the folder");
  await until(() => c.state.messages.length === 1);
  await c.hangup();
  assert.equal((await run())?.block, true);
  await c.settle();
  assert.equal(await run(), undefined);
});

test("an engine that cannot start gives a message and frees the call", async (t) => {
  const c = await call(t);
  await c.hangup();
  writeFileSync(`${dir}/broken`, "");
  const { spawnSync } = await import("node:child_process");
  const child = spawnSync(process.execPath, ["--input-type=module", "-e", `
    const { default: voiceCall } = await import(${JSON.stringify(new URL("../src/index.ts", import.meta.url).href)});
    let command; const notes = [];
    const ctx = { hasUI: true, isIdle: () => true, ui: { notify: (n) => notes.push(n), setWidget() {} } };
    voiceCall({ on() {}, registerShortcut() {}, registerCommand: (_, c) => (command = c), events: { emit() {} } });
    await command.handler("", ctx);
    setTimeout(() => console.log(notes.join()), 300);
  `], { env: { ...process.env, PI_CALL_PYTHON: `${dir}/broken` }, encoding: "utf8" });
  assert.match(child.stdout, /EACCES/, child.stderr);
});
