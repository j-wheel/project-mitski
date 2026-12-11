# Her memory

[Back to the README](../README.md)

How mitski remembers people, herself, servers and what's been said, how those memories get written and tidied, and
how they come back when she replies. Everything here needs `MEMORY` on.

## Table of Contents

- [What she remembers](#what-she-remembers)
- [How notes get written](#how-notes-get-written)
- [Tidying up while she rests](#tidying-up-while-she-rests)
- [Remembering while she replies](#remembering-while-she-replies)
- [Servers](#servers)
- [What she never keeps](#what-she-never-keeps)
- [Looking at it and fixing it](#looking-at-it-and-fixing-it)
- [Where it's kept](#where-its-kept)

## What she remembers

About each person she talks to:

- Profile fields: their real name, age, birthday, pronouns, where they live and are from, job, school and
  relationship
- Facts, sorted into life, people, plans, history, personality, likes, dislikes, games, music, media and other,
  `FACTS_MAX` per person. Every fact keeps how she knows it (they said it, she heard it, she guessed)
- Old versions of facts that changed ("plays deadlock now, used to play valorant"). A fact that stops being true
  becomes something they used to do instead of vanishing, so she can say "wait u used to main sage". A misheard
  detail is just fixed
- Past conversations in detail (`EPISODES_MAX`), with older ones folded into a short history
- Open threads to follow up on, inside jokes, things to avoid, and a portrait of who they are and how they get along
- Her own nickname for them, and what they call her. Names are where she used to get confused, so they're kept
  careful:
  - A nickname for them only counts when she clearly gave it to them ("from now on ur toast"), or used it on them
    twice, in her messages to them (not lines she said to someone else in the same chat)
  - Never someone else's name (anyone in her memory or in that server), never her own name or server nickname,
    never their own name and never a pet name like babe or bean. The log says when one is turned down
  - It's dropped when they push back: "don't call me X", "that's not my name", "wrong name", "who's X"
  - What they call her only counts from their messages to her, and never if it's someone else's name, so she
    doesn't start answering to another person's name
  - Wrong ones already in her memory are cleaned up when she starts (`memory names: ...` in the log)
- Frozen memories (`!freezem <id>`, or "freeze" on their memory in the web UI): she keeps everything she knows
  about them exactly as it is and learns nothing new. No notes, no rethinking, nothing picked up from what they say,
  their profile or their age, and no tidying. Things you add or forget by hand still work, and how she feels about
  them still moves. `!unfreezem <id>` lets it change again
- Facts only come from what they said, or from what others said about them. Someone else's "i ..." or "my ..."
  next to them is about that person, not about them, so it isn't saved on them
- What they play, listen to and watch (`PROFILE_TRACK`), and their Discord profile, read once a day
  (`PROFILE_READ`): everything on it, the way anyone clicking their name sees it. Bio and server bio, pronouns,
  server tag, badges, nitro and boosting, connected accounts with their names, the game collection (favourite,
  played and want-to-play games), theme colours, banner, decoration, nameplate and effect, linked apps and how many
  servers they share with her, plus any other text on it. So she has a picture of who they are before they've told
  her much
- How she feels about them, kept with the rest (see [Her feelings](feelings.md))

About herself (`SELF_NOTES`, at most `SELF_MAX`): what she's said about herself that her
[life story](personality.md) doesn't cover, so her backstory stays the same from chat to chat.

And besides notes:

- The actual messages of the chats she's in (`CHAT_HISTORY`), since notes are a summary and can miss things
- What each server is about (see [Servers](#servers))
- What people are into that she didn't know, a band, a game, a show, googled once in the background
  (`LOOK_UP_INTERESTS`, at most `LOOK_UP_PER_HOUR`)

## How notes get written

A notes model reads the chat and updates what she knows. It's her helper model: `NOTES_URL`, or her own model with
her lora off when that's empty. It runs:

1. After `NOTES_EVERY` messages to her from someone, at most once every `NOTES_MIN_GAP` seconds per person. Personal
   things ("im 19", "call me...") update sooner
2. When a chat goes quiet for `NOTES_IDLE_MIN`, so short chats aren't lost
3. From people she knows talking in the channel, every `NOTES_OVERHEAR_EVERY` of their messages (`NOTES_OVERHEAR`)

At most `NOTES_MAX_PER_HOUR` updates happen in an hour, all people together. With `MEMORY_THINK` the model first
thinks it through (who said what, what's new, what changed) for up to `MEMORY_THINK_TOKENS`. It all runs in the
background: it waits until she's had nothing more important to do for `BACKGROUND_QUIET_SEC`, and steps aside the
moment a reply needs the GPU (see [How a reply happens](how-a-reply-happens.md#the-gpu)).

Her memory is written to her as "you". Older memories that used her name were rewritten once on startup, after a
copy was saved as `data/memory.before-voice-fix.db`.

## Tidying up while she rests

After `REFLECT_EVERY` new things about someone, she rethinks who they are to her: their portrait, how she is with
them, inside jokes, what to avoid, and which facts to merge or drop. When someone has more than `FACTS_MAX` facts, the
least important go first.

That rethinking, server notes and look-ups are heavy, so with `DOWNTIME` they wait until she rests: asleep in her
routine (or napping in every server), or her model idle for `DOWNTIME_IDLE_MIN`. Then they run one at a time, so they
never hold up a reply. Nothing waits longer than `DOWNTIME_MAX_WAIT_H`, and someone whose memory is nearly full is
rethought right away so nothing gets dropped before it's tidied. Work that's still waiting is kept in
`data/pending.json`, so a restart doesn't lose it.

`!maintenance` runs all of that now: everything saved up, notes on everyone with something new, and a save
(`!maintenance servers` also looks around every server). While it runs she's away from chat: no replies, no joining
in, reactions, vc or tweets of her own. After `MAINTENANCE_MAX_MIN` (60, 0 = until it's done) she's back while it
finishes in the background, stepping aside for her replies. `!maintenance stop` ends it early.

People she hasn't talked to in `MEMORY_RETENTION_DAYS` are forgotten, and chat messages are dropped after
`CHAT_HISTORY_DAYS`.

## Remembering while she replies

While she's still "reading" a message, what she remembers about that person is looked up in the background, so it's
ready when she writes. Her notes for the reply get:

- Their portrait, profile, how they get along, her last conversations with them and open threads
- The `FACTS_IN_PROMPT` facts that fit what's being said best, and a few things "on her mind" about them
- Harmless things about the other people in the chat (games, music, what they like). Private facts stay between her
  and that person
- Messages from her chat history that fit, with the few messages around them and when and where they were said.
  The last 20 minutes are left out, since she can already see those

Old chats only come from where she is: in a server, that server's channels; in a dm, that dm. So she doesn't bring
up people nobody here knows, and nothing from her dms comes up in a server. Looking someone up by name in a chat only
finds people in that server, or for a dm, in a server she and that person are both in. So a "bob" mentioned here
isn't mixed up with a different bob she knows from somewhere else. Both only use what's already in memory, so they
cost nothing while she replies.

Her memory is searched the way the question needs, merged into one ranking with reciprocal rank fusion:

- By the words, for something exact like a name, a title or a number
- By meaning, for something vague like "that thing we talked about" (needs `MEMORY_EMBED_URL`, see
  [Setup](setup.md))
- By time, when they say when. "Yesterday", "last week", "3 days ago", "on monday", "in march", "last summer" or
  "recently" make her look at what's from then first, in her notes, her chat history and the channel

With `RERANK_URL` a reranker sorts the results by how well they fit before they go in.

## Servers

With `SERVER_NOTES`, every `SERVER_NOTES_EVERY` messages (at most every 6 hours) she takes stock of a server's
channels and what's being said, and keeps a short list of what it's about, what people there are into, running jokes
and events.

About once every `SERVER_STUDY_DAYS`, while she rests, she looks around the whole server:

- Rules, info and announcement channels get read properly, bot posts and embeds included, since rules are usually
  posted by a bot
- Every channel's pinned messages
- Up to 10 other channels get a glance (their newest few messages), so she knows what each is for

She takes it slowly, a few seconds between channels, and skips nsfw channels and anyone ignored or opted out. The
rules and what the channel she's in is for go into her prompt.

## What she never keeps

Nothing about her being an AI, how she's made or what she runs on, from anyone, her owner included. Talk about bots,
AI, models, loras, prompts, training, her code, her owner or creator, her hardware or her being offline or updated
never reaches the notes model, the chat history, server notes or look-ups. Anything the notes model writes about it
anyway (a fact, a joke, a sentence of a summary) is dropped. `mitski/memory/machinery.py` decides what counts:
anything naming AI or models, and tech words only when they're tied to her ("ur pc", "your memory", "mitski
crashed"), so "got a new pc" or "plays cs with bots" stay. Memories from before this existed were removed once, after
a backup to `data/memory.before-ai-talk-removal.db`.

Nobody in `IGNORE_USERS` or `MEMORY_OPTOUT` is remembered. Who's kept out, what `!forgetme` deletes and what she
shares about people is in [Safety and privacy](safety.md).

## Looking at it and fixing it

- `!mem <who>` shows everything she has on someone, with ids: `F3` for a fact, `E2` for a conversation, `T1` for a
  thread
- `!mem self` shows what she remembers about herself (`S` ids)
- `!mem search <who> <text>` shows what comes up for that text
- `!mem update <who>` writes notes on them now, `!mem reflect <who>` rethinks them now, and `!mem raw <who>` shows
  what the notes model last wrote
- `!forget <who> F3`, a field like `age`, `portrait` or `jokes`, or `all`. `!note <who> [cat] <fact>` and
  `!set <who> <field> <value>` add things by hand
- `!mem <server id>` shows what she knows about a server, and `!forget <server id> R2` forgets one of its rules

The full list is in [Commands](commands.md).

## Where it's kept

```
data/memory.db             people and herself (sqlite in WAL mode, saved every 10 seconds)
data/chatlog.db            the chat messages she keeps
data/servers.json          server notes
data/knowledge.json        what she looked up about people's interests
data/memory_vectors.json   the embedding cache for searching by meaning
data/pending.json          memory work that's still waiting
```

An older `memory.json` and `self.json` are moved into `memory.db` on the first start and renamed to `.migrated`.

The research behind this is in [Research](research.md#memory).
