import asyncio

import pytest

from mitski.llm.prompt_format import Format, Prompt
from mitski.llm.template import Template, TemplateError, learn

TURNS = [["user", "anna: hi"], ["assistant", "heyy"], ["user", "anna: whats up"]]


# stand-ins for real models' jinja templates, the way llama-server's /apply-template renders them
def qwen(msgs, think=False):
    out = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in msgs)
    return out + "<|im_start|>assistant\n" + ("<think>\n" if think else "<think>\n\n</think>\n\n")


def llama3(msgs, think=False):
    out = "<|begin_of_text|>"
    for i, m in enumerate(msgs):
        text = (
            ("Cutting Knowledge Date: December 2023\n\n" + m["content"])
            if i == 0 and m["role"] == "system"
            else m["content"]
        )
        out += f"<|start_header_id|>{m['role']}<|end_header_id|>\n\n{text}<|eot_id|>"
    return out + "<|start_header_id|>assistant<|end_header_id|>\n\n"


def gemma(msgs, think=False):
    msgs = [dict(m) for m in msgs]
    if msgs and msgs[0]["role"] == "system":
        system = msgs.pop(0)["content"]
        msgs[0]["content"] = system + "\n\n" + msgs[0]["content"]
    if any(m["role"] == "system" for m in msgs):
        raise ValueError("System role not supported")
    out = "<bos>"
    for m in msgs:
        role = "model" if m["role"] == "assistant" else "user"
        out += f"<start_of_turn>{role}\n{m['content']}<end_of_turn>\n"
    return out + "<start_of_turn>model\n"


def mistral3(msgs, think=False):
    msgs = [dict(m) for m in msgs]
    system = msgs.pop(0)["content"] if msgs and msgs[0]["role"] == "system" else ""
    if any(m["role"] == "system" for m in msgs):
        raise ValueError("only one system message")
    out, first = "<s>", True
    for m in msgs:
        if m["role"] == "user":
            out += "[INST] " + (system + "\n\n" if first and system else "") + m["content"] + " [/INST]"
            first = False
        else:
            out += m["content"] + "</s>"
    return out


def apply_with(render):
    async def apply(msgs, think=False):
        return render(msgs, think)

    return apply


def learned(render, bos="", placement="end"):
    return Template(asyncio.run(learn(apply_with(render), bos=bos)), placement)


def test_every_prompt_carries_its_chat_messages():
    p = Format("qwen", "end").chat("you are her", TURNS, "notes here")
    assert isinstance(p, Prompt) and "<|im_start|>" in p
    assert [m["role"] for m in p.messages] == ["system", "user", "assistant", "system", "user"]
    assert p.messages[3]["content"] == "notes here" and p.prefill == ""
    inline = Format("qwen", "inline").chat("you are her", TURNS, "notes here")
    assert inline.messages[-1]["content"] == "notes here\n\nanna: whats up"
    reopened = Format("v7", "end").chat("you are her", [*TURNS, ["assistant", "omg"]], None, reopen=True)
    assert reopened.messages[-1]["role"] == "user" and reopened.prefill == "omg\n"
    asked = Format("v3").instruct("system", "question")
    assert asked.messages == [{"role": "system", "content": "system"}, {"role": "user", "content": "question"}]
    carried = asked + "more"
    assert carried.messages == asked.messages and carried.prefill == "more"


@pytest.mark.parametrize(("render", "bos"), [(qwen, ""), (llama3, "<|begin_of_text|>")])
def test_a_learned_template_renders_exactly_like_the_model_would(render, bos):
    fmt = learned(render, bos)
    assert fmt.placement == "end"
    mine = fmt.chat("you are her", TURNS, "notes here")
    theirs = render([*mine.messages])[len(bos) :]
    assert mine == theirs
    assert fmt.chat("you are her", TURNS).startswith(fmt.stable_start("you are her", TURNS, "notes here"))
    assert mine.startswith(fmt.stable_start("you are her", TURNS, "notes here"))
    assert (
        fmt.instruct("sys", "q")
        == render([{"role": "system", "content": "sys"}, {"role": "user", "content": "q"}])[len(bos) :]
    )


def test_qwen_style_templates_can_think_and_others_cant():
    fmt = learned(qwen)
    assert fmt.can_think and fmt.family == "qwen" and fmt.stop == ["<|im_end|>", "<|im_start|>user"]
    assert fmt.instruct("sys", "q", think=True).endswith("<|im_start|>assistant\n<think>\n")
    assert not learned(llama3, "<|begin_of_text|>").can_think


@pytest.mark.parametrize(("render", "bos"), [(gemma, "<bos>"), (mistral3, "<s>")])
def test_templates_without_system_messages_mid_chat_get_the_notes_inline(render, bos):
    fmt = learned(render, bos)
    assert fmt.placement == "inline"
    mine = fmt.chat("you are her", TURNS, "notes here")
    msgs = [
        {"role": "system", "content": "you are her"},
        {"role": "user", "content": "anna: hi"},
        {"role": "assistant", "content": "heyy"},
        {"role": "user", "content": "notes here\n\nanna: whats up"},
    ]
    assert mine == render(msgs)[len(bos) :]


def test_a_template_that_cant_be_learned_says_so():
    def odd(msgs, think=False):
        return "".join(m["content"].upper() for m in msgs)

    with pytest.raises(TemplateError):
        asyncio.run(learn(apply_with(odd)))
