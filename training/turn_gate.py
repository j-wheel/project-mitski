import argparse
import asyncio
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp
import numpy as np
import yaml

from mitski.chat.gate import FEATURES, render, structure
from mitski.config import Settings
from mitski.memory.embeddings import Embedder
from mitski.paths import Paths
from training.turn_data import OUT_FILE as POINTS_FILE
from training.turn_metrics import best_threshold, scores

PATHS = Paths.discover()
OUT = PATHS.data_file("turn_gate.json")
CACHE = PATHS.data_file("turn_gate_vectors.npz")
VAL_SHARE = 0.15
EPOCHS = 400
LR = 0.05
L2S = (1e-4, 1e-3, 1e-2, 3e-2)


def key(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def settings():
    values = yaml.safe_load(PATHS.config.read_text(encoding="utf-8")) if PATHS.config.exists() else {}
    return Settings.from_dict(values or {}, PATHS)


def load_cache():
    if not CACHE.exists():
        return {}
    data = np.load(CACHE, allow_pickle=False)
    return dict(zip(data["keys"].tolist(), data["vectors"], strict=True))


def save_cache(cache):
    keys = list(cache)
    np.savez_compressed(CACHE, keys=np.array(keys), vectors=np.stack([cache[k] for k in keys]).astype(np.float16))


async def embed_all(texts, cfg):
    cache = load_cache()
    todo = [t for t in dict.fromkeys(texts) if key(t) not in cache]
    if todo:
        print(f"embedding {len(todo)} chats with {cfg.MEMORY_EMBED_URL} ({len(cache)} cached)")
        async with aiohttp.ClientSession() as http:
            embedder = Embedder(cfg, lambda: http)
            start = time.monotonic()
            for i in range(0, len(todo), 64):
                batch = todo[i : i + 64]
                got = await embedder.vectors(batch)
                if got is None:
                    save_cache(cache) if cache else None
                    sys.exit(f"the embedding server at {cfg.MEMORY_EMBED_URL} isn't answering (mitski-embed)")
                for t, v in zip(batch, got, strict=True):
                    cache[key(t)] = np.asarray(v, dtype=np.float16)
                done = i + len(batch)
                if done % 1024 < 64 or done == len(todo):
                    rate = done / max(1e-6, time.monotonic() - start)
                    print(f"  {done}/{len(todo)} ({rate:.0f}/s)")
                    save_cache(cache)
    return np.stack([cache[key(t)].astype(np.float32) for t in texts])


def train(x, y, weights, l2):
    w, b = np.zeros(x.shape[1]), 0.0
    m_w, v_w, m_b, v_b = np.zeros_like(w), np.zeros_like(w), 0.0, 0.0
    total = weights.sum()
    for step in range(1, EPOCHS + 1):
        p = 1 / (1 + np.exp(-np.clip(x @ w + b, -30, 30)))
        g = (p - y) * weights
        gw = x.T @ g / total + l2 * w
        gb = g.sum() / total
        m_w, v_w = 0.9 * m_w + 0.1 * gw, 0.999 * v_w + 0.001 * gw**2
        m_b, v_b = 0.9 * m_b + 0.1 * gb, 0.999 * v_b + 0.001 * gb**2
        w -= LR * (m_w / (1 - 0.9**step)) / (np.sqrt(v_w / (1 - 0.999**step)) + 1e-8)
        b -= LR * (m_b / (1 - 0.9**step)) / (np.sqrt(v_b / (1 - 0.999**step)) + 1e-8)
    return w, b


def predict(x, w, b):
    return 1 / (1 + np.exp(-np.clip(x @ w + b, -30, 30)))


def balanced_weights(y):
    n = len(y)
    pos = max(1, int(y.sum()))
    return np.where(y == 1, n / (2 * pos), n / (2 * max(1, n - pos)))


def fit(x, y, val_x, val_y):
    mean, std = x.mean(0), x.std(0) + 1e-6
    xs, vs = (x - mean) / std, (val_x - mean) / std
    best = None
    for l2 in L2S:
        w, b = train(xs, y, balanced_weights(y), l2)
        p = predict(vs, w, b)
        t = best_threshold(p, val_y)
        s = scores(p, val_y, t)["balanced"]
        print(f"  l2 {l2:g}: validation balanced accuracy {s:.1%} at threshold {t:.2f}")
        if best is None or s > best[0]:
            best = (s, l2, w, b, t)
    return mean, std, best


def report(name, p, y, threshold, roles):
    s = scores(p, y, threshold)
    print(
        f"{name:22} balanced {s['balanced']:.1%} · speaks right {s['speak_precision']:.0%} of the time · "
        f"catches {s['speak_recall']:.0%} of her turns · quiet when she was {s['stays_quiet']:.0%} · "
        f"{s['false_per_100']:.1f} false interruptions per 100"
    )
    if roles is not None:
        for role in ("involved", "bystander", "named", "mentioned"):
            mask = roles == role
            if mask.sum() >= 20:
                hit = ((p[mask] >= threshold) == (y[mask] == 1)).mean()
                print(f"{'':24}{role}: {hit:.0%} right over {mask.sum()}")
    return s


def main(argv=None):
    parser = argparse.ArgumentParser(description="train the cheap gate that decides when her inner thoughts run")
    parser.add_argument("--points", default=POINTS_FILE)
    parser.add_argument("--limit", type=int, default=0, help="only use this many decisions (a quick try)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if not os.path.exists(args.points):
        sys.exit(f"no {args.points}, run python -m training.turn_data first")
    with open(args.points, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    if args.limit:
        rows = (
            rows[: int(args.limit * (1 - 0.15))] + [r for r in rows if r["split"] == "test"][: int(args.limit * 0.15)]
        )
    cfg = settings()
    if not cfg.MEMORY_EMBED_URL:
        sys.exit("needs MEMORY_EMBED_URL in mitski.yaml: the gate reads chats with her embedding model")
    names = [str(n).lower() for n in cfg.NAME_TRIGGERS]
    texts = [render([tuple(c) for c in r["chat"]]) for r in rows]
    vectors = asyncio.run(embed_all(texts, cfg))
    struct = np.array([structure([tuple(c) for c in r["chat"]], names) for r in rows], dtype=np.float32)
    x = np.hstack([vectors, struct])
    y = np.array([1.0 if r["speak"] else 0.0 for r in rows])
    roles = np.array([r["role"] for r in rows])
    train_idx = np.array([i for i, r in enumerate(rows) if r["split"] == "train"])
    test_idx = np.array([i for i, r in enumerate(rows) if r["split"] == "test"])
    cut = int(len(train_idx) * (1 - VAL_SHARE))
    fit_idx, val_idx = train_idx[:cut], train_idx[cut:]
    print(
        f"{len(fit_idx)} to learn from, {len(val_idx)} to pick settings, {len(test_idx)} held back to test (later in time)"
    )

    print("chats + structure:")
    mean, std, (val_score, l2, w, b, threshold) = fit(x[fit_idx], y[fit_idx], x[val_idx], y[val_idx])
    print("structure only (no embedding), for comparison:")
    k = len(FEATURES)
    s_mean, s_std, (_, _, s_w, s_b, s_t) = fit(x[fit_idx][:, -k:], y[fit_idx], x[val_idx][:, -k:], y[val_idx])

    s_val = scores(predict((x[val_idx][:, -k:] - s_mean) / s_std, s_w, s_b), y[val_idx], s_t)["balanced"]

    print("\non the held-back chats:")
    test_x, test_y = x[test_idx], y[test_idx]
    with_chat = report("chats + structure", predict((test_x - mean) / std, w, b), test_y, threshold, roles[test_idx])
    alone = report("structure only", predict((test_x[:, -k:] - s_mean) / s_std, s_w, s_b), test_y, s_t, roles[test_idx])
    report("always quiet", np.zeros(len(test_y)), test_y, 0.5, None)
    report("always speak", np.ones(len(test_y)), test_y, 0.5, None)

    # whichever did better on the validation chats is kept: without the embedding it needs no embedding server
    use_chat = val_score > s_val
    if not use_chat:
        mean, std, w, b, threshold, final, dims = s_mean, s_std, s_w, s_b, s_t, alone, 0
    else:
        final, dims = with_chat, int(vectors.shape[1])
    print(f"\nkeeping {'chats + structure' if use_chat else 'structure only'} (better on the validation chats)")
    data = {
        "trained": time.strftime("%Y-%m-%d %H:%M"),
        "dims": dims,
        "features": list(FEATURES),
        "w": [round(float(v), 6) for v in w],
        "b": round(float(b), 6),
        "mean": [round(float(v), 6) for v in mean],
        "std": [round(float(v), 6) for v in std],
        "threshold": round(float(threshold), 3),
        "l2": l2,
        "stats": {k: round(float(v), 4) for k, v in final.items()} | {"decisions": len(rows)},
    }
    OUT.write_text(json.dumps(data), encoding="utf-8")
    print(
        f"\nsaved -> {OUT} (threshold {threshold:.2f}). .reload her and !stats shows how often it lets her thoughts run"
    )


if __name__ == "__main__":
    main()
