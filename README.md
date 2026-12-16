[![Python](https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square)](https://www.python.org/downloads/)
[![discord.py-self](https://img.shields.io/badge/discord.py--self-2.1-5865F2?style=flat-square)](https://github.com/dolfies/discord.py-self)
[![llama.cpp](https://img.shields.io/badge/runs%20on-llama.cpp-orange?style=flat-square)](https://github.com/ggml-org/llama.cpp)

[![Model](https://img.shields.io/badge/model-Qwen3.8%2027B-purple?style=flat-square)](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored)

# mitski

## Table of Contents

- [About](#about)
- [Features](#features)
- [Docs](#docs)
- [Requirements](#requirements)
- [Installation](#installation)
- [Development](#development)
- [Credits](#credits)

## About

Just a clanker egirl living her best life 💅💅💅

She lives on a user account, talks when she's talked to, joins in when she has something to say, remembers people
and keeps a daily routine. She runs on any model you like, locally through llama-server or Ollama or through a hosted
API, optionally with a LoRA trained on your own chat logs. Out of the box she has a plain, friendly personality, and who she becomes from there is up to you.

This uses discord.py-self, which runs on a user account. That's against Discord's terms of service, so use a
throwaway account and don't be surprised if it gets banned.

## Features

- Chats like a person: short lowercase messages, typing delays, the odd typo, and replies aimed at whoever she's
  answering
- Joins in by herself when she has something to say, decided by her own inner thoughts and an optional trained turn
  gate
- Remembers people, servers and past chats, and finds them again by words, by meaning or by when they happened
- Has a life: a life story she sticks to, a routine planned a day ahead, feelings about people, moods, and a body that
  has good and bad days
- Stays herself: a fixed age, gender and home, a check that keeps her consistent within a chat, and a regular drift
  check
- Looks things up: web searches that read the pages, links people send her (opened safely, never downloaded) and
  songs, optionally all through a proxy or VPN so no site ever sees your IP
- Sees images, gifs and videos, and can talk in voice chat in her own RVC voice
- Changes her own avatar and custom status, saves favourite gifs and can post on her own X account
- Shrugs off prompt injection, bait and "do my homework" asks, never says blacklisted words, and never remembers
  anything about being an AI
- Starts every server in safe mode, takes extra care around minors, and lets anyone opt out of her memory
- Has an optional web dashboard on your PC: live activity, stats, her settings, a console for her commands, her
  memory and relationships, and her Discord account: joining servers and getting past their verify bots, her DMs,
  friends and blocking, health and backups
- Is safe to close at any time, reloads without restarting llama-server, and shows latency and GPU use in `!stats`

## Docs

- [Everything she does](docs/features.md)
- [Setup](docs/setup.md)
- [Make her your own](docs/personality.md)
- [Her routine](docs/routine.md)
- [Her feelings](docs/feelings.md)
- [Her mind](docs/mind.md)
- [Talking in vc](docs/voice.md)
- [Commands](docs/commands.md)
- [Dashboard](docs/dashboard.md)
- [Safety and privacy](docs/safety.md)
- [Her memory](docs/memory.md)
- [How a reply happens](docs/how-a-reply-happens.md)
- [Development](docs/development.md)
- [Training her lora](docs/training.md)
- [Research](docs/research.md)

## Requirements

- Python 3.11 or newer
- A model server. [llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server` with any GGUF model gets every
  feature, and Ollama, LM Studio, vLLM or a hosted API work too
- A GPU that fits a model: 8 to 12 GB runs Qwen3.5 9B, 16 GB with 64 GB of RAM runs Qwen4 35B-A3B, and 24 GB runs the
  default Qwen3.8 27B (see [Which model for your GPU](docs/setup.md#which-model-for-your-gpu))
- A throwaway Discord account for her
- ffmpeg on PATH, for voice and videos (optional)

## Installation

The full walkthrough, with every model and option, is in [Setup](docs/setup.md). The short version:

1. Get the code and its requirements:

```
git clone https://github.com/j-wheel/project-mitski.git
cd project-mitski
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

   (`source venv/bin/activate` instead of the third line outside Windows.)

2. Run `python -m mitski` once. It creates `config/mitski.yaml`, `config/keys.yaml` and `config/paths.yaml`, then
   exits.
3. Put her Discord token in `config/keys.yaml`, and set `CHANNELS`, `LOG_CHANNEL`, `COMMAND_CHANNEL` and `OWNER_ID` in
   `config/mitski.yaml`. Every option there has a comment explaining what it does.
4. Start her model. These commands get the default one (`pip install -U huggingface_hub` for `hf`):

```
hf download 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF RVN-Q4_K_M-multilingual.gguf --local-dir models
hf download unsloth/Qwen3.8-27B-GGUF mmproj-F16.gguf --local-dir models
llama-server -m models/RVN-Q4_K_M-multilingual.gguf --mmproj models/mmproj-F16.gguf -ngl 99 -np 3 -c 36864 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

5. Run `python -m mitski` and type `!help` in your command channel.

### Other models and loras

- **Any GGUF model** works with `PROMPT_FORMAT: auto`, which reads the model's own chat template. Qwen4 35B-A3B (and
  its Heretic version) and Qwen3.5 9B have their own sections in [Choosing her model](docs/setup.md#choosing-her-model)
- **Ollama, LM Studio, vLLM or a hosted API**: `LLM_API: openai` and point `LLM_URL` at it
- **A lora** makes her write like a real person whose messages it was trained on, and a turn lora teaches her when to
  join in. Load them into llama-server with `--lora style.gguf,turns.gguf --lora-init-without-apply`, set
  `PROMPT_FORMAT` to the format they were trained with, and use the persona they came with (see
  [Loras](docs/setup.md#loras)). To make your own from your chat logs, see [Training her lora](docs/training.md)
- **Several models side by side**: named setups in `config/paths.yaml` (see
  [paths.yaml and switching models](docs/setup.md#pathsyaml-and-switching-models))

From there you can [give her a personality](docs/personality.md), add an [embedding model and
reranker](docs/setup.md#better-memory) for better memory or [let her talk in vc](docs/voice.md).

## Development

1. Clone this repository via
   - HTTPS `git clone https://github.com/j-wheel/project-mitski.git`
2. Install the dev requirements with `pip install -r requirements-dev.txt`.
3. Run the tests with `python -m pytest`, and check the style with `ruff check . && ruff format --check .`.

More on tests, evals, the Turing test and the repo layout is in [Development](docs/development.md).

## Credits

Thanks to the projects she's built on: [llama.cpp](https://github.com/ggml-org/llama.cpp),
[discord.py-self](https://github.com/dolfies/discord.py-self), 0bserverx's
[Qwen3.8 27B](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored),
[Applio](https://github.com/IAHispano/Applio), kokoro and whisper, and to the researchers whose papers she's built
on, listed in [Research](docs/research.md)!
