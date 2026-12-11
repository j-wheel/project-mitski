# How a reply happens

[Back to the README](../README.md)

Her pipeline, from a message coming in to her reply going out: how a message is routed, the stages a reply goes
through, what's in her prompt, and how everything shares one GPU. What she does at each step (and the options for it)
is in [Everything she does](features.md), and how her memory works is in [Her memory](memory.md).

## Table of Contents

- [Where a message goes](#where-a-message-goes)
- [The stages](#the-stages)
- [Her prompt](#her-prompt)
- [The GPU](#the-gpu)
- [What !stats shows](#what-stats-shows)

## Where a message goes

Every message goes through `chat/router.py`:

1. Messages in her channels and dms go into her chat history (`CHAT_HISTORY`). Then anything from bots, ignored
   people and herself goes no further
2. Commands are handled and go no further, and the log channel is never chatted in
3. A dm gets a reply
4. In a server, nothing happens while she's asleep or quiet there. A message that talks to her (a ping, a reply to
   her, her name) gets a reply, and so does a follow-up from someone she's in a conversation with
5. Everything else is overheard: her memory may learn from it, and her inner thoughts (behind the turn gate) decide
   whether she joins in by herself

A reply is queued as its own numbered job (`#12` in the log), one at a time per channel. She waits until she'd
plausibly see it: right away when she's free, later when her routine has her busy, gaming or asleep (never later in
servers on `DELAY_EXCLUDE`). On top of that comes the reply pace of the channel, server or dm (`!pace`): a positive
pace holds her back that many minutes (give or take 30%), a negative one has her look sooner when she's busy and
answer quickly. Waiting on her pace doesn't make a message stale, and her notes say she's only getting to it now.

## The stages

Replies run through `chat/pipeline.py` in fixed stages, each one timed:

```
admit      is she allowed to answer (channel, quiet/asleep, too old)
settle     wait for them to stop typing, read delay
compose    build the context, plan (search, tools, reminders), write a draft
polish     clean the draft, keep it in her own voice, retry if it echoes people, repeats her notes or sounds like an
           assistant, check it answers the question
aim        check who and which message the draft is really for: move it to their other message if it answers that
           one, rewrite it, drop it if it fits someone else or the chat moved on
verify     on the final text: her life story, the coherence check and the safety check, then every per-line check
           one last time on exactly what gets sent, so no rewrite skips one
deliver    reply, ping or plain message, typed out line by line ("is typing" only shows here, never while the model works)
aftercare  memory, reactions, dm follow-ups, the log channel
```

During settle, while she "reads", the chat is already fetched, her memory of them looked up and her plan worked out,
so most of the model work hides behind the delay a person would take anyway. In servers on `DELAY_EXCLUDE`
(`!nodelay`) settle only waits a moment (0.4 seconds) to catch a message sent right after another, and deliver sends
without typing or pauses, so the time to a reply there is just the model's. Checks that need her helper model run
in verify, after aim, so they're done once on the text that actually goes out instead of on a draft that might still
be rewritten.

### Which message she answers, and how

When someone sends a few messages in a row, she answers them together. That group is their recent messages up to
150 seconds apart, without:

- ones she already replied to: every reply she sends remembers the messages it covered, and a discord reply of hers
  to a message counts too, even from before a restart
- old small talk with more than 4 other people's messages since; an unanswered question to her still counts, since
  it would otherwise go unanswered

Her reply goes to the message it fits best: one that talks to her, or asks something (stretched spellings like
"whyy" or "whaaat" count), the newer the better. After she writes it, the aim check asks her helper model which message
it really answers. When that's another message from the same person, it goes to that one instead of being sent to the
wrong one.

Then how it goes out:

- Nobody else talked since: a discord reply or a plain message (`REPLY_BACK_CHANCE` when they talked to her,
  `ACTIVE_REPLY_CHANCE` otherwise).
- The message isn't their latest and others talked since, or 3+ of their own messages came after it: a discord
  reply, so it's clear which one she means.
- A question, or 4+ other people's messages since: a discord reply.
- A few others talked since: an @ping (`PING_CHANCE`) or a discord reply.

## Her prompt

Her prompt has three parts, in this order:

1. The system prompt, which stays the same from reply to reply in a chat: her `PERSONA`, `IDENTITY_NOTE` and the
   facts that never change, the core of her life story, the server's rules and what the channel is for, what she
   remembers about herself, her own status, the server's emojis and the safety mode's rules
2. The chat: up to `CONTEXT_MSGS` messages of the conversation (plus `CHANNEL_CONTEXT_MSGS` of the rest of the
   channel), with names when several people are talking. Its start stays put until it grows too long, so it
   doesn't shift with every new message
3. Her notes, just before the newest message (`NOTES_PLACEMENT`): the time, where she is and who she's answering,
   what she remembers about them, her mood and how her body feels, what she's doing, what her planner worked out,
   what she looked up, and her reminder of who she is in long chats (`PERSONA_ANCHOR`)

Because only the notes and the newest messages change, llama-server can reuse the rest from its cache. Before each
reply the start of her prompt is sent ahead on its own, so the server keeps a checkpoint right in front of her
notes. `!stats` shows how much of her prompts came from the cache.

## The GPU

Everything shares one GPU, so model calls take turns in `llm/gpu.py`, in this order:

1. Replies someone is waiting on (pings, replies to her, dms), every model call from planning to the last check.
   When she joins in by herself, her reply gets here once it's written, so a reply that's nearly out never waits
   behind another chat's planning
2. Everything else in the foreground: her inner thoughts, planning a reply she's joining in with, untangling who's
   answering whom
3. Background work: memory notes, rethinking people, server notes, practice, the drift check. It waits until nothing
   more important has happened for `BACKGROUND_QUIET_SEC`, and is stopped half way when a reply needs the GPU (not
   for her just reading along), then goes again once it's quiet. After 3 stops it's let finish, so it can't be put
   off forever. While `!maintenance` has chat paused, its work goes first instead

Looking at images on her own model's server takes its turn the same way. Her chats share llama-server's slots, the
most recent ones keeping theirs, and helper work always uses the last slot, so they don't wipe each other's cache
(see [Setup](setup.md)).

A model call that takes longer than `LLM_TIMEOUT_SEC` is given up on, and after `LLM_PAUSE_AFTER` failures in a row
she stops calling the model for `LLM_PAUSE_SEC` instead of piling up requests on a stuck server.

## What !stats shows

`!stats` (or `!status`) shows:

- How long she's been up, her reply latency, how many model calls a reply costs, and how long each stage takes on
  average
- How often each fallback fires: a redone draft, an answer retry, a refocus, a line held back at the last check
- How much of her prompts came from the cache
- What the GPU spends its time on, per job: how many calls, how long they waited and ran, the tokens in and out,
  and for background work how often it was stopped for a reply
- What was holding the GPU whenever a call had to wait, like "stuck behind: planner 14× (7s each)", which tells you
  what to turn down when her replies get slow
- Whether she's resting and how much memory work is waiting, her practice, the turn gate, gifs, her X account and the
  drift check
