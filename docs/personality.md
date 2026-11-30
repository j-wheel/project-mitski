# Make her your own

[Back to the README](../README.md)

The generated config is deliberately generic. These are the options that decide who she is, all in `mitski.yaml`:

- `PERSONA`: her personality, background and how she talks. This is the main one to rewrite.
- `NAME_TRIGGERS`: names that count as talking to her. Change it if you call her something other than mitski.
- `STYLE_NOTE`: a short reminder of how she types, given to her with every reply.
- `SLANG`, `LOWERCASE`, `NO_APOSTROPHES`, `STRETCH_CHANCE`, `FLAIR_CHANCE`: how much her messages get roughed up
  right before they're sent.
- `TYPO_CHANCE`, `TYPO_FIX_CHANCE`, `TYPO_STAR_CHANCE`, `TYPO_FIX_DELAY`: how often a message gets a small typo
  (about 1 in 25 by default, a bit more in long ones), how often she fixes it, how often that's a quick "*word"
  instead of an edit, and how many seconds later.
- `MAX_LINES`, `LONG_REPLIES`, `LONG_REPLY_COOLDOWN_MIN`: how many messages a reply can be, and whether she
  sometimes writes a longer one when it's called for.
- `BRUSH_OFF_CHANCE` and `SKIP_LOOKUP_CHANCE`: how often she brushes off a big ask instead of giving the gist, and
  how often she doesn't bother googling something she doesn't know.
- `HER_AGE`, `HER_GENDER`, `HER_FROM`, `HER_CITY`: the facts about her that never change. Keep them matching your
  `PERSONA`; anything she says or remembers that contradicts them is redone or dropped.
- `IDENTITY_NOTE`: the rules she always keeps (no assistant talk, stays in character, will lie when someone
  sincerely asks if she's a bot). Leave it empty to use the built-in one, which calls her by the discord account's name.
- `ROUTINE_GAMES`: the games she plays. With her routine on, her "playing ..." status follows them.
- `ACTIVITY_TYPE` and `ACTIVITY_TEXT`: what her discord status says she's doing when her routine is off (or
  `ACTIVITY_FROM_ROUTINE` is false).
- `ROUTINE_LIFE` and `ROUTINE_PLACE`: who she is day to day and where she lives, which her daily plans are made from
  (see [Her routine](routine.md)).
- `TIMEZONE` and `GIF_STYLE`: her local time (set it to match `ROUTINE_PLACE`), and a word added to her gif searches
  (like "anime").

## What she's told

Everything the bot tells her model lives in `prompts/`, not in the code: her notes before a reply, the planner,
memory notes, the guards against prompt injections and baiting, safety and server modes, feelings, her routine, her
status ideas, vc and reminders. One file per area, every text named and commented with what it's for:

```
chat.yaml       the notes about the conversation she's in, redo instructions, how messages are labelled
thinking.yaml   planning a reply: who it's for, what they want, the tools and what they tell her
guard.yaml      prompt injections, AI talk, baiting, pasted junk or her own words, the matching redos
safety.yaml     safe / normal / unrestricted servers, minors, the safety review
persona.yaml    her default identity note, the facts that never change, blocking
memory.yaml     taking notes on people and servers, remembering them, profile fields, time words
feelings.yaml   what counts as nice or mean to her, how she treats people by how she feels, her mood
life.yaml       planning her year, week and days, being busy, away or asleep
status.yaml     custom status ideas and rules        search.yaml   googling, notes on things, youtube
voice.yaml      vc and calls, talking out loud       media.yaml    images, gifs, stickers, emojis, reactions
reminders.yaml  dms.yaml
```

`{name}`-style words are filled in by the code; the comment above each text lists the ones it gets. Everything else
is said as written (JSON braces too), and `{{name}}` says a literal `{name}`. To keep your own versions out of the
project's files, copy just the files (or just the texts) you change into another folder and point `prompts` in
`config/paths.yaml` at it: anything that folder doesn't have comes from `prompts/`. Changes apply on restart.
