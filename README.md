# pi-voice-call

A local, hands-free voice call for the [Pi](https://pi.dev) coding agent. You talk, a voice model answers, and Pi does the work.
The voice runs on your Mac. Your audio does not leave it.

```
 microphone ─► engine/local_engine.py ◄─ JSON lines ─► src/index.ts ◄─► Pi
 speaker    ◄─ (AmphionLive 9B on MLX,                  (Pi extension)
                echo cancellation)
```

## You need

- A Mac with Apple Silicon. Measured on an M4 Pro with 48 GB. The voice model uses about 9 GB of memory, next to any local model that Pi uses.
- About 13 GB of free disk space.
- Pi 1.11 or later, `git`, and [`uv`](https://docs.astral.sh/uv/).

## Install

```sh
git clone https://github.com/gitsoufiane/pi-voice-call
sh pi-voice-call/scripts/setup.sh   # voice engine and models, in ~/.local/share/pi-voice-call
pi install ./pi-voice-call
```

Start Pi, type `/call`, wait for "listening", and talk. macOS asks once for the microphone.

## Use

| Command or key | Action |
|---|---|
| `/call` | Start a call |
| `/call hangup`, `ctrl+shift+h` | End the call |
| `/call mute`, `ctrl+shift+m` | Mute or unmute |
| `/call wait 3` | Longest pause inside an unfinished sentence, 0.5 to 6 s (default 3.5). A finished sentence is answered sooner |
| `/call speed 1.4` | Speaking speed, 0.8 to 1.8 (default 1.25) |
| `/call voice am_michael` | A [Kokoro voice](https://huggingface.co/mlx-community/Kokoro-82M-bf16/tree/main/voices) (default `af_heart`) |

- Say a task, and Pi gets it as a `[voice]` message. Speak again to add to it or correct it.
- Say "cancel that task" to stop Pi.
- The call ends by itself after 15 quiet minutes.

## Safety

Speech can be misheard, and other people can be heard too.

- While Pi works on a spoken request, common risky shell commands (`rm -rf`, `git push`, `npm publish` and similar) need your confirmation on the screen.
- This is a list of patterns in `src/text.ts`. It catches mistakes. It is not a sandbox, and it does not check other tools.
- Pi is also told that speech never approves a destructive step.

## Settings (environment variables)

| Name | Meaning |
|---|---|
| `PI_CALL_HOME` | Where setup puts the engine. Default `~/.local/share/pi-voice-call` |
| `PI_CALL_MODEL` | Voice model. The smaller `AmphionLive/AmphionLive-1.0-4B-MLX-4bit` uses about 5 GB. Give it to setup too: `sh scripts/setup.sh <model>` |
| `PI_CALL_PYTHON` | Another Python for the engine |
| `PI_CALL_WAV` | Recorded clips instead of the microphone (tests) |
| `PI_CALL_LOG` | Write call events to this file. It contains what you said |

## Known limits

- English only. No cloud engine.
- The voice may say "opening that now" before Pi has done it. Trust the result that it reads afterwards.
- If you pause where the sentence already sounds complete, your request reaches Pi in two parts.
- Pi does not see small talk with the voice, only requests.

More: [comparison with Claude Code's call](docs/comparison.md), [test results](docs/benchmarks.md), [research](docs/research.md).

## Develop

```sh
npm install --ignore-scripts
npm run check && npm test
~/.local/share/pi-voice-call/venv/bin/python -m unittest discover -s test -p '*_test.py'
python3 probe/make_clips.py && python3 probe/e2e.py e1   # real Pi and voice model, recorded request
```

## Licences

This project: Apache 2.0. Setup downloads [AmphionLive](https://github.com/AmphionTeam/AmphionLive) (Apache 2.0), Kokoro (Apache 2.0) and Smart Turn (BSD 2-Clause).
