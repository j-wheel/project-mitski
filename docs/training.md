# Training her lora

[Back to the README](../README.md)

## Table of Contents

- [Training](#training)
  - [Styles](#styles)
  - [Qwen4 loras](#qwen4-loras)
  - [Qwen3.5-9B loras](#qwen35-9b-loras)
  - [Styles from a character's lines](#styles-from-a-characters-lines)
- [The preference pass](#the-preference-pass)
- [Teaching her when to join in](#teaching-her-when-to-join-in)
- [Scraping messages](#scraping-messages)

## Training

Everything below works on one style at a time (see [Styles](#styles)): its files are in `data/styles/<style>/`.

1. Get her old messages into `messages.jsonl` there (see [Scraping messages](#scraping-messages)), and set `PERSONA`,
   `STYLE_NOTE` and `NAME_TRIGGERS` in `mitski.yaml` first. Training reads them from there, along with `TIMEZONE`.
2. `python -m training.prep_data` makes `train.jsonl`, `val.jsonl`, `preview.txt` and `persona.yaml` (a copy of the
   text she's trained with) next to it. The bot has to use that same text, so if you change `PERSONA` or
   `STYLE_NOTE` afterwards, her lora should be trained again.
3. `python -m training.train_qwen` trains the lora on the 0bserverx model (or Qwen4, see [Qwen4 loras](#qwen4-loras)) and
   writes `mitski-lora-f16.gguf` to `lora_out` in `config/paths.yaml` (`out_mitski2/<style>/`). Converting it to gguf
   needs a llama.cpp checkout (`llama_cpp_repo`, or `llama.cpp` in the project or home folder); without one it prints
   the command to run later.

Every script prints which style it's on before it starts.

`PRECISION: "auto"` trains in bf16 on a GPU with 60GB or more and in 4-bit below that. Qwen3.8 loses more from
4-bit training than most models, so a rented 80GB card (an H100 or H200 by the hour) gives a better lora. To train
there, run `prep_data` and `turn_data` at home and copy over the code (`mitski/`, `training/`, `prompts/`) and
`data/styles/`. Leave `config/` at home: training doesn't need your token, and the default paths work there, so pick
the style with `MITSKI_STYLE=<name>`. The script stops early if the val loss stops improving (`EARLY_STOP`) and keeps
the best checkpoint.

### Styles

A style is one person's messages and everything made from them, so she can have more than one lora (say `red` and
`rene`) without their files mixing. `style:` in `config/paths.yaml` picks one, `MITSKI_STYLE=<name>` overrides it for
one run. Each style keeps its own:

```
data/styles/<style>/messages.jsonl      her scraped messages (the scraper writes here)
data/styles/<style>/train.jsonl, val.jsonl, preview.txt, persona.yaml   from prep_data
data/styles/<style>/preferences.jsonl   pairs logged while that style's lora runs, for its preference pass
data/styles/<style>/practice.json       which of its chats she's practised on
data/styles/<style>/turn_points.jsonl, turn_gate.json, turn_gate_vectors.npz   joining in
out_mitski2/<style>/                    its loras ({style} in a paths.yaml path becomes the name)
```

The persona is shared: every style is trained with the same `PERSONA` and `STYLE_NOTE`, unless the style has its own
`persona.source.yaml` (a different character, see [Styles from a character's lines](#styles-from-a-characters-lines)). With no style set, all of it
sits straight in `data/` like before. `python tools/move_to_style.py <name>` moves `data/messages-<name>.jsonl` into
its folder; add `--flat` to also move the files sitting straight in `data/`, and `--lora out_mitski2` to move a lora
folder's files into `out_mitski2/<name>/` (`--dry-run` shows the plan). Stop the bot and llama-server first.

Examples longer than `MAX_SEQ_LEN` lose their oldest messages until they fit instead of being skipped, and every
example's masking is checked before training starts. Some examples where she answered a question get the same
`What to tell them: ...` note the bot gives her at runtime, so the lora learns to use it.

Both scripts build prompts with `mitski/llm/prompt_format.py`, the same code the bot uses, so what she's
trained on looks exactly like what she sees when she runs. Run them from the project folder.

### Qwen4 loras

Training follows `PROMPT_FORMAT`: with `"qwen4"` it trains on `Qwen/Qwen4-35B-A3B` in Qwen4's own chat format, with
`"qwen"` / `"qwen3.8"` on the 0bserverx Qwen3.8. `MITSKI_TRAIN_BASE=qwen4` (or `qwen3.8`) picks one without a config,
like on a rented GPU. `train.jsonl` doesn't depend on the model, so `prep_data` doesn't need running again.

The `qwen4` setup in `paths.yaml` sets `lora_out` to `out_qwen4/{style}`, so a Qwen4 lora never overwrites the Qwen3.8 one,
and `llm_lora` / `llm_turns_lora` already point there, so a launch script can load them once they exist. Following Unsloth's
Qwen4 guide, only the attention layers get a lora. The experts, the n-gram embedding and vision stay frozen.

Qwen4-35B-A3B is 57B weights with its n-gram embedding, 114GB in bf16, so it doesn't fit a 24GB card. 4-bit isn't
documented by Unsloth for it and may not load at all. Rent a GPU with 96GB or more (RTX PRO 6000, H200) and lots of
system RAM, and set `PRECISION = "bf16"`:

```
MITSKI_TRAIN_BASE=qwen4 MITSKI_STYLE=red python -m training.train_qwen
MITSKI_TRAIN_BASE=qwen4 MITSKI_STYLE=red python -m training.train_turns
```

Converting the lora needs a llama.cpp checkout new enough to know Qwen4 (`git pull` in `llama_cpp_repo`). Copy the
two `.gguf` files (and the turn lora's `.json`) home into `out_qwen4/<style>/`.

Some Qwen4 ggufs (Unsloth's) store each linear-attention layer's `in_proj_qkv` and `in_proj_z` as one tensor,
`attn_qkv_gate`, but newer llama.cpp writes a lora for them as two (`attn_qkv`, `attn_gate`), and llama-server then
refuses it ("LoRA tensor ... does not exist in base model"). `python -m training.fit_lora <lora.gguf> --base
<model.gguf>` joins them into one lora of twice the rank, which changes the model exactly the same way, but only
where that model has them joined, and checks every tensor against it. Training leaves the lora as llama.cpp writes
it, so run this once against the model you'll load it on (a launch script can do it before every start), and the
same lora works on either kind of gguf. The original is kept as `.unfused.gguf`.

The same goes for other Qwen4 variants. For `synthetic0x/Qwen4-35B-A3B-Heretic` (the same model with refusals
edited out), train with `MITSKI_TRAIN_BASE=qwen4-heretic` and run it with a setup for it in `paths.yaml` (see
[paths.yaml and switching models](setup.md#pathsyaml-and-switching-models)). A lora from the plain Qwen4 loads on it too, but fits best on the model it was trained on.

### Qwen3.5-9B loras

`MITSKI_TRAIN_BASE=qwen3.5-9b` (or `PROMPT_FORMAT: "qwen3.5"`) trains on `Qwen/Qwen3.5-9B` in the same chat format as
Qwen3.8. It's a small dense model, so its lora covers the MLP layers as well as attention. It's 18GB in bf16: a 48GB
card trains it in bf16 in minutes, and a 24GB card (a 3090, with nothing else on it) trains it in 4-bit. The lora
goes on any quant of it, like `unsloth/Qwen3.5-9B-GGUF`'s `Qwen3.5-9B-Q4_K_M.gguf`. It fits best on the official
weights: an abliterated or heretic 9B was changed after training, so the lora may sound a little off on it.

### Styles from a character's lines

`python -m training.script_lines` turns a character's lines from a script or transcript into `messages.jsonl` for a
style, for a lora that talks like that character. Scripts only have her side, so the model at `LLM_URL` writes
the other person's messages, in casual Discord style, with her loras switched off for it. Each run is cached in
`context_cache.jsonl`, so running it again only writes what's missing.

```
MITSKI_STYLE=<name> python -m training.script_lines <her lines.txt> --mixed <scenes.txt> --rules lines.yaml --persona persona.yaml
```

- Plain files hold only her lines: one speech per `"quoted block"`, a line per message. `--mixed` files are one line
  per line from several unnamed speakers. Only lines that clearly sound like her are kept from those.
- The rules file names her, who she talks to (swapped for the person in the chat, but only where she's talking to
  them), plot names and phrases whose lines are dropped, and what marks a line as hers or someone else's.
- Gore, sexual lines, harm to children, slurs and lines begging to die are always dropped. Letters are too.
- `--persona` takes a yaml with `PERSONA` and `STYLE_NOTE` and saves just those two as the style's
  `persona.source.yaml`, which `prep_data` then trains with instead of `mitski.yaml`'s.
- `--dry-run` only reads and filters. Every block and why it was kept or dropped is in `lines_review.txt`
  (dropped lines inside a kept block are marked `x`).

Then `prep_data` and `train_qwen` as usual. Skip the turn lora: a script has no real chat timing to learn from.

## The preference pass

While she runs, `PREFERENCE_LOG` collects pairs in `data/styles/<style>/preferences.jsonl`: a draft the bot rejected (it echoed
someone, sounded like an assistant, talked about herself in third person, didn't answer, failed the safety check,
...) next to the redo it sent instead. Once there are `PREF_MIN_PAIRS` (150) of them, `train_qwen` adds a short
second pass after the normal training that teaches her lora to prefer the redo, so the bot needs fewer redos. It
uses SimPO (no reference model, so it fits next to the lora) plus a little normal training on the redo
(`PREF_NLL`) so she doesn't drift away from how she talks.

- `PREF_STAGE`: `"auto"` (run once there are enough pairs), `"on"` (always) or `"off"`.
- `PREF_SOURCES`: by default, pairs where she wrote the redo herself (`"her"`) and pairs from her practice
  (`"practice"`, her real reply against her worst practice one). Add `"plain"` to also learn from third-try
  answers written by the plain model in her style.
- `PREF_KINDS`: a list such as `["robotic", "echo"]` to learn only from some kinds of redo, `None` for all.
- `PREF_MAX_SEQ_LEN` (4096): pairs keep her whole prompt from when they were logged (persona, notes, memories), so
  they're much longer than training examples, about 3,600 tokens typically. Longer pairs are left out of the pass.
- `PREF_EPOCHS`, `PREF_LR`, `PREF_GRAD_ACCUM`, `PREF_BETA`, `PREF_GAMMA`: the pass itself. The defaults are
  careful, and the pass takes a few minutes for a few hundred pairs.

Each pair keeps the prompt she had when it was logged. After changing `PERSONA` or her life story, run
`prep_data` and then `python -m training.refresh_prefs` (`--dry-run` first to see what it'd do): it puts the current
persona in every pair, swaps old life facts listed in `OLD_FACTS` for their new text, and drops pairs whose replies
are about `DROP_WORDS`, since those can now teach the opposite of who she is. The old file is kept as a `.bak`.

The lora from before the pass is kept in `out_mitski2/lora-sft`. With 20 or more pairs, `PREF_VAL_SHARE` of them
are held back, and the log shows how often she prefers the redo on those before and after the pass. If that number
goes down, the pass made her worse: convert `lora-sft` instead, or lower `PREF_LR`.

## Teaching her when to join in

The turn gate learns from the real her when to speak up in a group chat. Her scraped messages keep the few
messages before each of hers, which shows every point where someone else had just spoken. If she was the next to
talk, that point counts as a "speak", otherwise as a "stay quiet". This is the labelling
[Speak or Stay Silent](https://arxiv.org/abs/2603.11409) uses.

```
python -m training.turn_data              messages.jsonl -> turn_points.jsonl (in data/styles/<style>/)
python -m training.turn_gate              trains it, needs her embedding server (MEMORY_EMBED_URL) running
```

`turn_data` sorts the points into named, involved, bystander and mentioned (talked about, not to). Pass
`--names` with what people actually called the person whose messages these are: her `NAME_TRIGGERS` may not be
the name they used. `turn_gate` embeds each chat once (cached in `data/styles/<style>/turn_gate_vectors.npz`) and trains a small
classifier on the chat plus a few simple signals:
- whether she was named
- whether she just spoke, and how long ago
- a question mark or an unfinished message
- message length and how many others are talking

It's checked on the latest 15% of her chats, which it never trained on. It also trains a version on the simple
signals alone and keeps whichever does better. That one needs no embedding server at all.

The report gives the numbers that matter for a bot, compared with always speaking and always staying quiet:
- balanced accuracy
- how often she's right when the gate lets her speak
- how many of her real turns it catches
- false interruptions per 100 messages

The result goes to `data/styles/<style>/turn_gate.json`, and `!reload` uses it. `!stats` shows how often it lets her thoughts
run. Raise `TURN_GATE_THRESHOLD` if she thinks about joining in too often, or set `TURN_GATE: false` to go back to
`THOUGHT_EVERY`.

For a stronger gate, `python -m training.train_turns` trains a small turn LoRA on the same decisions, on a
rented GPU. It uses rank 32, alpha 64, learning rate 1e-4 and 2 epochs, with speak and quiet evened out. The
paper used 3 epochs, but evening out repeats each "speak" example about twice per epoch, so a third pass mostly
memorises them. It answers one word, "speak" or "quiet", and it's trained on the same base model as her style LoRA. The
script reports the same numbers as `turn_gate`, before and after training. It writes
`mitski-turns-lora-f16.gguf` plus a `.json` file holding its threshold. Put both where `llm_turns_lora` in
`paths.yaml` points.

llama-server then loads it next to her style LoRA (both in one `--lora`, comma separated, see
[Setup](setup.md)), and each request sets every LoRA's scale. Her replies run
with only her style LoRA, helper jobs with neither, and the turn decisions with only the turn LoRA. That way it
never changes how she writes. The cheap gate still runs first and rules out the obvious "quiet" moments for
free, and the turn LoRA decides the rest from the probability of "speak" in one generated token.
`TURN_GATE_THRESHOLD` overrides its threshold too.

Expect a solid improvement, not perfection: "she spoke next" is a noisy label. In the paper, people only agreed
with each other moderately, and the best trained models were about as good as a person. A tenth of the times the
gate says no go to `data/turns.jsonl` too (`TURN_LOG`), with what happened after. If someone asked for her
anyway, the gate was wrong, which is the data for training it better next time.

## Scraping messages

`training/message_scraper.py` collects one person's discord messages into the jsonl file `prep_data` reads.

1. Run `python training/message_scraper.py` once. It creates `training/config/config.yaml` and exits.
2. In that file set `TOKEN` (a user account token), `TARGET_ID` (whose messages to collect) and, to stick to one
   server, `GUILD_ID`. Messages are saved to `data/styles/<style>/messages.jsonl`, where `prep_data` reads them. `OUTPUT` changes
   that path, relative to the project folder.
3. Run it again. It searches every server the account is in (or just `GUILD_ID`), age-restricted channels included,
   oldest messages first. After that it keeps running and saves new messages as they're sent, until you stop it.

It remembers where it got to in `progress.json` next to the output file, so you can stop and restart it without
getting duplicates. If discord is still indexing a server's old messages it tells you, and a later restart picks up
what it missed.

Each line has the message, its server, channel and time, the message it replied to, and up to `CONTEXT_MSGS` messages
before it. Those are marked `target` or `other`, without names. Mentions are removed, links too unless `KEEP_URLS` is
on, and messages with only an attachment are skipped. Context takes one extra request per message, and
`REQUEST_DELAY` sets the pace.

The output includes other people's messages, so scrape your own account or someone who's agreed to it, and keep the
file private. The scraper runs on a user account like the bot does, so the warning at the top of this page applies
here too.
