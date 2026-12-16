# Her mind

[Back to the README](../README.md)

Every so often, when she has a quiet moment, she thinks things over: herself, her life, what she wants, the people
around her, why she does what she does. What comes out of it stays with her and colors how she talks, the way
what's on your mind does. It's on by default (`MIND`) and kept in `data/mind.json`.

## Table of Contents

- [What she thinks about](#what-she-thinks-about)
- [How it works](#how-it-works)
- [How it shows](#how-it-shows)
- [Keeping it hers](#keeping-it-hers)
- [Settings and commands](#settings-and-commands)
- [Where the ideas come from](#where-the-ideas-come-from)

## What she thinks about

- Thoughts: what she's come to think about herself, her life and the people around her ("i keep being the one who
  checks on anna, and i kind of like that role"), each one tied to what it came from. Ones she keeps coming back to
  weigh more, and the rest fade over a week or two
- Musings: the deeper ones, the kind you have lying awake: who she's becoming, why she does what she does, what any
  of it means. Still about her own life
- Goals of her own: real human things she wants and would do ("actually finish the ranked grind this week", "fix
  things with sam"), with why, how it's going, and when they're done or dropped. At most 6 at a time
- Lessons: things she'd do differently after how a conversation went ("don't joke when anna is actually upset"),
  about one person or in general
- Her read on people: for the people she talked with lately, she puts herself in their shoes and guesses what's
  going on with them: what they want, how they feel, what they think of her, and how she wants to be with them
  next time. Each guess gets a score, and it goes up or down by how well it predicted what they actually did after
- A diary: a few lines about her day, once a day
- Where her head is at: one short inner narrative tying it all together, rewritten each time, with the one thing most
  on her mind and how it colors the way she talks today

## How it works

She doesn't think on a timer. Things that happen add up (about a point for each reply she sends, more when her
notes on someone change), and once enough has happened (`MIND_SALIENCE`) and it's been a while (`MIND_MIN_GAP_H`),
she thinks it over the next time she's resting, like the rest of her memory work (see
[downtime](memory.md)). If anything happened at all, it's at least once a day.

Thinking it over is a few calls to her helper model:

1. Reflecting. She gets what happened since last time, each piece with an id: her conversations ([E]), what she said
   ([M]), what she knows about herself ([S]), her goals ([G]), earlier thoughts ([T]) and lessons ([L]), plus her
   mood, body and day. She asks herself the 2 or 3 questions that matter most right now, and answers them with
   insights that have to name the ids they come from. Anything without real evidence is dropped. The same call
   updates her goals, writes lessons, and once a day her diary
2. Reading people, one person at a time (up to `MIND_PEOPLE`). She only gets what that person saw and said lately
   ([C] ids) and what she knows about them, not anyone else's chats, so her read is from their side. She scores her
   earlier guesses about them against what they did since, drops the ones that keep missing, and adds new ones
3. Tying it together. She rewrites where her head is at from what she just thought, her goals, lessons and mood

With 2 or more slots on her model server, the reflecting and the people she reads all run at the same time (see
[Setup](setup.md)), so it's about as fast as the slowest one. `!mind think` runs right away at normal priority instead
of waiting for her to be quiet.

## How it shows

Before a reply (`MIND_IN_REPLIES`), her notes get, in a few short lines:

- What's on her mind and how it colors her tone today, to let it show only if it fits
- Her read on the person she's answering and how she wants to be with them, marked as a guess
- The latest lesson she kept about that person, or a general one that fits
- A goal or a thought of hers, when what they said touches on it

Her inner thoughts while she reads along know what's on her mind too, so it can be what makes her join in.

The web UI's "Her day & mood" page shows all of it ("Her mind"), with a button to have her think it over now and
"forget" on anything.

## Keeping it hers

- She thinks as herself, a person. Anything where she'd think of herself as a bot, an AI, a character or a program,
  or about prompts, models and code, is dropped, and so is anything her identity check sees as wrong about her
- Thoughts about someone in the chat who's a minor never get flirty, romantic or sexual
- Nothing on her blacklist, and none of her machinery (searches, notes, tags) gets in
- A guess about one person that's really about someone else isn't kept as her read on them
- People whose memory is frozen (`!freezem`) or who opted out (`!forgetme`) aren't read

## Settings and commands

| Setting | Default | What it does |
|---|---|---|
| `MIND` | true | she thinks things over at all |
| `MIND_SALIENCE` | 25 | how much has to happen before she thinks it over |
| `MIND_MIN_GAP_H` | 3 | hours at least between two times |
| `MIND_PEOPLE` | 3 | people she reads from their side each time |
| `MIND_IN_REPLIES` | true | what's on her mind goes into her notes before a reply |

`!mind` shows what's on her mind, her goals, thoughts, lessons and the latest diary. `!mind think` has her think it
over now, `!mind diary` shows her last few diary entries, `!mind read <who>` her read on someone with the scores,
and `!mind forget <id>` (or `all`) forgets something.

## Where the ideas come from

- Reflections that pile up from what happened, answered as insights that point at the memories they come from:
  Park et al., [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/abs/2304.03442)
  (2023)
- Lessons in words from how things went, kept to do better next time:
  Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366)
  (2023)
- Reading someone only from what they could see first:
  Wilf et al., [Think Twice: Perspective-Taking Improves Large Language Models' Theory-of-Mind
  Capabilities](https://arxiv.org/abs/2311.10227) (2023)
- Guesses about other people that get scored by how well they predict what they do, and revised:
  Cross et al., [Hypothetical Minds: Scaffolding Theory of Mind for Multi-Agent Tasks with Large Language
  Models](https://arxiv.org/abs/2407.07086) (2024)
- A thinker in the background keeping one narrative that the side answering people reads:
  Hsing, [MIRROR: Cognitive Inner Monologue Between Conversational Turns for Persistent Reflection and Reasoning in
  Conversational LLMs](https://arxiv.org/abs/2506.00430) (2025)
- Needs, feelings and closeness shaping behaviour, which her mood, body and feelings already do:
  Wang et al., [Humanoid Agents: Platform for Simulating Human-like Generative
  Agents](https://arxiv.org/abs/2310.05418) (2023)
