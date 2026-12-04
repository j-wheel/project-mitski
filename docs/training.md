# Training her lora

[Back to the README](../README.md)

## Table of Contents

- [Training](#training)
- [The preference pass](#the-preference-pass)
- [Teaching her when to join in](#teaching-her-when-to-join-in)
- [Scraping messages](#scraping-messages)

## Training

1. Get her old messages into `data/messages.jsonl` (see [Scraping messages](#scraping-messages)), and set `PERSONA`,
   `STYLE_NOTE` and `NAME_TRIGGERS` in `mitski.yaml` first. Training reads them from there, along with `TIMEZONE`.
2. `python -m training.prep_data` makes `data/train.jsonl`, `data/val.jsonl`, `data/preview.txt` and
   `data/persona.yaml`, a copy of the text she's trained with. The bot has to use that same text, so if you change
   `PERSONA` or `STYLE_NOTE` afterwards, her lora should be trained again.
3. `python -m training.train_qwen` trains the lora on the 0bserverx model (`BASE_MODEL`) and writes
   `out_mitski2/mitski-lora-f16.gguf` (the `lora_out` folder in `config/paths.yaml`). Converting it to gguf needs a
   llama.cpp checkout (`llama_cpp_repo`, or `llama.cpp` in the project or home folder); without one it prints the
   command to run later.

`PRECISION: "auto"` trains in bf16 on a GPU with 60GB or more and in 4-bit below that. Qwen3.8 loses more from
4-bit training than most models, so a rented 80GB card (an H100 or H200 by the hour) gives a better lora. To train
there, run `prep_data` at home and copy over the code (`mitski/`, `training/`, `prompts/`) and `data/train.jsonl`,
`data/val.jsonl`, `data/persona.yaml` and `data/preferences.jsonl`. Leave `config/` at home: training doesn't need
your token, and the default paths work there. The script stops early if the val loss stops improving
(`EARLY_STOP`) and keeps the best checkpoint.

Examples longer than `MAX_SEQ_LEN` lose their oldest messages until they fit instead of being skipped, and every
example's masking is checked before training starts. Some examples where she answered a question get the same
`What to tell them: ...` note the bot gives her at runtime, so the lora learns to use it.

Both scripts build prompts with `mitski/llm/prompt_format.py`, the same code the bot uses, so what she's
trained on looks exactly like what she sees when she runs. Run them from the project folder.

## The preference pass

While she runs, `PREFERENCE_LOG` collects pairs in `data/preferences.jsonl`: a draft the bot rejected (it echoed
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
- `PREF_EPOCHS`, `PREF_LR`, `PREF_GRAD_ACCUM`, `PREF_BETA`, `PREF_GAMMA`: the pass itself. The defaults are
  careful, and the pass takes a few minutes for a few hundred pairs.

The lora from before the pass is kept in `out_mitski2/lora-sft`. With 20 or more pairs, `PREF_VAL_SHARE` of them
are held back, and the log shows how often she prefers the redo on those before and after the pass. If that number
goes down, the pass made her worse: convert `lora-sft` instead, or lower `PREF_LR`.

## Teaching her when to join in

The turn gate learns from the real her when to speak up in a group chat. Her scraped messages keep the few
messages before each of hers, which shows every point where someone else had just spoken. If she was the next to
talk, that point counts as a "speak", otherwise as a "stay quiet". This is the labelling
[Speak or Stay Silent](https://arxiv.org/abs/2603.11409) uses.

```
python -m training.turn_data              data/messages.jsonl -> data/turn_points.jsonl
python -m training.turn_gate              trains it, needs her embedding server (MEMORY_EMBED_URL) running
```

`turn_data` sorts the points into named, involved, bystander and mentioned (talked about, not to). Pass
`--names` with what people actually called the person whose messages these are: her `NAME_TRIGGERS` may not be
the name they used. `turn_gate` embeds each chat once (cached in `data/turn_gate_vectors.npz`) and trains a small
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

The result goes to `data/turn_gate.json`, and `!reload` uses it. `!stats` shows how often it lets her thoughts
run. Raise `TURN_GATE_THRESHOLD` if she thinks about joining in too often, or set `TURN_GATE: false` to go back to
`THOUGHT_EVERY`.

For a stronger gate, `python -m training.train_turns` trains a small turn LoRA on the same decisions, on a
rented GPU. It uses the paper's settings: rank 32, alpha 64, learning rate 1e-4, 3 epochs, speak and quiet evened
out. It answers one word, "speak" or "quiet", and it's trained on the same base model as her style LoRA. The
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
   server, `GUILD_ID`. Messages are saved to `data/messages.jsonl`, where `prep_data` reads them. `OUTPUT` changes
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
