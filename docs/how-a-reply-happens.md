# How a reply happens

[Back to the README](../README.md)

Every message goes through `chat/router.py`, which decides whether it's for her, a follow-up, something to
overhear or nothing. Replies then run through `chat/pipeline.py` in fixed stages, each one timed:

```
admit      is she allowed to answer (channel, quiet/asleep, too old)
settle     wait for them to stop typing, read delay
compose    build the context, plan (search, tools, reminders), write a draft
polish     clean the draft, keep it in her own voice, retry if it echoes people or sounds like an assistant, check it answers the question
aim        check who the draft is really for, rewrite it, drop it if it fits someone else or the chat moved on
deliver    reply, ping or plain message, typed out line by line ("is typing" only shows here, never while the model works)
aftercare  memory, reactions, dm follow-ups, the log channel
```

`!stats` shows how long each stage takes on average, how many llm calls a reply costs, and how often each
fallback fires (a redone draft, an answer retry, the rewrite in her style, a refocus, an explicit line held back, a
line fixed because she talked about herself in third person), and whether she's resting and how much memory work
is waiting for it. It also shows what the GPU spends its time on, per job: her replies, memory notes, inner
thoughts, the planner, checks and so on. For each job it gives how many calls, how long they waited for the GPU
and how long they ran, and the tokens in and out. It also says what was holding the GPU whenever a call had to
wait, like "stuck behind: planner 14× (7s each)". Everything runs on one GPU, so that line tells you what to turn
down when her replies get slow. Jobs that wait for a quiet GPU on purpose (practice, memory work) are marked as
such. Those are also stopped half way when a reply needs the GPU, and go again once it's quiet (at most 3 times,
then they're let finish); their line says how often that happened. Her memory is written to her as "you", and older
memories that use her name are rewritten once on startup, after saving a copy as `data/memory.before-voice-fix.db`.
A model call that takes longer than `LLM_TIMEOUT_SEC` is given up on, and after `LLM_PAUSE_AFTER` failures in a row
she stops calling the model for `LLM_PAUSE_SEC` instead of piling up requests on a stuck server.
