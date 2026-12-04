import re
from datetime import timedelta

from mitski.chat import convo
from mitski.chat.addressing import asks
from mitski.testing.fakes import FakeMessage, settle

HER, ANNA, BOB = 1, 2, 3


def replied_to(message):
    return message.reference.message_id if message.reference else None


def answers_message(world, text):
    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "mixed_up" not in (schema or {}).get("properties", {}):
            return None
        meant = int(user.split("is replying to [")[1].split("]")[0])
        found = re.search(rf"\[(\d+)\][^\n]*{re.escape(text)}", user)
        to = int(found.group(1)) if found else meant
        return {"fits": to == meant, "to": to, "mixed_up": False}

    world.app.cfg.ADDRESSEE_CHECK = True
    world.app.helper.ask_json = ask_json


def chatter(world, n, start):
    people = [world.person(f"friend{i}") for i in range(3)]
    for i in range(n):
        m = world.say(people[i % 3], f"random chatter number {i}", to_her=False)
        m.created_at = start + timedelta(seconds=5 * i)


def test_stretched_questions_still_count():
    assert asks("whyy the gay esex one")
    assert asks("whaaat do u mean")
    assert asks("can u get pregnant?")
    assert not asks("omggg stop")
    assert not asks("lmaooo")


def test_a_message_far_back_or_a_question_gets_a_real_reply_not_a_ping():
    def kind(after, content="hey", asked=False, roll=0.0):
        class Low:
            def random(self):
                return roll

        addr = type("M", (), {"author": type("U", (), {"id": ANNA})(), "content": content})()
        return convo.decide(addr, after, HER, asked=asked, rng=Low()).kind

    assert kind([BOB]) == "ping"
    assert kind([BOB, BOB, BOB, BOB]) == "reply"
    assert kind([BOB], asked=True) == "reply"
    assert kind([ANNA, BOB]) == "reply"
    assert kind([ANNA, ANNA, ANNA]) == "reply"


async def test_she_answers_the_newest_message_not_the_one_she_already_answered(world):
    anna = world.people["anna"]
    world.replies += ["AOUHAHAHA", "because its a vc name"]
    pregnant = await world.send(anna, "mitski can u get pregnant?")
    [first] = world.client.sent
    assert replied_to(first) == pregnant.id
    stop = world.say(anna, "omggg mitski stop")
    await world.app.router.route(stop)
    why = await world.send(anna, "whyy the gay esex one", to_her=False)
    await settle(world.app)
    second = world.client.sent[-1]
    assert second.content == "because its a vc name"
    assert replied_to(second) in (why.id, None)
    assert replied_to(second) != pregnant.id


async def test_a_draft_that_answers_their_other_message_goes_to_that_one(world):
    anna = world.people["anna"]
    answers_message(world, "whyy the gay esex one")
    world.replies.append("because its a vc name")
    old = world.say(anna, "mitski can u get pregnant?")
    old.created_at -= timedelta(seconds=40)
    why = world.say(anna, "whyy the gay esex one", to_her=False)
    await world.app.router.route(old)
    await world.app.router.route(why)
    await settle(world.app)
    [sent] = world.client.sent
    assert replied_to(sent) == why.id
    assert world.app.state.answered.get(why.id) == sent.id


async def test_old_small_talk_across_a_busy_chat_isnt_lumped_in(world):
    anna = world.people["anna"]
    old = world.say(anna, "lol thats so true", to_her=False)
    chatter(world, 6, old.created_at)
    new = world.say(anna, "mitski whats up")
    burst = world.app.addressing.burst_of(new, world.channel.messages)
    assert burst == [new]
    world.app.state.answered[new.id] = 1
    still = world.say(anna, "mitski are u there?")
    chatter(world, 6, still.created_at)
    latest = world.say(anna, "mitski hello??")
    assert world.app.addressing.burst_of(latest, world.channel.messages) == [still, latest]


async def test_a_message_she_already_replied_to_stays_out(world):
    anna = world.people["anna"]
    asked = world.say(anna, "mitski can u get pregnant?")
    world.app.state.answered[asked.id] = 123
    later = world.say(anna, "mitski why that vc")
    assert world.app.addressing.burst_of(later, world.channel.messages) == [later]
    world.app.state.answered.clear()
    mine = FakeMessage(world.channel, world.her, "AOUHAHA", reference=asked)
    world.app.state.last_history[world.channel.id] = [asked, mine]
    assert world.app.addressing.answered(asked)
