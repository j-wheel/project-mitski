from dataclasses import dataclass, replace

from mitski.core.text import snowflakes


@dataclass(frozen=True)
class Command:
    name: str
    aliases: tuple
    args: str
    about: str


GROUPS = (
    (
        "channels",
        (
            Command("addchannel", ("ac", "addchannels"), "<id ...>", "add channels she talks in"),
            Command("delchannel", ("dc", "delchannels", "removechannel"), "<id ...>", "remove channels she talks in"),
            Command("listchannels", ("lc", "listchannel", "channels"), "", "list her channels"),
            Command("mute", ("mu",), "[channel id ...]", "she stops doing anything in this channel (or those)"),
            Command("unmute", ("um",), "[channel id ...]", "she picks this channel (or those) back up"),
        ),
    ),
    (
        "amods",
        (
            Command("addp", ("ap", "addamod"), "<user or role id ...>", "make them amods (look-ups only)"),
            Command("delp", ("dp", "delamod", "removep"), "<user or role id ...>", "take that away again"),
            Command("listp", ("lp", "listamod", "amods"), "", "list the amods"),
        ),
    ),
    (
        "games",
        (
            Command(
                "wordle",
                ("wd",),
                "[status | force] [channel id]",
                "she plays today's wordle now (here, or in that channel; force: even if she already did), or how it's gone",
            ),
        ),
    ),
    (
        "safety modes",
        (
            Command(
                "modeset",
                ("ms",),
                "<safe|normal|unrestricted> <server, dm, group chat or user id ...>",
                "how far she can go in a server, dm or group chat (a user id means your dms with them). everything "
                "is safe until you change it",
            ),
            Command(
                "mode", ("mo",), "[server, dm, group chat or user id]", "the mode of a chat (this one without an id)"
            ),
            Command("modes", ("ml",), "", "what each mode means, every server's mode and the dms that aren't safe"),
            Command(
                "mediafilter",
                ("mf",),
                "<strict|moderate|off> <server, dm, group chat or user id ...>",
                "how filtered her gifs and the pictures she posts are there (MEDIA_FILTER everywhere else)",
            ),
            Command("mediafilters", ("mfl",), "", "what each media filter means, and the chats that have their own"),
        ),
    ),
    (
        "users",
        (
            Command("ignoreuser", ("iu", "ignoreusers"), "<id ...>", "ignore users completely (also forgets them)"),
            Command("unignoreuser", ("uu", "unignoreusers"), "<id ...>", "stop ignoring users"),
            Command("listusers", ("lu", "ignored"), "", "list ignored users"),
            Command("block", ("bl",), "<id ...>", "block users on discord (she ignores them from then on)"),
            Command("unblock", ("ub",), "<id ...>", "unblock users on discord"),
            Command("blocked", ("bd",), "", "who she's blocked"),
        ),
    ),
    (
        "memory",
        (
            Command(
                "mem",
                ("m", "memory"),
                "<who|server id>",
                "what she knows about someone or a server (also: self, update, reflect, raw, search)",
            ),
            Command(
                "forget",
                ("fg",),
                "<who|server id> <what>",
                "forget a fact (F3), field (age), all, or a server rule (R2) / note (N3)",
            ),
            Command("note", ("n",), "<who> [cat] <fact>", "add a fact by hand"),
            Command("set", ("sf",), "<who> <field> <value>", "set a profile field"),
            Command("forgetme", ("fm",), "", "she deletes what she knows about you and stops remembering new things"),
            Command(
                "printchat",
                ("pc",),
                "[--png|--pdf] <user|dm channel id>",
                "a printout of her whole dm with someone, styled like discord: a pdf, or one long png with --png",
            ),
            Command("rememberme", ("rm",), "", "undo forgetme"),
        ),
    ),
    (
        "feelings",
        (
            Command("mood", ("md",), "", "how she feels right now, and why"),
            Command(
                "feel",
                ("fl", "like"),
                "<who> [reset | like/trust/chemistry/hurt <n>]",
                "how she feels about someone and why, or set it by hand",
            ),
        ),
    ),
    (
        "sleep",
        (
            Command("sleep", ("sl",), "<server> [hours]", "send her away from a server for a while"),
            Command("wake", ("wk",), "<server|all>", "bring her back"),
            Command(
                "sleepexclude",
                ("se", "nosleep"),
                "<server ...>",
                "servers she never goes away from by herself, and stays up in even when her routine has her asleep",
            ),
            Command("sleepinclude", ("si",), "<server ...>", "undo sleepexclude"),
            Command("listsleep", ("ls", "sleepstatus"), "", "sleep settings, and where she's asleep or quiet now"),
            Command("quiet", ("q",), "<min|off> [server]", "completely quiet in a server, or everywhere without one"),
        ),
    ),
    (
        "voice",
        (
            Command(
                "novoice",
                ("nv", "voiceexclude"),
                "<server ...>",
                "servers where she never hops into vc by herself (she still joins when asked)",
            ),
            Command("yesvoice", ("yv", "voiceinclude"), "<server ...>", "undo novoice"),
            Command("listnovoice", ("lnv", "listvoice"), "", "servers where she doesn't hop into vc by herself"),
        ),
    ),
    (
        "speed",
        (
            Command(
                "nodelay",
                ("nd", "fast"),
                "<server ...>",
                "servers where she answers as fast as she can: no delays, no typing, no slowing down (dms stay normal)",
            ),
            Command("yesdelay", ("yd", "slow"), "<server ...>", "undo nodelay"),
            Command("listnodelay", ("lnd", "listfast"), "", "servers where she answers as fast as she can"),
            Command(
                "pace",
                ("rp", "replypace"),
                "<minutes|default> <server, channel, dm or user id ...>",
                "how long she takes to get to messages there: minutes on top of her usual pace, below 0 sooner "
                "(default: back to the server's, or REPLY_PACE_MIN)",
            ),
            Command("paces", ("rpl", "listpace"), "", "every server, channel and dm with a reply pace of its own"),
        ),
    ),
    (
        "words",
        (
            Command(
                "blacklist",
                ("bw", "badwords"),
                "[add|remove|clear] [word, phrase ...]",
                "words she never says (comma-separated, * at an end matches inside words)",
            ),
        ),
    ),
    (
        "her day",
        (
            Command("reminders", ("rem",), "[cancel <n>|clear]", "list or cancel pending reminders"),
            Command(
                "routine",
                ("rt",),
                "[redo|on|off|toggle]",
                "what she's doing and her next 24h (redo: replan, on/off/toggle: switch it)",
            ),
            Command("busy", ("bz",), "<min> [what]", "make her busy for a while"),
            Command("free", ("fr",), "[min]", "make her free for a while, whatever her plan says"),
        ),
    ),
    (
        "her profile",
        (
            Command(
                "profile", ("pr",), "[refresh]", "what she knows about her own discord profile (refresh: look again)"
            ),
            Command("life", ("lf",), "[text]", "her life story, or which parts of it come up for some text"),
            Command(
                "body",
                ("bo",),
                "[day <n>|reset]",
                "how her body feels today and where she is in her cycle (day <n>: move her to that day, reset: new cycle)",
            ),
            Command(
                "tweet", ("tw",), "[preview|now|on|off]", "her X account: last tweets, a preview, post now, on/off"
            ),
            Command(
                "pfp",
                ("pf", "avatar"),
                "[now | char <name> | <from> | every <h> [max h] | on | off]",
                "her profile picture: what it is, change it now, which character, how often, or turn changing it on/off",
            ),
            Command(
                "nick",
                ("nk", "nickname"),
                "<server id> <nickname | off | auto>",
                "her nickname in a server (only her server profile): set it, off to clear it, auto to let her pick one",
            ),
            Command(
                "nicks", ("nkl", "nicknames"), "", "her nickname in every server, and when she'll think of a new one"
            ),
            Command(
                "mind",
                ("mn", "thoughts"),
                "[think | diary | read <who> | forget <id|all>]",
                "what's on her mind: her thoughts, goals, lessons and diary (think: let her think it over now, read: her "
                "read on someone)",
            ),
            Command(
                "freezem",
                ("fzm", "freezememory"),
                "[user id ...]",
                "freeze her memory of someone: she keeps what she knows but learns and changes nothing more (no ids: "
                "who's frozen)",
            ),
            Command("unfreezem", ("ufm", "unfreezememory"), "<user id ...>", "let her memory of them change again"),
            Command(
                "sessions",
                ("ses", "device"),
                "",
                "which discord app her session shows up as, and any other sessions on her account that show by her name",
            ),
        ),
    ),
    (
        "bot",
        (
            Command(
                "stats", ("st", "status"), "", "uptime, reply latency, llm calls per reply, time per stage, fallbacks"
            ),
            Command(
                "maintenance",
                ("mt", "maint"),
                "[servers|stop|status]",
                "pause chat and run queued memory work now (servers: also look around every server)",
            ),
            Command(
                "practice",
                ("prac", "pt", "practise"),
                "[n|stop|status]",
                "pause chat and practise now on what's left of today's PRACTICE_PER_DAY (or n chats), for training",
            ),
            Command(
                "models",
                ("mdl", "loaded"),
                "",
                "the models and loras she has loaded right now, what each is for, and the servers they run on",
            ),
            Command("prefix", ("px", "setprefix"), "[new]", "show or change what commands start with"),
            Command("reload", ("r", "restart"), "", "restart her: reloads her code, config, prompts and services"),
            Command(
                "shutdown",
                ("off", "sd"),
                "",
                "turn her off: she finishes what she's in the middle of, saves and goes offline (no memory maintenance)",
            ),
            Command("help", ("h", "commands"), "[command]", "the list of commands, or more about one of them"),
        ),
    ),
)
LOOKUP = {
    word: command.name
    for _title, commands in GROUPS
    for command in commands
    for word in (command.name, *command.aliases)
}
PHRASES = {"forget me": "forgetme", "remember me": "rememberme"}


@dataclass
class Invocation:
    cmd: str
    name: str
    rest: str
    ids: list
    channel: object = None


def parse(text, prefix):
    text = (text or "").strip()
    if text[: len(prefix)].lower() != prefix.lower():
        return None
    head = text.split(maxsplit=1)[0]
    word, rest = head[len(prefix) :].lower(), text[len(head) :]
    name = PHRASES.get(f"{word} {rest.strip().lower()}") or LOOKUP.get(word)
    if name is None:
        return None
    return Invocation(head.lower(), name, rest, snowflakes(rest))


COMMANDS = {c.name: c for _title, commands in GROUPS for c in commands}


def _usage(c, prefix):
    return f"`{f'{prefix}{c.name} {c.args}'.strip()}`"


def _details(c, prefix):
    aliases = " ".join(f"`{prefix}{a}`" for a in c.aliases)
    return f"{_usage(c, prefix)}\n{c.about}" + (f"\n-# also {aliases}" if aliases else "")


AMOD = {
    "mem": ("[who]", "what she remembers about you, or someone in this server"),
    "feel": ("[who]", "how she feels about you, or someone in this server"),
    "mood": ("", "how she feels right now"),
    "stats": None,
    "models": None,
    "help": None,
}


def _groups(amod):
    if not amod:
        return GROUPS
    out = []
    for title, commands in GROUPS:
        mine = []
        for c in commands:
            if c.name in AMOD:
                view = AMOD[c.name]
                mine.append(replace(c, args=view[0], about=view[1]) if view else c)
        if mine:
            out.append((title, tuple(mine)))
    return tuple(out)


def help_text(prefix, topic="", amod=False):
    groups = _groups(amod)
    word = (topic or "").strip().lower()
    word = word[len(prefix) :] if prefix and word.startswith(prefix.lower()) else word
    if not word:
        lines = [f"**commands** · `{prefix}help <command>` for more"]
        for title, commands in groups:
            lines.append(f"**{title}** " + " ".join(f"`{c.name}`" for c in commands))
        return "\n".join(lines)
    for title, commands in groups:
        if word == title:
            return f"**{title}**\n" + "\n".join(f"{_usage(c, prefix)} {c.about}" for c in commands)
    name = PHRASES.get(word) or LOOKUP.get(word)
    found = {c.name: c for _title, commands in groups for c in commands}
    if name not in found:
        return f"no command called `{word}`, `{prefix}help` lists them"
    return _details(found[name], prefix)
