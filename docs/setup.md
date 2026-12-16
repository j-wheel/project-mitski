# Setup

[Back to the README](../README.md)

## Table of Contents

- [What you need](#what-you-need)
- [Install](#install)
- [Her config files](#her-config-files)
- [Start her model](#start-her-model)
- [Choosing her model](#choosing-her-model)
  - [Which model for your GPU](#which-model-for-your-gpu)
  - [Qwen4 35B-A3B](#qwen4-35b-a3b)
  - [Qwen3.5 9B](#qwen35-9b)
  - [Ollama, LM Studio and hosted APIs](#ollama-lm-studio-and-hosted-apis)
- [Loras](#loras)
  - [Loading a lora](#loading-a-lora)
  - [A lora someone sent you](#a-lora-someone-sent-you)
  - [Loras on Qwen4](#loras-on-qwen4)
- [Better memory](#better-memory)
- [Run her](#run-her)
- [Optional extras](#optional-extras)
- [paths.yaml and switching models](#pathsyaml-and-switching-models)

## What you need

- Python 3.11 or newer
- [llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server`. Grab a release build for your GPU from its
  releases page (on Windows, the CUDA zip for an NVIDIA card). Any OpenAI-style server works too, with a few features
  off (see [Ollama, LM Studio and hosted APIs](#ollama-lm-studio-and-hosted-apis))
- A model in GGUF format. Which one depends on your GPU: see [Which model for your GPU](#which-model-for-your-gpu)
- The `hf` command to download models: `pip install -U huggingface_hub`
- A Discord account for her. This uses discord.py-self on a user account, which is against Discord's terms of
  service, so use a throwaway and expect it might get banned
- Optional: ffmpeg on PATH, for voice chat and looking at videos

## Install

```
git clone https://github.com/j-wheel/project-mitski.git
cd project-mitski
python -m venv venv
```

Activate the venv (`venv\Scripts\activate` on Windows, `source venv/bin/activate` elsewhere), then:

```
pip install -r requirements.txt
```

That installs everything. For less, `pip install -e .` installs only what she needs to chat, and the extras add the
rest, like `pip install -e .[media,search]`:

| Extra | What it's for |
|---|---|
| `voice` | voice chat and calls (`VOICE_MODE`) |
| `media` | seeing images, emoji names, youtube transcripts, clean text from web pages, making memes |
| `search` | free web search through ddgs |
| `memory` | finding memories by meaning (`MEMORY_EMBED_URL`) |
| `proxy` | sending her web traffic through a proxy or VPN (`WEB_PROXY`) |
| `games` | playing the Wordle activity (also run `python -m playwright install chromium` once) |
| `all` | all of the above |

Without an extra, the things it's for are just skipped.

## Her config files

Run her once:

```
python -m mitski
```

She creates three files in `config/` and exits. None of them go in git.

- `config/mitski.yaml`: every setting, each with a comment explaining it. Set at least `CHANNELS` (the channel ids
  she talks in), `LOG_CHANNEL`, `COMMAND_CHANNEL` and `OWNER_ID` (your user id), then give her a personality (see
  [Make her your own](personality.md))
- `config/keys.yaml`: her Discord token, and any api keys (giphy, search, X, a hosted model's key, `WEB_PROXY`)
- `config/paths.yaml`: where things are on this pc: her model files, llama-server, loras, her data folder. Relative
  paths are from the project folder and `~` is your home folder. See
  [paths.yaml and switching models](#pathsyaml-and-switching-models)

Set `MITSKI_HOME` to run her from a different folder than the project (config is looked up there).

## Start her model

The default model is 0bserverx's Qwen3.8 27B (Q4), which fits a 24 GB card:

```
hf download 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF RVN-Q4_K_M-multilingual.gguf --local-dir models
hf download unsloth/Qwen3.8-27B-GGUF mmproj-F16.gguf --local-dir models
llama-server -m models/RVN-Q4_K_M-multilingual.gguf --mmproj models/mmproj-F16.gguf -ngl 99 -np 3 -c 36864 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

- `--mmproj` lets her see images with her own model. Leave it out and set `VISION_URL` to use another model for that
- `-np 3` gives three slots of 12288 tokens each (`-c` is split between them). She keeps each channel on its own slot,
  and helper jobs (notes, planning, checks) always use the last one. That way the long start of her prompt, which
  stays the same from reply to reply, is read from llama-server's cache instead of again every time. `!stats` shows
  how much of her prompts came from the cache. Slots also let her work in parallel: with 2 or more, her helper jobs
  (memory notes, thinking things over, server notes, maintenance) run side by side on the free slots instead of one
  at a time, and one slot always stays free for a reply, which still bumps background work like before. More slots
  (`-np 4`) means more of it at once, but each slot gets less of `-c`, so raise `-c` with it
- the q8 KV cache (`-ctk`/`-ctv`) halves the memory the context takes, for almost no loss
- if you have the VRAM, a bigger quant of the same model (`RVN-Q5_K_M` or `RVN-Q6_K`) writes a little better, and a
  Q8 mmproj saves about half a GB over the F16 one

`LLM_URL` in `mitski.yaml` points at this server (`http://127.0.0.1:5111` by default).

## Choosing her model

Nothing in her is tied to one model. Her model is whatever `LLM_URL` points at, and `PROMPT_FORMAT` says how to talk
to it:

- `auto` (the default) works with any GGUF on llama-server. When she starts, she sends a few made-up chats through the
  model's own chat template, works out how it wraps each part, and only uses it once her own rendering of a different
  chat matches the template exactly. If the template has no system messages mid chat (Qwen3.x, Gemma, Mistral), her
  notes for a reply go in with the last message instead (`NOTES_PLACEMENT`). If the template can't be read she falls
  back to `qwen` and says so in the log
- a named format when she has a lora, because a lora needs the exact format it was trained with: `qwen` (Qwen3.x,
  also `qwen3.5` or `qwen3.8`), `qwen4` (Qwen4, thinking off), `v7` or `v3` (Mistral)

Her helper jobs (memory notes, planning, searching) use her own model with every lora switched off, unless
`NOTES_URL` points at another one. Images go to her own model unless `VISION_URL` does.

### Which model for your GPU

| Your GPU | Model | Notes |
|---|---|---|
| 8 to 12 GB | Qwen3.5 9B (Q4_K_M) | small and quick, see [Qwen3.5 9B](#qwen35-9b) |
| 16 GB+ with 64 GB of RAM | Qwen4 35B-A3B or its Heretic version (IQ4_XS) | the experts live in RAM, about 14 GB of VRAM, see [Qwen4 35B-A3B](#qwen4-35b-a3b) |
| 24 GB | Qwen3.8 27B (Q4_K_M), the default | everything on the GPU |

Leave a few GB for her embedding model and reranker (see [Better memory](#better-memory)) and, if you use it, the
voice server.

### Qwen4 35B-A3B

Qwen4-35B-A3B is a mixture of experts: 35B weights, 3B used per token, plus an 11.5 GB n-gram embedding (the
"engram") that only needs RAM. It needs a llama.cpp build from #33626 or later. Set `PROMPT_FORMAT: qwen4`.

With 32 GB+ of RAM, the best way to run it keeps the engram and all 256 experts in RAM and only caches the experts
she uses most on the GPU, so its VRAM use is a number you pick:

```
hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ4_XS/*" "mmproj-BF16.gguf" --local-dir models/Qwen4
llama-server -m models/Qwen4/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf --mmproj models/Qwen4/mmproj-BF16.gguf -ot per_layer_token_embd=CPU --load-mode mmap --lazy-mode on --cpu-moe --moe-cache-mib 8192 --moe-cache-cpu-share 0.9 -b 2048 -ub 2048 --spec-type draft-mtp --spec-draft-n-max 2 -ngl 99 -np 3 -c 61440 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

- `-ot per_layer_token_embd=CPU` keeps the 11.5 GB engram in RAM (it only reads a few rows per token)
- `--cpu-moe` keeps every expert in RAM, and `--moe-cache-mib` is how much of the GPU caches the busy ones. On a 3090
  with 64 GB of RAM: about 14 GB of VRAM in all with 8192, against about 20.5 GB keeping all but 4 layers of experts
  on the GPU (`--n-cpu-moe 4`), at the same writing speed (about 95 tokens a second). Prompts read about 40% slower
  once warm, and the first one after a start is slow while the cache fills. A bigger cache wasn't faster there
- `--moe-cache-cpu-share 0.9`: most experts that aren't cached run on the CPU, the rest get uploaded so the cache
  keeps up with what she talks about
- `-b 2048 -ub 2048` sends the experts over once per 2048 prompt tokens instead of every 512
- the model has its own MTP head, so `--spec-type draft-mtp` drafts tokens with no second model
- its cache is small (10 of 40 layers keep one), so `-c 61440` costs little

`UD-Q4_K_XL` (36 GB) writes a little better and, with the experts in RAM, takes no more VRAM.

**The Heretic version** (`synthetic0x/Qwen4-35B-A3B-Heretic-GGUF`) is the same model with refusals edited out. It runs
with the same flags, and its MTP head is a separate file:

```
hf download synthetic0x/Qwen4-35B-A3B-Heretic-GGUF Qwen4-35B-A3B-Heretic-IQ4_XS.gguf mmproj-Qwen4-35B-A3B-Heretic-BF16.gguf --local-dir models/Qwen4-Heretic
```

Swap the model and mmproj paths above, and for MTP use `--spec-type draft-mtp -md <the mtp gguf> --spec-draft-n-max 2`
(`mtp-Qwen4-35B-A3B-Heretic-Q8_0.gguf` in the same repo). Leave MTP off if it freezes on your machine.

Qwen's own sampling for chat without thinking is `TEMPERATURE: 0.7`, `TOP_P: 0.8`, `TOP_K: 20`, `MIN_P: 0` and
`PRESENCE_PENALTY: 1.5`. With a style lora, see the comment next to them in `mitski.yaml`.

### Qwen3.5 9B

A small dense model for 8 to 12 GB cards. Set `PROMPT_FORMAT: qwen3.5`:

```
hf download unsloth/Qwen3.5-9B-GGUF Qwen3.5-9B-Q4_K_M.gguf mmproj-F16.gguf --local-dir models/Qwen3.5-9B
llama-server -m models/Qwen3.5-9B/Qwen3.5-9B-Q4_K_M.gguf --mmproj models/Qwen3.5-9B/mmproj-F16.gguf -ngl 99 -np 3 -c 65536 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

It takes about 6 GB plus its context. On an 8 GB card, lower `-c` (try 24576) and leave out the mmproj if it doesn't
fit.

### Ollama, LM Studio and hosted APIs

Any server with an OpenAI-style `/v1/chat/completions` works with `LLM_API: openai`:

1. Point `LLM_URL` at it, like `http://127.0.0.1:11434` for Ollama or `http://127.0.0.1:1234` for LM Studio. vLLM,
   koboldcpp and hosted APIs work the same way.
2. Set `LLM_MODEL` to the model's name, or leave it empty for the server's first one.
3. For a hosted API, put its key in `config/keys.yaml` as `LLM_KEY`.
4. Set `LLM_CONTEXT` to the model's context size, so long chats get cut to fit.

Some things only llama-server can do, so with `LLM_API: openai` they're off: loras (they need per-request lora
scales), separate cache slots per chat, sending the start of her prompt ahead for the prompt cache, and thinking
before memory notes. Everything else works the same.

## Loras

A lora changes how her model writes without replacing it. She can use two:

- a **style lora**, trained on someone's real messages, so she talks like them. It's on for her replies and off for
  helper jobs
- a **turn lora**, trained on when that person joined in, so she knows when to speak up. It comes with a `.json` file
  next to it holding its threshold

You can [train your own](training.md) on your chat logs, or use one someone made. Either way a lora only works on the
model it was trained on (any quant of it), in the format it was trained with.

### Loading a lora

Give llama-server both loras in one `--lora`, separated by a comma, and load them switched off (she turns each on
per request):

```
llama-server -m <model> ... --lora loras/mitski-lora-f16.gguf,loras/mitski-turns-lora-f16.gguf --lora-init-without-apply
```

Newer llama-server builds only keep the last of several `--lora` flags, which is why it's one list. Then:

- set `PROMPT_FORMAT` to the format it was trained with (`qwen`, `qwen3.5`, `qwen4`), not `auto`
- put the `PERSONA` and `STYLE_NOTE` it was trained with into `mitski.yaml`, word for word. Training writes them to a
  `persona.yaml` next to its data, and she sounds off with a different persona
- optionally set `llm_lora` and `llm_turns_lora` in `paths.yaml` to the files, so launch scripts can find them

The startup log and `!models` show each lora llama-server loaded, what it's for and when the file was made, so you
can check it's the right one.

### A lora someone sent you

A shared lora usually comes with its gguf, a `persona.yaml` (or `persona.txt`) and a note saying which model it's
for. Download that model, load the lora as above, copy the persona into `mitski.yaml`, and set `PROMPT_FORMAT` to
match. Without a turn lora she decides when to join in the usual way (`THOUGHT_EVERY`, or a trained turn gate).

### Loras on Qwen4

Some Qwen4 ggufs (Unsloth's) store each linear-attention layer's two input tensors as one, and llama-server then
refuses a lora that has them as two ("LoRA tensor ... does not exist in base model"). Fit the lora to the model you
run, once, before loading it:

```
python -m training.fit_lora loras/mitski-lora-f16.gguf loras/mitski-turns-lora-f16.gguf --base <the model's gguf>
```

It joins them into one lora of twice the rank, which changes the model exactly the same way, only where that model
has them joined, and checks every tensor against it. If nothing needed joining it says `fused 0 pairs, every tensor
fits the base model`. The original is kept as `.unfused.gguf`.

## Better memory

She remembers by keywords and tags out of the box. Two small extra servers make it much better.

An **embedding model** finds memories and old chats by meaning ("my dog" finds "my puppy"). Set `MEMORY_EMBED_URL`
to its port:

```
hf download Qwen/Qwen3-Embedding-0.6B-GGUF Qwen3-Embedding-0.6B-Q8_0.gguf --local-dir models
llama-server -m models/Qwen3-Embedding-0.6B-Q8_0.gguf --embedding --pooling last -ngl 99 -c 8192 -b 2048 -ub 2048 --port 5112
```

A **reranker** sorts what she remembers by how well it fits before it goes in her prompt. Set `RERANK_URL` to its
port. Use the ggml-org file: some other conversions give every document the same score, and she turns reranking off
when she sees that:

```
hf download ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF --local-dir models
llama-server -m models/qwen3-reranker-0.6b-q8_0.gguf --reranking -ngl 99 -c 8192 -b 2048 -ub 2048 --port 5114
```

Both take about 1 GB of VRAM. With 2 GB more each, the 4B versions find and sort her memories noticeably better:
`Qwen3-Embedding-4B-Q4_K_M.gguf` from `Qwen/Qwen3-Embedding-4B-GGUF`, and `Qwen3-Reranker-4B-Q4_K_M.gguf` from
`Voodisss/Qwen3-Reranker-4B-GGUF-llama_cpp` (benchmarked to score like the full-size model). Switching embedding
models is safe: she notices the new model by the name its server reports, drops the old vectors and reads her memory
and chat history again in the background.

Start them after her main model so it gets its VRAM first. If the GPU is full, run them on the CPU with
`--device none -ngl 0`: Windows doesn't fail when VRAM runs out, it quietly spills into system RAM and slows
everything down.

## Run her

```
python -m mitski
```

Or `mitski` after `pip install -e .`. `--voice voice|typing|off` overrides `VOICE_MODE` for that run. Type `!help` in
your command channel to see her commands. She's safe to close at any time, and `!reload` reloads her without
restarting llama-server.

## Optional extras

- **Voice chat**: start the voice server so she can talk in vc in her own RVC voice (see [Talking in vc](voice.md)),
  and put an `asmr.mp3` with keyboard sounds in `mp3/` for her typing sound
- **Web dashboard**: `DASHBOARD` (see [Dashboard](dashboard.md))
- **Hiding your ip** from every site she opens or searches: `WEB_PROXY` in `config/keys.yaml`, a SOCKS5 or HTTP
  proxy like `socks5://user:pass@host:1080` (needs the `proxy` extra). With a WireGuard VPN such as Mullvad,
  [wireproxy](https://github.com/windtf/wireproxy) runs the VPN for her alone: point its config at the VPN's `.conf`
  with a `[Socks5]` section on `127.0.0.1:25344` and use `socks5://127.0.0.1:25344`. Discord stays direct. If the
  proxy is down, her lookups fail rather than going around it, and the startup log shows the ip her traffic leaves
  from
- **Wordle**: `WORDLE`, with the `games` extra and `python -m playwright install chromium`
- **Her X account**: `TWITTER`, with the keys in `config/keys.yaml` (see [Everything she does](features.md))
- **Which device she shows up as**: `SESSION_CLIENT` (web, pc, mac, linux, phone, xbox or auto with her routine)

## paths.yaml and switching models

Every file and folder outside the settings lives in `config/paths.yaml`: her `data` and `sounds` folders,
llama-server and its model, mmproj, loras and embedding files, the Applio folder and voice model, `wireproxy` and its
config, and the lora output and llama.cpp checkout for training. The bot, `tools/voice_server.py` and the training
scripts all read it, and so can your own launch scripts: `python mitski/paths.py llm_model` prints that path.

To keep several models side by side, add a setup at the bottom of `paths.yaml`: a named block that only lists what it
changes. `use:` picks one (empty = just the names at the top), and `MITSKI_SETUP=<name>` overrides it for one launch.
`python mitski/paths.py use` prints the setup in use.

```yaml
use: "qwen4"
qwen4:
  llama_server: "C:/llama-qwen4/llama-server.exe"
  llm_model: "models/Qwen4/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
  llm_mmproj: "models/Qwen4/mmproj-BF16.gguf"
  llm_lora: "out_qwen4/{style}/mitski-lora-f16.gguf"
  llm_turns_lora: "out_qwen4/{style}/mitski-turns-lora-f16.gguf"
  llm_args: "-ot per_layer_token_embd=CPU --cpu-moe --moe-cache-mib 8192 -c 61440"
qwen35:
  llm_model: "models/Qwen3.5-9B/Qwen3.5-9B-Q4_K_M.gguf"
  llm_mmproj: "models/Qwen3.5-9B/mmproj-F16.gguf"
  llm_lora: ""
  llm_turns_lora: ""
  llm_args: "-c 65536"
```

Switching models also means switching `PROMPT_FORMAT` in `mitski.yaml` to that model's format.

`llm_args` holds the llama-server flags that belong to one model (what goes to RAM, speculative decoding, its
context), so a launch script can stay the same for every model and just add them: `python mitski/paths.py llm_args`
prints them as written.

`style:` picks whose messages her lora was trained on when there's more than one: `{style}` in a path becomes that
name, and her training data, preference pairs and turn gate come from `data/styles/<style>/`. See
[Styles](training.md#styles).
