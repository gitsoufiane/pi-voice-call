"""Run VoiceChat on recorded speech; report speed, tool calls and replies."""

import json
import statistics
import time
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx_audio.audio_io import write as write_audio
from mlx_audio.stt.utils import load_audio
from mlx_vlm import load

MODEL = "mlx-community/NemotronLabs-VoiceChat-11B-4bit"
FRAME = 1280  # 80 ms at 16 kHz
OUT = Path(__file__).parent / "out"

TOOLS = [
    {
        "name": "send_to_pi",
        "description": "Send a task to Pi, the coding agent. Use it for anything about files, code, the project or the computer.",
        "parameters": {
            "type": "object",
            "properties": {"task": {"type": "string", "description": "The task as the user spoke it"}},
            "required": ["task"],
        },
    }
]

PROMPT = f"""You are the voice assistant of a coding agent named Pi. Be brief and clear.

Call a tool ONLY when the user's request matches a tool below. Otherwise answer directly.

You can use the following tools to assist the user if required:
<AVAILABLE_TOOLS>{json.dumps(TOOLS)}</AVAILABLE_TOOLS>

If you decide to call any tool(s), use the following format:
<TOOLCALL>[{{"name": "tool_name1", "arguments": "tool_args1"}}]</TOOLCALL>

The user will execute tool-calls and return responses from tool(s) in this format:
<TOOL_RESPONSE>[{{"tool_response1"}}]</TOOL_RESPONSE>

Based on the tool responses, respond to the user."""

TOOL_RESULT = "Pi finished. All 42 tests passed and nothing failed."


def inject(stream, text):
    """Add text to the model timeline, the same way the system prompt is added."""
    ids = stream.tokenizer.encode(text, add_special_tokens=False)
    embeds = stream.model.stt_model.embed_tokens(mx.array([ids], dtype=mx.int32))
    for i in range(len(ids)):
        stream._run_timeline_step(embeds[:, i : i + 1], generate_channels=False, decode_audio=False)


def run(voicechat, wav, silence_seconds):
    stream = voicechat.create_streaming_session(system_prompt=PROMPT, seed=0, profile=True)
    speech = np.array(load_audio(str(wav), sr=16_000)).squeeze()
    audio = np.concatenate([speech, np.zeros(int(16_000 * silence_seconds), dtype=np.float32)])
    speech_end = len(speech) / 16_000
    heard, said, call, reply = "", "", "", []
    first_voice, injected_at, inject_ms = None, None, None
    for offset in range(0, len(audio) - FRAME + 1, FRAME):
        now = (offset + FRAME) / 16_000
        for event in stream.push_audio(audio[offset : offset + FRAME], sample_rate=16_000):
            if event.kind == "user_transcript_delta":
                heard = event.text
            elif event.kind == "assistant_text_delta":
                said = event.text
            elif event.kind == "function_delta":
                call = event.text
            elif event.kind == "audio":
                samples = np.array(event.samples, dtype=np.float32)
                reply.append(samples)
                if first_voice is None and now > speech_end and np.abs(samples).max() > 0.05:
                    first_voice = now - speech_end
        if injected_at is None and "</TOOLCALL>" in call:
            started = time.perf_counter()
            inject(stream, f'<TOOL_RESPONSE>[{json.dumps(TOOL_RESULT)}]</TOOL_RESPONSE>')
            inject_ms, injected_at = (time.perf_counter() - started) * 1000, now
    frames = sorted(f.total_ms for f in stream.profile.frames[5:])
    write_audio(str(OUT / f"{wav.stem}.reply.wav"), np.concatenate(reply), 22_050)
    return {
        "file": wav.name,
        "heard": heard,
        "said": said,
        "tool_call": call,
        "first_voice_after_speech_s": first_voice,
        "injected_at_s": injected_at,
        "inject_ms": inject_ms,
        "frame_ms_median": statistics.median(frames),
        "frame_ms_p95": frames[int(len(frames) * 0.95)],
        "frame_budget_ms": 80,
    }


if __name__ == "__main__":
    started = time.perf_counter()
    model, processor = load(MODEL)
    voicechat = model.create_session(processor)
    print(json.dumps({"load_s": round(time.perf_counter() - started, 1)}), flush=True)
    for case in json.loads((OUT.parent / "cases.json").read_text()):
        result = run(voicechat, OUT / f"{case['id']}.wav", silence_seconds=14)
        print(json.dumps({"want_delegate": case["delegate"], **result}), flush=True)
    print(json.dumps({"peak_memory_gb": round(mx.get_peak_memory() / 1e9, 1)}))
