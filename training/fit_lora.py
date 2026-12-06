import argparse
import gc
import os
import re
import sys

import numpy as np

FUSED = {"attn_qkv_gate": ("attn_qkv", "attn_gate")}
NAME = re.compile(r"^(blk\.\d+)\.([a-z0-9_]+)\.weight\.(lora_[ab])$")


def _gguf():
    try:
        import gguf
    except ImportError:
        sys.exit("needs gguf-py from llama.cpp: pip install --no-deps -e llama.cpp/gguf-py")
    return gguf


def _read(gguf, path):
    reader = gguf.GGUFReader(path)
    arch = bytes(reader.fields[gguf.Keys.General.ARCHITECTURE].parts[-1]).decode()
    fields = []
    for field in reader.fields.values():
        if field.name == gguf.Keys.General.ARCHITECTURE or field.name.startswith("GGUF."):
            continue
        kind = field.types[0]
        sub = field.types[-1] if kind == gguf.GGUFValueType.ARRAY else None
        fields.append((field.name, field.contents(), kind, sub))
    arrays = {t.name: np.array(t.data) for t in reader.tensors}
    del reader
    gc.collect()
    return arch, fields, arrays


def _plan(names, base_names):
    found = {}
    for name in names:
        m = NAME.match(name)
        if m:
            found.setdefault((m.group(1), m.group(2)), set()).add(m.group(3))
    plan = []
    for block in sorted({b for b, _ in found}):
        for fused, parts in FUSED.items():
            if not all(found.get((block, p)) == {"lora_a", "lora_b"} for p in parts):
                continue
            if base_names is not None and (
                f"{block}.{fused}.weight" not in base_names or any(f"{block}.{p}.weight" in base_names for p in parts)
            ):
                continue
            plan.append((block, fused, parts))
    return plan


def fuse_pair(a_parts, b_parts):
    ranks = [a.shape[0] for a in a_parts]
    outs = [b.shape[0] for b in b_parts]
    total = sum(ranks)
    a = np.concatenate(a_parts, axis=0)
    b = np.zeros((sum(outs), total), dtype=b_parts[0].dtype)
    row = col = 0
    for part, rank, out in zip(b_parts, ranks, outs, strict=True):
        b[row : row + out, col : col + rank] = part.astype(np.float32) * (total / rank)
        row, col = row + out, col + rank
    return a, b


def mismatches(lora_arrays, base_reader):
    shapes = {t.name: [int(x) for x in t.shape] for t in base_reader.tensors}
    bad = []
    for name, arr in lora_arrays.items():
        m = NAME.match(name)
        if not m or m.group(3) != "lora_a":
            continue
        target = f"{m.group(1)}.{m.group(2)}.weight"
        b = lora_arrays.get(name[: -len("lora_a")] + "lora_b")
        if target not in shapes:
            bad.append(f"{target} isn't in the base model")
        elif b is None or shapes[target][:2] != [arr.shape[1], b.shape[0]]:
            bad.append(f"{target} is {shapes[target][:2]} in the base model, the lora has {[arr.shape[1], len(b)]}")
    return bad


def fuse(path, base=None, keep=True):
    gguf = _gguf()
    arch, fields, arrays = _read(gguf, path)
    base_reader = gguf.GGUFReader(base) if base else None
    base_names = {t.name for t in base_reader.tensors} if base_reader else None
    plan = _plan(arrays, base_names)
    if plan:
        fused = {}
        for block, name, parts in plan:
            a, b = fuse_pair(
                [arrays.pop(f"{block}.{p}.weight.lora_a") for p in parts],
                [arrays.pop(f"{block}.{p}.weight.lora_b") for p in parts],
            )
            fused[f"{block}.{name}.weight.lora_a"], fused[f"{block}.{name}.weight.lora_b"] = a, b
        arrays.update(fused)
        tmp = path + ".fusing"
        writer = gguf.GGUFWriter(tmp, arch)
        for name, value, kind, sub in fields:
            writer.add_key_value(name, value, kind, sub_type=sub)
        for name, arr in arrays.items():
            writer.add_tensor(name, np.ascontiguousarray(arr))
        writer.write_header_to_file()
        writer.write_kv_data_to_file()
        writer.write_tensors_to_file()
        writer.close()
        if keep:
            os.replace(path, path[: -len(".gguf")] + ".unfused.gguf")
        os.replace(tmp, path)
    bad = mismatches(arrays, base_reader) if base_reader else []
    return len(plan), bad


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="fit a lora gguf to a base gguf that stores some projections fused (qwen4: attn_qkv + attn_gate "
        "-> attn_qkv_gate). exact: the two loras become one of twice the rank"
    )
    parser.add_argument("lora", nargs="+", help="lora .gguf files, changed in place (the old one is kept as .unfused)")
    parser.add_argument("--base", help="the base model .gguf (first shard): only fuse what it fuses, and check names")
    args = parser.parse_args(argv)
    failed = False
    for path in args.lora:
        n, bad = fuse(path, args.base)
        fits = f", {len(bad)} tensors don't fit the base model" if bad else ", every tensor fits the base model"
        print(f"{path}: fused {n} pairs" + (fits if args.base else ""))
        for line in bad[:10]:
            print(f"  !! {line}")
        failed |= bool(bad)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
