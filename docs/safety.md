# Safety and privacy

[Back to the README](../README.md)

- Every server, dm and group chat has a mode, and it's `safe` until you change it with
  `!modeset <safe|normal|unrestricted> <id>` (a server id, a dm or group chat's channel id, or a user id for your dms
  with them) or in the settings on the web UI's Discord page. That includes chats she was already in and ones that start
  later. `!mode` shows one, `!modes` lists them all, and only chats that aren't safe are stored, in
  `data/server_modes.json`.
  - `safe` is nice and normal, PG-13: no swearing, nothing sexual, no flirting, no threats even as a joke, no insults
    or roasting. The parts of her persona and feelings about flirting or roasting are left out of her prompt there, a
    draft that breaks the rules is rewritten, her notes model double-checks replies (`SAFETY_REVIEW`), and any line
    that still breaks them is dropped before sending. Reactions, stickers and gifs follow it too.
  - `normal` is how she usually is, and `ADULT_CONTENT` below decides where she can get explicit.
  - `unrestricted` takes her filter off: she's told to be bold and a bit unhinged, swear as much as she wants, be
    crude, make dark and edgy jokes, roast hard, say the wild thing, have strong opinions and never soften, apologise
    or add disclaimers, while still just chatting like a person, not doing tasks. A reminder of that ends her notes
    there, and her replies run hotter (`UNRESTRICTED_HEAT` on top of `TEMPERATURE`) so she's less predictable. With
    a minor around she gets neither, and `ADULT_CONTENT` still decides where she can get explicit. She isn't told
    to use slurs, and nothing here makes her aim hate at people for who they are.
  - In every mode, nothing explicit or flirty around someone she knows is a minor, and nothing sexual about anyone
    under 18. Her custom status shows everywhere, so it's always held to `safe`.
  - In dms and group chats the mode decides how she talks too, but nothing gets explicit there, whatever the mode.
- What goes on inside her never goes out: her searches and queries ("search for: …", `search(…)`), her planner's
  notes ("wants:", "going for:" and the rest), her prompt's note markers, json, memory entries and tool tags. A
  draft with any of it is rewritten with a note telling her that part is hers alone, a `[search: …]` style tag
  inside a line is cut out, and any line that still has it is dropped right before sending. The same check runs on
  what she says in vc, her custom status and her tweets. The patterns are in `mitski/chat/guard.py` (`internal`)
- By default, flirting only gets explicit in channels discord marks as age-restricted
  (`ADULT_CONTENT: nsfw_channels`), never in dms and never when someone in the chat is a minor. Everywhere else she's
  told to keep it PG-13, and anything explicit that still comes out is held back before it's sent.
  `ADULT_CONTENT: never` turns it off everywhere, and `all_channels` allows it in any server channel (dms and minors
  stay excluded). Her gifs and pictures follow the same setting: a media filter of `off` (nsfw allowed) only counts
  where `ADULT_CONTENT` allows explicit stuff and nobody in the chat is a minor, and is `moderate` everywhere else.
- She reads people's roles and names, and the bio of people she talks to, for signs they're under 18 (numbers that
  clearly aren't ages, like "Level 15+", "Lvl 80+", "Rank 17", "100+ messages" or "#14", don't count, and a bare
  "40+" role isn't taken as an age either; wrong ones saved before are dropped when she starts): an age
  ("15", "16 y/o", "13-15", "she/her | 16"), or words like "minor", "-18", "under 18". When she finds one she treats
  them as a minor everywhere, including age-restricted channels, and an age goes into her memory as if they'd told
  her. The flags are kept in `data/age_flags.json` (also with memory off or after `!forgetme`) and clear when the
  role or bio changes. Bios cost one profile lookup per person a day, at most `AGE_CHECK_BIOS_PER_HOUR`.
- With `AGE_ASSUME_MINOR` (on by default), anyone who hasn't shown they're an adult counts as under 18 for everything
  age-gated: explicit content, flirting and romance, starting dms and accepting friend requests. Showing it means an
  age of 18 or more she remembers them saying, or one in their bio, server bio, pronouns or roles ("im 20", "19 y/o",
  "she/her | 22", "born in 2003", "18+", a role like "Adult"), kept in `data/age_adults.json`. A sign they're a
  minor always wins. Her prompt only calls someone a minor when she knows it; otherwise she's told that not
  everyone is known to be an adult and to keep it age-appropriate. Chats are only left out of her training logs for
  people she knows are minors.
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
