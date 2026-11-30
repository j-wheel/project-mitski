# Research

[Back to the README](../README.md)

The papers mitski is built on, and what each one changed in her. The links go to arXiv unless noted.

## Table of Contents

- [Joining in](#joining-in)
- [Staying herself](#staying-herself)
- [Her life](#her-life)
- [Memory](#memory)
- [Training and evals](#training-and-evals)

## Joining in

- [Proactive Conversational Agents with Inner Thoughts](https://arxiv.org/abs/2501.00383) (2025). Her inner thoughts:
  she joins in when she has a thought she wants to share, rated 1 to 5, instead of on a timer (`INNER_THOUGHTS`)
- [Speak or Stay Silent: Context-Aware Turn-Taking in Multi-Party Dialogue](https://arxiv.org/abs/2603.11409) (2026).
  Working out where she stands before she decides (named, part of the conversation, a bystander or only talked
  about), the turn log, and the settings her [turn lora](training.md#teaching-her-when-to-join-in) is trained with
- [DiscussLLM: Teaching Large Language Models When to Speak](https://arxiv.org/abs/2508.18167) (2025). The small,
  fast turn gate in front of her inner thoughts (`TURN_GATE`)
- [Revisiting Thread Disentanglement in Technical Chat with Fine-Tuned LLMs and Graph-Based
  Methods](https://conf.researchr.org/details/cascon-2025/technical-papers-track/38/Revisiting-Thread-Disentanglement-in-Technical-Chat-with-Fine-Tuned-LLMs-and-Graph-Ba)
  (CASCON 2025). Working out who's answering whom in a busy chat (`THREAD_LINKS`)

## Staying herself

- [Measuring and Controlling Instruction (In)Stability in Language Model Dialogs](https://arxiv.org/abs/2402.10962)
  (2024). Models drift from their system prompt within a few rounds, so a reminder of who she is goes near the end of
  her notes in long chats (`PERSONA_ANCHOR`)
- [Persistent Personas? Role-Playing, Instruction Following, and Safety in Extended
  Interactions](https://arxiv.org/abs/2512.12775) (2025). Persona fidelity fading over long chats, behind the anchor
  and the regular drift check (`DRIFT_CHECK`)
- [PICon: A Multi-Turn Interrogation Framework for Evaluating Persona Agent Consistency](https://arxiv.org/abs/2603.25620)
  (2026). Checking whether she contradicts herself, about her life (`LIFE_CHECK`) and within a chat
  (`COHERENCE_CHECK`)
- [Consistently Simulating Human Personas with Multi-Turn Reinforcement Learning](https://arxiv.org/abs/2511.00222)
  (2025). A model as judge to catch contradictions, which both checks use

## Her life

- [Crafting Customisable Characters with LLMs: Introducing SimsChat, a Persona-Driven Role-Playing Agent
  Framework](https://arxiv.org/abs/2406.17962) (2024) and [OpenCharacter: Training Customizable Role-Playing LLMs with
  Large-Scale Synthetic Personas](https://arxiv.org/abs/2501.15427) (2025). Her life story: a detailed past with
  events tied to her age, so she tells it the same way every time (`LIFE`)
- [Humanoid Agents: Platform for Simulating Human-like Generative Agents](https://arxiv.org/abs/2310.05418) (2023).
  Basic needs like energy, hunger and health that shape what she does and how she feels (`BODY`)
- [Every 28 Days the AI Dreams of Soft Skin and Burning Stars: Scaffolding AI Agents with Hormones and
  Emotions](https://arxiv.org/abs/2508.11829) (2025). A simulated cycle that shifts her mood and energy by phase
  (`BODY_CYCLE`)

## Memory

- [LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory](https://arxiv.org/abs/2410.10813) (2024).
  Time-aware recall: "last week" or "yesterday" makes her look at what's from then first
- [Zep: A Temporal Knowledge Graph Architecture for Agent Memory](https://arxiv.org/abs/2501.13956) (2025). Keeping old
  versions of facts, so "plays deadlock now, used to play valorant" instead of overwriting
- [SelRoute: Query-Type-Aware Routing for Long-Term Conversational Memory Retrieval](https://arxiv.org/abs/2604.02431)
  (2026) and [SmartSearch: How Ranking Beats Structure for Conversational Memory
  Retrieval](https://arxiv.org/abs/2603.15599) (2026). Searching by words, meaning or time depending on the question,
  merged into one ranking
- [Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning
  Methods](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf) (SIGIR 2009). How those rankings are merged

## Training and evals

- [HAL: Inducing Human-likeness in LLMs with Alignment](https://arxiv.org/abs/2601.02813) (2026). The yes/no checklist
  that scores how human her practice replies read (`PRACTICE`)
- [Self-Play Fine-Tuning Converts Weak Language Models to Strong Language Models](https://arxiv.org/abs/2401.01335)
  (2024). Her real replies against her own practice ones, as pairs for the
  [preference pass](training.md#the-preference-pass)
- [X-TURING: Towards an Enhanced and Efficient Turing Test for Long-Term Dialogue Agents](https://arxiv.org/abs/2408.09853)
  (2024). Taking her timing from real chat logs, which `tools/measure_her.py` measures
- [Computational Turing Test Reveals Systematic Differences Between Human and AI
  Language](https://arxiv.org/abs/2511.04195) (2025). The classifier eval that tries to tell her replies from her real
  messages
- [PersonaGym: Evaluating Persona Agents and LLMs](https://arxiv.org/abs/2407.18416) (2024). The rubric her Turing test
  judge grades with
- [PersonaEval: Are LLM Evaluators Human Enough to Judge Role-Play?](https://arxiv.org/abs/2508.10014) (2025). Why the
  judge's scores are only used to compare runs
- [Interaction Context Often Increases Sycophancy in LLMs](https://arxiv.org/abs/2509.12517) (2025). The pushback
  eval cases, since memory profiles like hers make chatbots more agreeable with people they know
