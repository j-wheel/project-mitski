import math

from mitski.core.metrics import Metrics
from mitski.llm.client import LlamaClient, is_turns_lora, speak_share
from mitski.llm.gpu import GpuLock

TOKENS = ((101, "speak"), (202, "quiet"))


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.gpu = GpuLock(quiet=0)
        self.metrics = Metrics()


def scales(payload):
    return {entry["id"]: entry["scale"] for entry in payload["lora"]}


def test_the_turn_lora_is_told_apart_by_its_file_name():
    assert is_turns_lora("C:/x/out_mitski2/mitski-turns-lora-f16.gguf")
    assert not is_turns_lora("C:/x/out_mitski2/mitski-lora-bf16.gguf")
    assert not is_turns_lora(None)


def test_each_lora_is_only_on_for_its_own_job(make_cfg):
    client = LlamaClient(App(make_cfg(LORA_SCALE=0.9)))
    client.info.lora, client.info.turns = [0], [1]
    reply = client._payload("p", None, None, None, False, None, False, None)
    helper = client._payload("p", None, None, None, True, None, False, None)
    turn = client._payload("p", None, None, None, True, None, False, None, turns=True)
    assert scales(reply) == {0: 0.9, 1: 0.0}
    assert scales(helper) == {0: 0.0, 1: 0.0}
    assert scales(turn) == {0: 0.0, 1: 1.0}
    client.info.turns = []
    assert scales(client._payload("p", None, None, None, False, None, False, None)) == {0: 0.9}


def test_the_speak_chance_comes_from_the_tokens_probabilities():
    new = {
        "completion_probabilities": [
            {
                "id": 101,
                "logprob": math.log(0.6),
                "top_logprobs": [{"id": 101, "logprob": math.log(0.6)}, {"id": 202, "logprob": math.log(0.2)}],
            }
        ]
    }
    assert abs(speak_share(new, TOKENS) - 0.75) < 1e-9
    old = {
        "completion_probabilities": [
            {"content": "quiet", "probs": [{"tok_str": "qu", "prob": 0.9}, {"tok_str": "spe", "prob": 0.1}]}
        ]
    }
    assert abs(speak_share(old, TOKENS) - 0.1) < 1e-9
    assert speak_share({"completion_probabilities": [{"id": 5, "logprob": 0.0}]}, TOKENS) is None
    assert speak_share({}, TOKENS) is None
