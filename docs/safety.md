# Safety and privacy

[Back to the README](../README.md)

- Every server has a mode, and it's `safe` until you change it with `!modeset <safe|normal|unrestricted> <server id>`,
  including servers she was already in and ones she joins later (`!mode` shows one, `!modes` lists them all, and only
  servers that aren't safe are stored, in `data/server_modes.json`).
  - `safe` is nice and normal, PG-13: no swearing, nothing sexual, no flirting, no threats even as a joke, no insults
    or roasting. The parts of her persona and feelings about flirting or roasting are left out of her prompt there, a
    draft that breaks the rules is rewritten, her notes model double-checks replies (`SAFETY_REVIEW`), and any line
    that still breaks them is dropped before sending. Reactions, stickers and gifs follow it too.
  - `normal` is how she usually is, and `ADULT_CONTENT` below decides where she can get explicit.
  - `unrestricted` lifts the limits on language, crude and dark humour and harsh roasts. `ADULT_CONTENT` still decides
    where she can get explicit.
  - In every mode, nothing explicit or flirty around someone she knows is a minor, and nothing sexual about anyone
    under 18. Her custom status shows everywhere, so it's always held to `safe`.
  - Dms have no mode and work as they always have, with no explicit content.
- By default, flirting only gets explicit in channels discord marks as age-restricted
  (`ADULT_CONTENT: nsfw_channels`), never in dms and never when someone in the chat is a minor. Everywhere else she's
  told to keep it PG-13, and anything explicit that still comes out is held back before it's sent.
  `ADULT_CONTENT: never` turns it off everywhere, and `all_channels` allows it in any server channel (dms and minors
  stay excluded).
- She reads people's roles and names, and the bio of people she talks to, for signs they're under 18: an age
  ("15", "16 y/o", "13-15", "she/her | 16"), or words like "minor", "-18", "under 18". When she finds one she treats
  them as a minor everywhere, including age-restricted channels, and an age goes into her memory as if they'd told
  her. The flags are kept in `data/age_flags.json` (also with memory off or after `!forgetme`) and clear when the
  role or bio changes. Bios cost one profile lookup per person a day, at most `AGE_CHECK_BIOS_PER_HOUR`.
- She doesn't start dms by herself unless you turn on `DM_ENABLED` (anyone), `DM_ENABLED_FRIEND` (only people on her
  friends list) or `DM_KEEP_PROMISES`. She never starts one with someone she knows is a minor, and not while she's
  busy. With `FEELINGS` on she also only starts one with people she likes (kept promises still go out). Unprompted
  dms from a user account are also the quickest way to get it flagged.
- If someone sincerely asks whether she's a bot, she's honest about it in her own style. Teasing like "ur such a bot"
  just gets roasted back.
- When someone asks what she knows about another person, she only shares harmless things (games, music, what they
  like). Age, location, relationships, job, school and private facts stay between her and that person.
- People she hasn't talked to in `MEMORY_RETENTION_DAYS` (180) are forgotten.
- How she feels about someone is part of her memory of them, so `!forgetme` deletes it too. For anyone in
  `MEMORY_OPTOUT` it's never used or changed (adding someone to that list by hand doesn't delete what was already
  saved). Only messages said to her can change it. She never builds chemistry with or flirts
  with someone she knows is a minor, and disliking someone never lets her use slurs, threats or attacks on who
  they are.
- What she remembers and where it's kept is in [Her memory](memory.md).
- The [dashboard](dashboard.md) is off by default. Anyone with its PIN can read everything she remembers, read her
  dms and write as her, so keep it on your own PC. Captchas and verify bots are only ever answered by the person
  using it, never automatically. Its backups (`data/backups/`, the newest 5) are full copies of her memory and chat
  history: `!forgetme` and `MEMORY_RETENTION_DAYS` don't reach a backup made before, so delete old backups if that
  matters to you.
- With `PREFERENCE_LOG` on, each time she throws a draft away and the redo passes, `data/styles/<style>/preferences.jsonl` keeps
  both drafts with the prompt she saw (persona, recent chat and notes), for the
  [preference pass](training.md). Nothing is kept when someone she knows is a minor or anyone in
  `MEMORY_OPTOUT` is in that chat. `!forgetme` doesn't reach this file, so delete it or turn the option off if
  that matters to you.
- With `TURN_LOG` on, each time her inner thoughts decide whether to join a chat, `data/turns.jsonl` keeps the
  chat she read, her thought, how much she wanted to speak and what she chose. Five minutes later it adds what
  happened next: whether she said something, replies and reactions to her, and whether someone asked for her when
  she stayed quiet. That's training data for teaching her when to join in later, since LLMs are biased toward
  speaking unless trained for it ([Speak or Stay Silent](https://arxiv.org/abs/2603.11409)). The same people are
  left out as for `PREFERENCE_LOG`, and `!forgetme` doesn't reach this file either. It only counts what she sees
  as it happens, so it costs no extra discord calls.
