from dataclasses import dataclass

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
            Command("mute", ("mu",), "", "she stops doing anything in this channel (amods can use this too)"),
            Command("unmute", ("um",), "", "she picks this channel back up (amods can use this too)"),
        ),
    ),
    (
        "amods",
        (
            Command(
                "addp", ("ap", "addamod"), "<user or role id ...>", "let them use mute and unmute, and nothing else"
            ),
            Command("delp", ("dp", "delamod", "removep"), "<user or role id ...>", "take that away again"),
            Command("listp", ("lp", "listamod", "amods"), "", "list the users and roles that can mute her"),
        ),
    ),
    (
        "safety modes",
        (
            Command(
                "modeset",
                ("ms",),
                "<safe|normal|unrestricted> <server id ...>",
                "how far she can go in a server. every server is safe until you change it",
            ),
            Command("mode", ("mo",), "[server id]", "the mode a server is in (this one without an id)"),
            Command("modes", ("ml",), "", "what each mode means, and every server's mode"),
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
            Command("mem", ("m",), "<who>", "what she remembers (also: self, update, reflect, raw, search)"),
            Command(
                "forget", ("fg",), "<who> <what>", "forget a fact (F3), a field (age, portrait) or everything (all)"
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
        "her day",
        (
            Command("reminders", ("rem",), "[cancel <n>|clear]", "list or cancel pending reminders"),
            Command(
                "routine",
                ("rt",),
                "[redo]",
                "what she's doing now and her plan for the next 24 hours (redo: plan again)",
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
            Command(
                "pfp",
                ("pf", "avatar"),
                "[now | char <name> | <from> | every <h> [max h] | on | off]",
                "her profile picture: what it is, change it now, which character, how often, or turn changing it on/off",
            ),
        ),
    ),
    (
        "bot",
        (
            Command("stats", ("st",), "", "reply latency, llm calls per reply, time per stage, fallbacks"),
            Command("prefix", ("px", "setprefix"), "[new]", "show or change what commands start with"),
            Command("reload", ("rl", "restart"), "", "restart her: reloads her code, config, prompts and services"),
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


def help_text(prefix, topic=""):
    word = (topic or "").strip().lower()
    word = word[len(prefix) :] if prefix and word.startswith(prefix.lower()) else word
    if not word:
        lines = [f"**commands** · `{prefix}help <command>` for more"]
        for title, commands in GROUPS:
            lines.append(f"**{title}** " + " ".join(f"`{c.name}`" for c in commands))
        return "\n".join(lines)
    for title, commands in GROUPS:
        if word == title:
            return f"**{title}**\n" + "\n".join(f"{_usage(c, prefix)} {c.about}" for c in commands)
    name = PHRASES.get(word) or LOOKUP.get(word)
    if name is None:
        return f"no command called `{word}`, `{prefix}help` lists them"
    return _details(COMMANDS[name], prefix)
