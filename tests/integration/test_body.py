import datetime as dt
from types import SimpleNamespace as N

from mitski.core.identity import Identity
from mitski.social.body import Day
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def woman(world, **profile):
    world.app.identity = Identity(N(HER_AGE=20, HER_GENDER="woman", HER_FROM="Portugal", HER_CITY="Lisbon"))
    body = world.app.body
    body.load()
    today = body.today()
    body.data = {
        "length": 28,
        "period": 5,
        "severity": "mild",
        "craving": "sweet",
        "start": today.isoformat(),
        **profile,
    }
    body._days = {}
    return body, today


def feeling_today(body, today, phase, **symptoms):
    body._days[today] = Day(today, 1 if phase == "period" else 20, 28, phase, symptoms)


async def test_her_cycle_goes_round_with_the_right_phases(world):
    body, today = woman(world)
    first = body.day(today)
    assert first.phase == "period" and first.cycle_day == 1 and first.symptoms["period"] == 1
    assert body.day(today + dt.timedelta(days=6)).phase == "after"
    start, length = body._cycle(today)
    assert 26 <= length <= 30
    assert body.day(start + dt.timedelta(days=length - 1)).phase == "before"
    again = body.day(start + dt.timedelta(days=length))
    assert again.cycle_day == 1 and again.on_period
    assert body.day(today) == body.day(today)


async def test_over_a_year_its_mostly_mild_and_cramps_only_come_around_her_period(world):
    body, today = woman(world)
    days = [body.day(today + dt.timedelta(days=i)) for i in range(365)]
    periods = sum(1 for d in days if d.cycle_day == 1)
    assert 11 <= periods <= 15
    cramps = [d for d in days if "cramps" in d.symptoms]
    assert cramps and all(d.cycle_day <= 3 or d.cycle_day == d.cycle_len for d in cramps)
    assert sum(1 for d in days if not d.symptoms or d.symptoms == {"period": 1}) > 365 * 0.5


async def test_no_cycle_for_a_guy_or_with_it_turned_off(world):
    body, today = woman(world)
    world.app.identity = Identity(N(HER_AGE=20, HER_GENDER="guy", HER_FROM="", HER_CITY=""))
    body._days = {}
    assert body.day(today).phase == "" and "period" not in body.day(today).symptoms
    world.app.identity = Identity(N(HER_AGE=20, HER_GENDER="woman", HER_FROM="", HER_CITY=""))
    world.app.cfg.BODY_CYCLE = False
    body._days = {}
    assert body.day(today).phase == ""


async def test_her_period_stays_private(world):
    body, today = woman(world)
    feeling_today(body, today, "period", period=1, cramps=2, tired=1, bloated=1)
    public, private = body.note(private=False), body.note(private=True)
    assert "achy" in public and "tired" in public
    assert not any(w in public for w in ("period", "cramps", "bloated"))
    assert "on your period (day 1)" in private and "cramps" in private and "never in a sexual way" in private


async def test_it_shows_up_in_her_notes_only_privately_where_it_should(world):
    body, today = woman(world)
    feeling_today(body, today, "period", period=1, cramps=2)
    world.replies.append("hey")
    await world.send(world.people["anna"], "mitski hi")
    assert "achy" in world.prompts[-1] and "your period" not in world.prompts[-1]
    situation = world.app.situation
    world.app.feelings.like_of = lambda user: 80
    assert situation._private(world.channel, world.people["anna"], [])
    assert not situation._private(world.channel, world.people["anna"], [world.people["bob"]])
    world.app.ages.any_minor = lambda users: True
    assert not situation._private(world.channel, world.people["anna"], [])


async def test_a_bad_day_pulls_her_mood_and_plans(world):
    body, today = woman(world)
    feelings = world.app.feelings
    now = world.app.clock.now().replace(hour=14).timestamp()
    feeling_today(body, today, "after")
    calm = feelings.mood.level("tired", now)
    feeling_today(body, today, "period", period=1, cramps=3, tired=2)
    assert feelings.mood.level("tired", now) > calm + 0.2
    plan = body.plan_line(today)
    assert "on her period (day 1)" in plan and "keep today easy" in plan
    feeling_today(body, today, "after", energetic=1)
    assert body.plan_line(today) == ""


async def test_she_gets_hungry_hours_after_eating(world):
    body, today = woman(world)
    world.app.cfg.ROUTINE = False
    world.app.routine.on = False
    tz = world.app.clock.now().tzinfo
    at = lambda h, m=0: dt.datetime.combine(today, dt.time(h, m), tz)  # noqa: E731
    assert body.hunger(at(19)) == 1
    assert body.hunger(at(22, 30)) == 0
    assert body.hunger(at(8, 30)) == 2
    assert body.hunger(at(3)) == 0


async def test_a_long_chat_gets_a_reminder_of_who_she_is(world):
    world.app.identity = Identity(N(HER_AGE=20, HER_GENDER="woman", HER_FROM="Portugal", HER_CITY="Lisbon"))
    world.app.cfg.PERSONA_ANCHOR = 2
    for text in ("hey", "lol yeah", "same"):
        world.replies.append(text)
        await world.send(world.people["anna"], f"mitski {text}?")
    assert "remember who you are" not in world.prompts[0]
    assert "remember who you are: mitski, you're 20, a woman" in world.prompts[-1]
    world.app.cfg.PERSONA_ANCHOR = 0
    assert world.app.situation.anchor([N(author=world.her)] * 50) == ""


async def test_the_body_command(world):
    woman(world)
    channel = FakeChannel(world.client, world.guild, "her-log")

    async def run(text):
        await world.app.router.route(FakeMessage(channel, world.owner, text))
        await settle(world.app)
        return channel.messages[-1].content

    assert "day 1 of" in await run("!body")
    assert "day 20 of" in await run("!bo day 20")
    assert "day 1 to" in await run("!body day 99")
    assert "**body** day" in await run("!body reset")
