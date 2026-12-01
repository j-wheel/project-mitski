import numpy as np


def scores(p, y, threshold):
    said = p >= threshold
    speak, quiet = y == 1, y == 0
    recall = (said & speak).sum() / max(1, speak.sum())
    silent = (~said & quiet).sum() / max(1, quiet.sum())
    return {
        "balanced": (recall + silent) / 2,
        "speak_recall": recall,
        "speak_precision": (said & speak).sum() / max(1, said.sum()),
        "stays_quiet": silent,
        "false_per_100": 100 * (said & quiet).sum() / len(y),
    }


def best_threshold(p, y):
    return float(max(np.linspace(0.05, 0.95, 91), key=lambda t: scores(p, y, t)["balanced"]))
