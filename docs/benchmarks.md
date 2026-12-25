# Benchmarks (2026-12-24 and 25, Apple M4 Pro, 48 GB)

Most input is computer-made speech, fed in as the microphone. Small samples: read them as estimates.

## Which voice model: 10 requests (6 tasks, 4 small talk)

| Model | Tasks sent to Pi | False sends | Work per 80 ms frame | Peak memory |
|---|---|---|---|---|
| NemotronLabs VoiceChat 11B 4-bit | 3 of 6 | 0 of 4 | 67 ms | 10.8 GB |
| AmphionLive 9B 4-bit (default) | 6 of 6 | 1 of 4 | 34 ms | 8.9 GB |
| AmphionLive 4B 4-bit | 6 of 6 | 1 of 4 | 25 ms | 5.3 GB |

VoiceChat also produced broken words. Scripts: `probe/voicechat_probe.py` (needs `mlx-vlm`), `probe/amphion_probe.py`.
The 9B gave the same counts again with the current engine, as one call (`probe/engine_cases.py`).

## When is your turn over: 538 real recordings of English speakers

From [smart-turn-data-v3.2-test](https://huggingface.co/datasets/pipecat-ai/smart-turn-data-v3.2-test), first file, `probe/turn_eval.py`.
The limit 0.95 was chosen on these same recordings.

| Limit | Finished turns answered early | Unfinished turns cut off |
|---|---|---|
| 0.5 | 97% | 5% |
| 0.9 | 93% | 2% |
| **0.95** | **92%** | **1%** |
| 0.98 | 81% | 0% |

## In real Pi, one request, `probe/e2e.py` and `probe/report.py`

| Step | Time |
|---|---|
| End of speech to first voice | 1.0 to 1.3 s |
| End of speech to task in Pi | 2.4 to 2.6 s |
| Pi result ready to spoken result | 0.6 to 0.9 s |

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
