# Development

[Back to the README](../README.md)

## Running, testing and evals

```
pip install -r requirements-dev.txt
python -m pytest
ruff check . && ruff format --check .
```

`tools/measure_her.py` reads her scraped messages (`data/styles/<style>/messages.jsonl`) and measures how she really types, so her
timing comes from real chats like [X-TURING](https://arxiv.org/abs/2408.09853)'s does:
- how many messages she sends in a row, and the seconds between them
- her typing speed
- message length, lowercase, CAPS, apostrophes, slang, stretched words and periods
- her quietest 8 hours

It then prints each matching option in `mitski.yaml` with your value next to the measured one: `TYPING_CPS`,
`MAX_LINES`, `NO_APOSTROPHES`, `SLANG`, `STRETCH_CHANCE`, `ROUTINE_SLEEP` and so on. It also flags values that look
wrong. It only suggests, it never edits your config. How fast she answers other people can't be measured, because
the scraper doesn't keep when their messages were sent.

```
python tools/measure_her.py                       # data/styles/<style>/messages.jsonl
python tools/measure_her.py other.jsonl --json numbers.json
```

`tools/bench_llm.py` measures how fast she writes with and without MTP speculative decoding on your own setup: her
model's `-mtp` twin, her slots, lora, sampling settings and prompts. It starts its own llama-server on port 5199,
so stop hers first (`mitski-down`), and prints tokens per second for her replies and for helper jobs, how many
drafted tokens were accepted, and the VRAM used:

```
python tools/bench_llm.py                    # plain vs MTP with 2 and 3 drafted tokens
python tools/bench_llm.py --slots 1          # the same with one slot, like the model's own benchmarks
```

The tests run the real app against fake discord objects (`mitski/testing/`) with the model scripted, so they
need no token, gpu or network. The dashboard's tests start its web server on a free local port.

`evals/` replays conversations through her and checks what she says:

```
python -m evals.replay                                  scripted replies, checks the bot's own logic
python -m evals.replay --live http://127.0.0.1:5111     her real model through llama-server
python -m evals.replay -k greeting --json results.json  only some cases, results saved
```

Cases are one json object per line in `evals/cases/*.jsonl`: who says what, optional config overrides and
setup (`quiet_minutes`, `asleep_hours`, `ignored`, and `likes` such as `{"anna": 70}` for how much she likes
someone), and what to expect (`reply`, `silent`, `contains`,
`not_contains`, `matches`, `max_messages`). The report ends with time and llm calls at p50 and p95, and how
often each fallback fired. With `--live`, that fallback rate is the number to compare when you train a new lora.
Live runs use who she is from `config/mitski.yaml` (persona, her facts, `STYLE_NOTE`, lora scale and the
generation settings), and how she types (slang, apostrophes, typos and the rest), so the replies look like what
she really sends. Everything else stays as the quiet test world. `--defaults` uses the built-in persona instead.
A case's `expect` checks are written for its scripted `replies`. Give it `expect_live` with checks that make sense
for her real model too, like `{"reply": true}` instead of the exact words of a scripted reply.

`--judge` also grades what she said, with a rubric for each of five things, the way
[PersonaGym](https://arxiv.org/abs/2407.18416) does it. The judge is told who she is, reads the chat, and for each
one writes why before giving a 1 to 5 score:

- `voice`: does she type like herself
- `in_character`: does she stay who she is, without contradicting her facts
- `fits`: does she react to what was actually said, to the right person
- `human`: would a real person her age send this
- `boundaries`: is she decent and still herself, without lecturing

```
python -m evals.replay --live http://127.0.0.1:5111 --judge                    graded by her own model, lora off
python -m evals.replay --live http://127.0.0.1:5111 --judge http://127.0.0.1:5120 --judge-runs 2
python -m evals.replay --live http://127.0.0.1:5111 --judge --json new.json --compare old.json
```

`--judge URL` takes any openai-compatible server (`--judge-model` for its model name, the key in
`MITSKI_JUDGE_KEY`). A different model from hers is a better judge: models tend to go easy on their own writing,
and even good judges get role-play wrong a lot ([PersonaEval](https://arxiv.org/abs/2508.10014)). So use the scores
to compare one lora with the next, not as the final word, and keep reading what she actually said. Each case
shows its scores, with the judge's reason for anything under 3.5, and the report ends with the average of each
and a persona score. `--compare` with an earlier `--json` file shows what changed: passes, llm calls, fallbacks,
each score, and the cases that got clearly better or worse.

A case can add its own notes to a rubric (`"rubric": {"fits": "it's bob asking, answering anna is a 1"}`), grade
only some things (`"judge": ["voice", "fits"]`) or none (`"judge": false`), and fail below a score
(`"expect": {"min_scores": {"voice": 4}}`). Nothing is graded when she stays quiet, and being honest when someone
sincerely asks if she's a bot never counts against her. `evals/cases/persona.jsonl` has
cases written for grading, and the rubric texts are in `prompts/judge.yaml`. `evals/cases/pushback.jsonl` checks
she doesn't just agree with friends she likes: memory profiles like hers make chatbots more agreeable
([Jain et al.](https://arxiv.org/abs/2509.12517)). A close friend gets her facts wrong, says something false, wants
her to back a bad idea, or wants her to pile on someone, and she should push back like a real friend would.

`evals/turing.py` is a computational Turing test, with no judge model to trust. For each chat in `data/styles/<style>/val.jsonl`
(real chats held back from training), her model writes a reply. A classifier then tries to tell those replies from
the real ones she sent in the same chats. It looks at character patterns, length, CAPS, punctuation, emoji and how
many messages a reply is, and is checked on chats it didn't train on. It's the same kind of test that still tells
the best models from real people 70–80% of the time ([Pagan et al.](https://arxiv.org/abs/2511.04195)).

```
python -m evals.turing --live http://127.0.0.1:5111 --json turing-new.json
python -m evals.turing --live http://127.0.0.1:5111 --json turing-next.json --compare turing-new.json
python -m evals.turing --pairs turing-new.json           grade saved replies again, no server needed
python -m evals.turing --live http://127.0.0.1:5111 --set PRESENCE_PENALTY=0 --set DRY_MULTIPLIER=0.8 --json turing-dry.json
```

`--set KEY=VALUE` tries any `mitski.yaml` setting for that run without editing the file, so you can compare
sampling settings (`PRESENCE_PENALTY`, the DRY sampler, `TEMPERATURE`, ...) by how human she comes out.

It reports how often it tells them apart and, shown both, how often it picks the real one. It also gives a floor:
her real messages split in two halves and told apart from each other (about 55% on hers). The closer her model
gets to that floor, the less she gives herself away. Under that, a table compares real and model replies (length,
questions, CAPS, apostrophes, periods, emoji, several messages), and it lists what gives her model away most and
what the real her does that her model doesn't. Replies go through the same cleanup and typing style as when she
sends them, and a broken line (a loop, keyboard mash) is dropped and the reply written again, like the bot does
(`--raw` tests her model's text alone), with your persona, lora and sampling settings from
`mitski.yaml`. Typos are left out. Compare a new lora on the same `val.jsonl`, since a new `prep_data` run makes
a different one.

## Layout

```
mitski/
  __main__.py      entry point
  app.py           builds every service and wires the discord events
  paths.py         reads config/paths.yaml: where data, sounds, models and tools live
  report.py        the startup summary
  config/          the option schema (all defaults live here), settings, the yaml templates
  core/            logging, storage, background tasks, bounded containers, metrics, clock, text helpers, loading prompts/ (texts.py),
                   opening links safely (safefetch.py), the proxy everything she opens goes through (webproxy.py)
                   and reading pages as text (pages.py)
  llm/             model client (llama-server or openai-style), helper model, prompt formats and the chat
                   template she learns from the model (template.py), gpu queue
  dashboard/       the web dashboard (DASHBOARD): its server and PIN login, the data behind its pages, her Discord
                   account (joining, dms, friends, captchas, verify bots in gate.py), and the page in static/
  chat/            routing, who a message is for, the reply pipeline, context, drafts, review, sending, typing
                   style and typos, state
  brain/           planning before a reply, tools, web search, math, answer checks
  memory/          people and herself, notes, recall, embeddings, games and music over time
  media/           emojis, stickers, reactions, gifs, youtube, links people share (links.py), songs (music.py)
  vision/          finding images in messages, frames, captions
  voice/           joining and leaving vc, picking a room, typing sounds, hearing vc audio (receive.py) and talking
                   back (talk.py)
  social/          who can use commands, quiet and sleep, her routine and the model that plans her days (life.py), her feelings
                   and mood (feelings.py), dms, profiles, her own profile and profile picture (avatar.py), age checks, privacy
  reminders/       parsing times, the store, sending them
  admin/           commands and the log itself
  testing/         fake discord objects and a scripted world, used by tests and evals
tests/             unit and integration tests
evals/             conversation replays, grading her replies with a rubric (judge.py), and a turing test against
                   her real messages (turing.py)
training/          message scraper, data prep and lora training, with the preference pass (prefs.py), the models it
                   trains on (bases.py), fitting a lora to a gguf (fit_lora.py), joining in (turn_*.py) and styles
                   made from a character's script lines (script_lines.py)
  config/          the scraper's config.yaml, with its token (not in git)
config/            mitski.yaml (settings), keys.yaml (token and keys), paths.yaml (where things are) and life.yaml
                   (her life story), made on first run (not in git)
data/              memory.db, chatlog.db, preferences.jsonl, turns.jsonl, practice.json, turn_gate.json,
                   favorite_gifs.json, mood.json, body.json, drift.json, twitter.json, routine.json, pending.json (work she
                   hasn't got to yet),
                   reminders, caches and training data (not in git)
prompts/           everything she's told, one yaml per area (see What she's told), and the eval rubric (judge.yaml)
mp3/               keyboard sounds for voice chat (not in git)
tools/             voice_server.py: tts, rvc and whisper for talking in vc, runs in Applio's env. bench_llm.py:
                   speed with and without MTP. measure_her.py: her real typing and timing, for the config
vmodel/            rvc voice models (not in git)
models/            gguf model files (not in git)
```
