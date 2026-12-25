# Compared with Claude Code's `/voice call`

Claude's voice model and server are private, so an exact match cannot be proven.
"Claude" below is what was seen in use on 2026-12-24. No speed was measured there.

| Feature | Claude Code | pi-voice-call |
|---|---|---|
| Hands-free talk, interrupt by talking | yes | yes |
| Request goes to the coding agent, result is spoken | yes | yes |
| Speak during a task to add or correct | yes | yes |
| Cancel by voice | yes | yes |
| Typed work during the call is spoken | yes | yes |
| Agent receives a record of the whole talk | yes, marked as unconfirmed | no: only the requests |
| Speech does not approve risky steps | rule for the agent | rule, and an on-screen question for common risky shell commands |
| Follows a new microphone or speaker | yes | yes, not tested with a real change |
| Ends after sleep | yes | yes, also after 15 quiet minutes; sleep not tested |
| Runs without internet, audio stays on the computer | no | voice yes; Pi's own model depends on your Pi settings |
| Computer | any that runs Claude Code | Apple Silicon Mac, about 9 GB of free memory |
| Languages | not checked | English |
| Voice quality and knowledge | large cloud model | small local model: it can mishear, and may promise something before Pi has done it |
| Cloud engine | the only one | not built |
