import numpy as np

from training.fit_lora import _plan, fuse_pair


def test_two_loras_fuse_into_one_that_changes_the_model_exactly_the_same():
    rng = np.random.default_rng(0)
    a1, a2 = rng.standard_normal((4, 16)), rng.standard_normal((4, 16))
    b1, b2 = rng.standard_normal((12, 4)), rng.standard_normal((6, 4))
    a, b = fuse_pair([a1, a2], [b1, b2])
    x = rng.standard_normal(16)
    alpha = 8.0
    before = np.concatenate([b1 @ (a1 @ x) * alpha / 4, b2 @ (a2 @ x) * alpha / 4])
    after = b @ (a @ x) * alpha / a.shape[0]
    assert a.shape == (8, 16) and b.shape == (18, 8)
    assert np.allclose(before, after)


def test_only_pairs_the_base_model_fuses_are_fused():
    names = [
        f"blk.{i}.{p}.weight.{ab}" for i in (0, 3) for p in ("attn_qkv", "attn_gate") for ab in ("lora_a", "lora_b")
    ]
    names += ["blk.3.attn_q.weight.lora_a", "blk.3.attn_q.weight.lora_b"]
    assert _plan(names, None) == [
        ("blk.0", "attn_qkv_gate", ("attn_qkv", "attn_gate")),
        ("blk.3", "attn_qkv_gate", ("attn_qkv", "attn_gate")),
    ]
    assert _plan(names, {"blk.0.attn_qkv_gate.weight", "blk.3.attn_qkv.weight", "blk.3.attn_gate.weight"}) == [
        ("blk.0", "attn_qkv_gate", ("attn_qkv", "attn_gate"))
    ]
