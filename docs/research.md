# Research (2026-12-24)

## OpenAI GPT-Live (official documentation)

- Model `gpt-live-1.2`. It listens and speaks at the same time.
- `"delegation": {"type": "client"}` sends work to our own agent.
  https://developers.openai.com/api/docs/guides/live-delegation.md
- Events in: `session.delegation.created` (no task text), `session.input_transcript.delta`, `session.output_transcript.delta`.
- Events out: `session.thinking.append` (quiet), `session.commentary.append` (spoken), `session.instructions.append` (steering). Limit: 500 tokens each.
- Interrupting speech does not stop the backend work. We must cancel it ourselves.
- Price: $0.05 for each active minute, $0.02 for standby. Waiting for the backend counts as active.
  https://developers.openai.com/api/docs/pricing
- Standby works only with WebRTC (web real-time communication).
- WebSocket audio: 24 kHz, 16-bit, mono (also 16 kHz).
  https://developers.openai.com/api/docs/guides/voice-websockets.md?api=realtime
- Needs a project API (application programming interface) key. The documentation does not offer a ChatGPT login.
- Session time limit: no number found.

## Pi 1.11.0 (`docs/extensions.md` in the installed release)

- `pi.registerCommand`, `pi.registerShortcut`, `ctx.ui.setWidget`, `ctx.ui.setStatus`
- `pi.sendUserMessage(text, { deliverAs: "steer" | "followUp" })`
- `agent_settled` event, `ctx.abort()`, `ctx.isIdle()`
- `pi install ./local-package` installs from a folder.

## Local models on Hugging Face (model cards read 2026-12-24)

All figures are claims from the model cards. The engine in use is [AmphionLive 9B](https://huggingface.co/AmphionLive/AmphionLive-1.0-9B-MLX-4bit): see benchmarks.md for why.

| Model | Full duplex | Tool calling | Mac build | Notes |
|---|---|---|---|---|
| [NemotronLabs VoiceChat 11B](https://huggingface.co/mlx-community/NemotronLabs-VoiceChat-11B-4bit) | yes | yes | MLX 4-bit, 9.2 GB of weights | English only. About 450 ms turn-taking (hardware for Mac not stated). OpenMDW 1.1 licence |
| [Sophon-Realtime v2 29B](https://huggingface.co/adventists-ai/Sophon-Realtime-v2-29B-MLX) | yes | no (MLX build) | about 23 GB memory | 14 languages. Tested only on Ultra chips |
| [Sophon-Realtime 4B Flash](https://huggingface.co/adventists-ai/Sophon-Realtime-4B-Flash) | yes | no | MLX, 16 GB Mac | Too limited to delegate |
| [Haru-4B](https://huggingface.co/higurashi-ai/Haru-4B) | yes | not mentioned | MLX app | 9 languages, Apache 2.0 |
| [LFM3-Audio 2B](https://huggingface.co/LiquidAI/LFM3-Audio-2B) | not stated | yes | MLX 4-bit | 18 speech languages. LFM 1.0 licence |

VoiceChat on a Mac (`mlx_vlm.server`, `/v1/realtime`):
- Input PCM16 (the card example uses 16000 Hz). Output 22050 Hz. One connection at a time.
- No echo cancellation. Our audio helper must do it.
- Tool calls arrive as `response.function.delta`. How to declare tools and return results over this server is not documented.

Turn detection for a cascade: [smart-turn v3](https://huggingface.co/mlx-community/smart-turn-v3).
