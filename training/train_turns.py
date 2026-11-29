import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from training import train_qwen as base  # noqa: I001 (this one loads unsloth before transformers, and checks the gpu)

import numpy as np
import torch
from transformers import Trainer, TrainingArguments
from unsloth import FastLanguageModel

from mitski.chat.gate import turn_answers, turn_prompt
from training.turn_data import OUT_FILE as POINTS_FILE
from training.turn_metrics import best_threshold, scores

# "Speak or Stay Silent" (arxiv.org/abs/2603.11409): lora r32 / alpha 64 / dropout 0.05, lr 1e-4, 3 epochs, batch 32
OUT_DIR = os.path.join(base.OUT_DIR, "turns")
GGUF_NAME = "mitski-turns-lora-f16.gguf"
EPOCHS = 3
LR = 1e-4
RANK = 32
ALPHA = 64
DROPOUT = 0.05
BATCH = 8
GRAD_ACCUM = 4
MAX_LEN = 1024
VAL_SHARE = 0.1
EVAL_BATCH = 16
SEED = 3407


def load_points():
    with open(POINTS_FILE, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    train = [r for r in rows if r["split"] == "train"]
    cut = int(len(train) * (1 - VAL_SHARE))
    return train[:cut], train[cut:], [r for r in rows if r["split"] == "test"]


def balanced(rows, rng):
    speak = [r for r in rows if r["speak"]]
    quiet = [r for r in rows if not r["speak"]]
    small, big = sorted((speak, quiet), key=len)
    out = big + small + rng.choices(small, k=len(big) - len(small))
    rng.shuffle(out)
    return out


def first_tokens(tok):
    speak, quiet = turn_answers()
    ids = [tok(word, add_special_tokens=False)["input_ids"][0] for word in (speak, quiet)]
    if ids[0] == ids[1]:
        sys.exit(f"'{speak}' and '{quiet}' start with the same token, pick other words in prompts/thoughts.yaml")
    return ids


def encode(tok, row):
    lines = [tuple(c) for c in row["chat"]]
    prompt = tok(turn_prompt(base.FMT, lines), add_special_tokens=False)["input_ids"]
    speak, quiet = turn_answers()
    answer = tok((speak if row["speak"] else quiet) + "<|im_end|>", add_special_tokens=False)["input_ids"]
    prompt = prompt[-(MAX_LEN - len(answer)) :]
    return {"input_ids": prompt + answer, "labels": [-100] * len(prompt) + answer}


@torch.no_grad()
def chances(model, tok, rows, ids):
    FastLanguageModel.for_inference(model)
    out = []
    for i in range(0, len(rows), EVAL_BATCH):
        batch = [
            tok(turn_prompt(base.FMT, [tuple(c) for c in r["chat"]]), add_special_tokens=False)["input_ids"]
            for r in rows[i : i + EVAL_BATCH]
        ]
        n = max(len(b) for b in batch)
        x = torch.tensor([b + [tok.pad_token_id] * (n - len(b)) for b in batch], device="cuda")
        mask = torch.tensor([[1] * len(b) + [0] * (n - len(b)) for b in batch], device="cuda")
        logits = model(input_ids=x, attention_mask=mask).logits
        last = torch.tensor([len(b) - 1 for b in batch], device="cuda")
        pick = logits[torch.arange(len(batch), device="cuda"), last][:, ids].float()
        out += torch.softmax(pick, -1)[:, 0].tolist()
    FastLanguageModel.for_training(model)
    return np.array(out)


def evaluate(name, p, rows, threshold):
    y = np.array([1.0 if r["speak"] else 0.0 for r in rows])
    s = scores(p, y, threshold)
    print(
        f"{name:14} balanced {s['balanced']:.1%} · speaks right {s['speak_precision']:.0%} of the time · catches "
        f"{s['speak_recall']:.0%} of her turns · quiet when she was {s['stays_quiet']:.0%} · "
        f"{s['false_per_100']:.1f} false interruptions per 100"
    )
    return s


def main():
    rng = random.Random(SEED)
    if not os.path.exists(POINTS_FILE):
        sys.exit(f"no {POINTS_FILE}, run python -m training.turn_data at home and copy it over")
    train, val, test = load_points()
    print(f"{len(train)} decisions to learn from, {len(val)} to pick the threshold, {len(test)} held back to test")

    precision = base.pick_precision()
    model, tokenizer = base.load_model(precision)
    tok = getattr(tokenizer, "tokenizer", tokenizer)
    if tok.pad_token is None:
        tok.pad_token = "<|endoftext|>"
    base.check_tokens(tok)
    ids = first_tokens(tok)

    model = FastLanguageModel.get_peft_model(
        model,
        r=RANK,
        lora_alpha=ALPHA,
        lora_dropout=DROPOUT,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",
        random_state=SEED,
    )
    print("before training, on the test chats:")
    evaluate("untrained", chances(model, tok, test, ids), test, 0.5)

    rows = [encode(tok, r) for r in balanced(train, rng)]
    args = TrainingArguments(
        output_dir=os.path.join(OUT_DIR, "checkpoints"),
        per_device_train_batch_size=BATCH,
        gradient_accumulation_steps=GRAD_ACCUM,
        num_train_epochs=EPOCHS,
        learning_rate=LR,
        lr_scheduler_type="cosine",
        warmup_steps=10,
        weight_decay=0.0,
        max_grad_norm=1.0,
        optim="adamw_8bit",
        logging_steps=10,
        save_strategy="epoch",
        save_total_limit=1,
        remove_unused_columns=False,
        dataloader_num_workers=0,
        seed=SEED,
        report_to="none",
        bf16=torch.cuda.is_bf16_supported(),
        fp16=not torch.cuda.is_bf16_supported(),
    )
    print(f"training on {len(rows)} decisions (speak and quiet evened out), {EPOCHS} epochs")
    Trainer(model=model, args=args, train_dataset=rows, data_collator=base.Collate(tok.pad_token_id)).train()

    y_val = np.array([1.0 if r["speak"] else 0.0 for r in val])
    threshold = best_threshold(chances(model, tok, val, ids), y_val)
    print(f"\nthreshold {threshold:.2f} (best balanced accuracy on the validation chats). on the test chats:")
    final = evaluate("turn lora", chances(model, tok, test, ids), test, threshold)
    evaluate("always quiet", np.zeros(len(test)), test, 0.5)

    os.makedirs(OUT_DIR, exist_ok=True)
    model.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    info = {"threshold": round(threshold, 3), "stats": {k: round(float(v), 4) for k, v in final.items()}}
    gguf = base.export_lora_gguf(OUT_DIR, GGUF_NAME)
    if gguf:
        with open(gguf + ".json", "w", encoding="utf-8") as f:
            json.dump(info, f, indent=2)
        print(f"saved {gguf} and {GGUF_NAME}.json (its threshold). copy both home, next to her other lora")
    else:
        print(f"saved the lora in {OUT_DIR}, convert it with llama.cpp's convert_lora_to_gguf.py")


if __name__ == "__main__":
    main()
