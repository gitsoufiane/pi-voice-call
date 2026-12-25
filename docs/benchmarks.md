# Benchmarks (2026-12-24 and 25, Apple M4 Pro, 48 GB)

Requests to the voice model are computer-made speech, fed in as the microphone. Those samples are small: read them as estimates.

## Which voice model: 10 requests (6 tasks, 4 small talk)

| Model | Tasks sent to Pi | False sends | Work per 80 ms frame | Peak memory |
|---|---|---|---|---|
| NemotronLabs VoiceChat 11B 4-bit | 3 of 6 | 0 of 4 | 67 ms | 10.8 GB |
| AmphionLive 9B 4-bit (default) | 6 of 6 | 1 of 4 | 34 ms | 8.9 GB |
| AmphionLive 4B 4-bit | 6 of 6 | 1 of 4 | 25 ms | 5.3 GB |

VoiceChat also produced broken words. Scripts: `probe/voicechat_probe.py` (needs `mlx-vlm`), `probe/amphion_probe.py`.
The 9B gave the same counts again with the current engine, as one call (`probe/engine_cases.py`).

### Published results for the voice model

From the [AmphionLive paper](https://arxiv.org/abs/2612.13684), so measured by its authors:

| Test | AmphionLive 9B | VoiceChat 11B | PersonaPlex 7B |
|---|---|---|---|
| Spoken tool requests (Full-Duplex-Bench v3), higher is better | 52% | 35% | not given |
| Starts talking too early (Full-Duplex-Bench v1.0), lower is better | 4.2% | 17.6% | 17.6% |
| Delay before the reply | 1.00 s | 0.85 s | 0.68 s |

It led the open full-duplex models on tool use. Closed cloud models can be better: GPT-Live-1 passed 68% of 99 agent tasks, AmphionLive 9B 52%.

## When is your turn over: LiveKit's eot-bench, real English calls

2,288 turns with 1,744 ends and 2,303 pauses inside a turn, checked 480 ms into the silence.
Each model at the limit where it catches the same share of ends:

| Model | Pauses cut off, 80% of ends caught | Same, accented English | AUC |
|---|---|---|---|
| **DuplexTurn Nano (in use)** | **7.2%** | **7.5%** | **0.911** |
| turn-1-mini | 13.7% | 14.6% | 0.844 |
| Smart Turn v3.2 (used before) | 15.4% | 19.8% | 0.816 |

AUC (area under the curve) is 1.0 for a perfect model and 0.5 for guessing.
The limit in use, 0.55, answers 65% of finished turns early and cuts off 4% of pauses. It was chosen on this same data. `probe/turn_eval.py`.

An earlier version of this page gave 92% and 1% for Smart Turn. That was on Smart Turn's own test set, which flatters it.
Larger models score better on this benchmark (`turn-1`, LiveKit v1.1), but they need a graphics card or are not open.

## Which voice speaks: 6 sentences

| Voice | Work per second of speech | First sound (median) | Word mistakes heard by Whisper |
|---|---|---|---|
| **Kokoro 82M (in use)** | **0.03 s** | 173 ms | file and version names |
| Pocket TTS | 0.05 s | 104 ms | almost none |
| ZONOS3-Mini | 0.15 s | 127 ms | file names |
| Ming 3.0 0.5B, 8-bit | 0.26 s | 1383 ms | file names |

Kokoro is the lightest, which matters because Pi's local model shares the graphics chip. Listeners rate larger voices, such as Ming 3.0, as more natural.
How natural the voices sound was not measured here.

## Which speech detector: 220 real recordings

| Detector | AUC | Silence called speech | Time per recording | Licence |
|---|---|---|---|---|
| **Silero VAD 6.2.1 (in use)** | 0.995 | 0.6% | 14 ms | MIT |
| TEN VAD | 0.995 | 1.7% | 40 ms | Apache 2.0 with extra limits |

At one tenth of the volume, both gave almost the same results.

## In real Pi, one request, `probe/e2e.py` and `probe/report.py`

| Step | Time |
|---|---|
| End of speech to first voice | 1.0 to 1.3 s |
| End of speech to task in Pi | 2.4 to 2.6 s |
| Pi result ready to spoken result | 0.6 to 1.2 s |

The time of the task itself depends on Pi's model.

## Long call: 10 minutes of speech with 3 s gaps, `probe/long_call.py`

| Minute | Work per 80 ms frame (median) | Frames over 80 ms | Peak memory |
|---|---|---|---|
| 1 | 35 ms | 3.1% | 8.2 GB |
| 5 | 35 ms | 2.9% | 8.3 GB |
| 10 | 36 ms | 2.7% | 8.5 GB |

## Not measured

- Speaker echo in a room, and a change of microphone during a call.
- Other Macs.
