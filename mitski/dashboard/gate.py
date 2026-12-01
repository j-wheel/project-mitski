import re
import time
from collections import OrderedDict

import discord

from mitski.core import logs
from mitski.core.component import Component

log = logs.get("dashboard")

KEEP = 400
WATCH_SEC = 1800
MODAL_SEC = 900
HISTORY = 15
CHANNELS_MAX = 6
REPLIES_MAX = 25
DM_SEC = 3600
EPHEMERAL = 1 << 6
COMPONENTS_V2 = 1 << 15
BUTTON, STRING_SELECT = 2, 3
LINK_STYLE, PREMIUM_STYLE = 5, 6
LEVELS = ("none", "low", "medium", "high", "highest")
GATE_NAMES = re.compile(
    r"verif|rules?\b|welcome|start|gate|captcha|human|robot|get-?roles?|self-?roles?|reaction-?roles?|onboard|entry|"
    r"access|unlock|agree|accept|read-?me|intro|info|faq|guide",
    re.I,
)


def _wrapped(*args, **kwargs):
    from discord.interactions import _wrapped_interaction

    return _wrapped_interaction(*args, **kwargs)


def _nonce():
    from discord.utils import _generate_nonce

    return _generate_nonce()


def find_component(components, custom_id):
    for c in components or []:
        if not isinstance(c, dict):
            continue
        if c.get("custom_id") == custom_id:
            return c
        accessory = c.get("accessory")
        if isinstance(accessory, dict) and accessory.get("custom_id") == custom_id:
            return accessory
        found = find_component(c.get("components"), custom_id)
        if found is not None:
            return found
    return None


def _avatar(author):
    aid, avatar = author.get("id"), author.get("avatar")
    return f"https://cdn.discordapp.com/avatars/{aid}/{avatar}.png?size=64" if aid and avatar else ""


class Gate(Component):
    def __init__(self, app, dashboard=None):
        super().__init__(app)
        self.dashboard = dashboard
        self.raw = OrderedDict()
        self.msgs = {}
        self.caught = OrderedDict()
        self.watching = {}
        self.modals = OrderedDict()
        self.commands = {}
        self.originals = {}

    @property
    def on(self):
        d = self.dashboard
        return d is not None and d.on and d.runner is not None

    @property
    def _state(self):
        return getattr(self.app.client, "_connection", None)

    def install(self):
        parsers = getattr(self._state, "parsers", None)
        if not isinstance(parsers, dict) or self.originals:
            return
        for name, update in (("MESSAGE_CREATE", False), ("MESSAGE_UPDATE", True)):
            original = parsers.get(name)
            if original is not None:
                self.originals[name] = original
                parsers[name] = self._wrap(original, update)

    def uninstall(self):
        parsers = getattr(self._state, "parsers", None)
        if isinstance(parsers, dict):
            parsers.update(self.originals)
        self.originals = {}

    def _wrap(self, original, update):
        def parse(data):
            original(data)
            try:
                self.seen(data, update)
            except Exception:
                log.debug("couldn't keep a message for the dashboard", exc_info=True)

        return parse

    def watch(self, gid):
        if gid:
            self.watching[int(gid)] = time.time() + WATCH_SEC

    def _watched(self, gid):
        return gid is not None and self.watching.get(int(gid), 0) > time.time()

    def wanted(self, data):
        me = self.me.id if self.me else None
        author = data.get("author") or {}
        if me is not None and str(author.get("id")) == str(me):
            return False
        if (data.get("flags") or 0) & EPHEMERAL:
            return True
        meta = data.get("interaction_metadata") or data.get("interaction") or {}
        if me is not None and str((meta.get("user") or {}).get("id")) == str(me):
            return True
        if not author.get("bot"):
            return False
        gid = data.get("guild_id")
        return gid is None or self._watched(gid)

    def seen(self, data, update=False):
        if not self.on or "id" not in data:
            return
        mid = int(data["id"])
        old = self.raw.get(mid)
        if old is None and not self.wanted(data):
            return
        merged = {**old, **data} if old else data
        self.keep(merged)
        self.caught[mid] = True
        self.caught.move_to_end(mid)
        while len(self.caught) > KEEP:
            self.caught.popitem(last=False)
        self.dashboard.tap.publish({"type": "gate", "t": time.time(), "message": self.card(mid)})

    def keep(self, raw, channel=None):
        mid = int(raw["id"])
        state = self._state
        msg = None
        if state is not None:
            if channel is None:
                channel, _ = state._get_guild_channel(raw)
            msg = state.create_message(channel=channel, data=raw)
        self.raw[mid] = raw
        self.raw.move_to_end(mid)
        self.msgs[mid] = msg
        while len(self.raw) > KEEP:
            old, _ = self.raw.popitem(last=False)
            self.msgs.pop(old, None)
        return mid

    def card(self, mid):
        raw = self.raw[mid]
        msg = self.msgs.get(mid)
        author = raw.get("author") or {}
        flags = raw.get("flags") or 0
        meta = raw.get("interaction_metadata") or raw.get("interaction") or {}
        channel = getattr(msg, "channel", None)
        return {
            "id": str(mid),
            "channel": str(raw.get("channel_id") or ""),
            "guild": str(raw["guild_id"]) if raw.get("guild_id") else None,
            "where": getattr(channel, "name", None) or ("" if raw.get("guild_id") else "dm"),
            "author": {
                "id": str(author.get("id") or ""),
                "name": author.get("global_name") or author.get("username") or "",
                "avatar": _avatar(author),
                "bot": bool(author.get("bot")),
            },
            "mine": bool(self.me and str(author.get("id")) == str(self.me.id)),
            "content": raw.get("content") or "",
            "t": discord.utils.snowflake_time(mid).timestamp(),
            "ephemeral": bool(flags & EPHEMERAL),
            "v2": bool(flags & COMPONENTS_V2),
            "embeds": raw.get("embeds") or [],
            "attachments": [
                {
                    "name": a.get("filename") or "file",
                    "url": a.get("url") or a.get("proxy_url") or "",
                    "image": str(a.get("content_type") or "").startswith("image/"),
                }
                for a in raw.get("attachments") or []
            ],
            "components": raw.get("components") or [],
            "reactions": [
                {
                    "name": (r.get("emoji") or {}).get("name") or "",
                    "id": (r.get("emoji") or {}).get("id"),
                    "animated": bool((r.get("emoji") or {}).get("animated")),
                    "count": r.get("count") or 0,
                    "me": bool(r.get("me")),
                }
                for r in raw.get("reactions") or []
            ],
            "used": meta.get("name") or "",
        }

    def requirements(self, guild):
        level = getattr(guild.verification_level, "name", str(guild.verification_level))
        n = LEVELS.index(level) if level in LEVELS else 0
        user, member, now = self.app.client.user, getattr(guild, "me", None), time.time()
        out = []
        if n >= 1:
            out.append({"text": "a verified email on her account", "ok": getattr(user, "verified", None)})
        if n >= 2:
            created = getattr(user, "created_at", None)
            out.append(
                {"text": "her account older than 5 minutes", "ok": bool(created and now - created.timestamp() > 300)}
            )
        if n >= 3:
            joined = getattr(member, "joined_at", None)
            left = max(0, int(600 - (now - joined.timestamp()))) if joined else 0
            out.append({"text": "in the server for 10 minutes", "ok": left == 0, "wait": left})
        if n >= 4:
            out.append(
                {"text": "a verified phone number on her account", "ok": bool(getattr(user, "phone", None)) or None}
            )
        return {"level": level, "needs": out}

    def gate_channels(self, guild):
        me = getattr(guild, "me", None)
        visible = [c for c in getattr(guild, "text_channels", []) if me is None or c.permissions_for(me).read_messages]
        visible.sort(key=lambda c: getattr(c, "position", 0))
        if len(visible) <= CHANNELS_MAX:
            return visible
        rules = getattr(guild, "rules_channel", None)
        picks = [c for c in visible if c == rules or GATE_NAMES.search(c.name or "")]
        return (picks or visible)[:CHANNELS_MAX]

    async def overview(self, gid):
        client = self.app.client
        guild = client.get_guild(int(gid))
        if guild is None:
            raise ValueError("she isn't in that server")
        self.watch(guild.id)
        me = getattr(guild, "me", None)
        out = {
            "guild": {
                "id": str(guild.id),
                "name": guild.name,
                "icon": str(getattr(getattr(guild, "icon", None), "url", "") or ""),
            },
            "verification": self.requirements(guild),
            "pending": bool(getattr(me, "pending", False)),
            "channels": [],
            "replies": [],
            "modals": self.modal_list(),
        }
        for ch in self.gate_channels(guild):
            perms = ch.permissions_for(me) if me is not None else None
            row = {
                "id": str(ch.id),
                "name": ch.name,
                "category": getattr(getattr(ch, "category", None), "name", "") or "",
                "can_send": bool(getattr(perms, "send_messages", True)),
                "can_react": bool(getattr(perms, "add_reactions", True)),
                "commands": bool(getattr(perms, "use_application_commands", True)),
                "messages": [],
                "error": "",
            }
            try:
                raws = await client.http.logs_from(ch.id, HISTORY)
                row["messages"] = [self.card(self.keep(raw, ch)) for raw in reversed(raws)]
            except discord.HTTPException as e:
                row["error"] = f"discord said {e.status}: {e.text or e}"
            out["channels"].append(row)
        out["replies"] = self.replies(guild.id)
        return out

    def replies(self, gid=None):
        now = time.time()
        rows = []
        for mid in reversed(self.caught):
            raw = self.raw.get(mid)
            if raw is None:
                continue
            in_guild = raw.get("guild_id") is not None and int(raw["guild_id"]) == int(gid or 0)
            bot_dm = raw.get("guild_id") is None and now - discord.utils.snowflake_time(mid).timestamp() < DM_SEC
            if in_guild or bot_dm:
                rows.append(self.card(mid))
            if len(rows) >= REPLIES_MAX:
                break
        return list(reversed(rows))

    def _message(self, mid):
        mid = int(mid)
        raw, msg = self.raw.get(mid), self.msgs.get(mid)
        if raw is None or msg is None:
            raise ValueError("that message isn't loaded anymore, refresh the page")
        return raw, msg

    async def _interact(self, kind, channel, data, **kwargs):
        from discord.enums import InteractionType
        from discord.errors import InvalidData

        try:
            done = await _wrapped(self._state, _nonce(), getattr(InteractionType, kind), None, channel, data, **kwargs)
        except InvalidData:
            return {"ok": None, "note": "discord didn't say whether it worked, watch for a reply"}
        ok = getattr(done, "successful", None)
        return {"ok": ok if isinstance(ok, bool) else None}

    async def use(self, mid, custom_id, values=None):
        raw, msg = self._message(mid)
        comp = find_component(raw.get("components"), str(custom_id or ""))
        if comp is None:
            raise ValueError("that isn't on the message anymore, refresh the page")
        if comp.get("disabled"):
            raise ValueError("that's disabled")
        kind = comp.get("type")
        if kind == BUTTON:
            if comp.get("url") or comp.get("style") == LINK_STYLE:
                return {"url": comp.get("url") or ""}
            if comp.get("style") == PREMIUM_STYLE:
                raise ValueError("that's a paid button, use the Discord app for it")
            data = {"component_type": BUTTON, "custom_id": comp["custom_id"]}
        elif kind == STRING_SELECT:
            values = [str(v) for v in values or []]
            allowed = {str(o.get("value")) for o in comp.get("options") or []}
            low, high = comp.get("min_values", 1), comp.get("max_values", 1)
            if not set(values) <= allowed:
                raise ValueError("that isn't one of the choices")
            if not low <= len(values) <= high:
                raise ValueError(f"pick {low}" + (f" to {high}" if high != low else ""))
            data = {"component_type": STRING_SELECT, "custom_id": comp["custom_id"], "values": values}
        else:
            raise ValueError("that kind of menu (picking people, roles or channels) only works in the Discord app")
        self.watch(getattr(getattr(msg, "guild", None), "id", None))
        log.info("used %r on a message in %s from the dashboard", comp.get("label") or comp["custom_id"], msg.channel)
        return await self._interact("component", msg.channel, data, message=msg)

    async def react(self, mid, name, eid=None, on=True):
        raw, msg = self._message(mid)
        reaction = next(
            (
                r
                for r in raw.get("reactions") or []
                if (r.get("emoji") or {}).get("name") == name and str((r.get("emoji") or {}).get("id")) == str(eid)
            ),
            None,
        )
        if reaction is None:
            raise ValueError("she can only click a reaction that's already there")
        emoji = f"{name}:{eid}" if eid else name
        if on:
            await msg.add_reaction(emoji)
        else:
            await msg.remove_reaction(emoji, self.app.client.user)
        if bool(reaction.get("me")) != on:
            reaction["me"] = on
            reaction["count"] = max(0, (reaction.get("count") or 0) + (1 if on else -1))
        return {"ok": True, "message": self.card(int(mid))}

    def modal(self, modal):
        if not self.on:
            return
        now = time.time()
        for key, (t, _) in list(self.modals.items()):
            if now - t > MODAL_SEC:
                self.modals.pop(key, None)
        key = str(modal.id)
        self.modals[key] = (now, modal)
        log.info("a form popped up for her: %s, answer it on the dashboard", modal.title)
        self.dashboard.tap.publish({"type": "modal", "t": now, "modal": self.modal_card(key)})

    def _inputs(self, modal):
        found = []
        for r, row in enumerate(modal.components or []):
            children = getattr(row, "children", None)
            for c, comp in enumerate(children if children is not None else [row]):
                if comp is not None and type(comp).__name__ == "TextInput":
                    found.append((f"{r}.{c}", comp))
        return found

    def modal_card(self, key):
        t, modal = self.modals[key]
        inputs = self._inputs(modal)
        return {
            "id": key,
            "t": t,
            "title": modal.title,
            "app": getattr(getattr(modal, "application", None), "name", "") or "",
            "fields": [
                {
                    "key": k,
                    "label": comp.label or "",
                    "paragraph": getattr(comp.style, "name", "") == "paragraph",
                    "placeholder": comp.placeholder or "",
                    "required": bool(comp.required),
                    "min": comp.min_length,
                    "max": comp.max_length,
                    "value": getattr(comp, "value", None) or "",
                }
                for k, comp in inputs
            ],
            "partial": len(inputs) < sum(1 for row in modal.components or [] if row is not None)
            or any(row is None for row in modal.components or []),
        }

    def modal_list(self):
        return [self.modal_card(k) for k, (t, _) in self.modals.items() if time.time() - t < MODAL_SEC]

    async def submit(self, key, values):
        entry = self.modals.get(str(key))
        if entry is None:
            raise ValueError("that form is gone (they time out after 15 minutes)")
        _, modal = entry
        for k, comp in self._inputs(modal):
            value = str((values or {}).get(k) or "")
            if comp.required and not value.strip():
                raise ValueError(f'"{comp.label}" needs an answer')
            if value and comp.min_length and len(value) < comp.min_length:
                raise ValueError(f'"{comp.label}" needs at least {comp.min_length} characters')
            if comp.max_length and len(value) > comp.max_length:
                raise ValueError(f'"{comp.label}" takes at most {comp.max_length} characters')
            comp.answer(value or None)
        self.modals.pop(str(key), None)
        log.info("answered the form %r from the dashboard", modal.title)
        from discord.errors import InvalidData

        try:
            done = await modal.submit()
        except InvalidData:
            return {"ok": None, "note": "discord didn't say whether it worked, watch for a reply"}
        ok = getattr(done, "successful", None)
        return {"ok": ok if isinstance(ok, bool) else None}

    def dismiss(self, key):
        return {"ok": self.modals.pop(str(key), None) is not None}

    async def _channel(self, cid):
        client = self.app.client
        ch = client.get_channel(int(cid)) or await client.fetch_channel(int(cid))
        if ch is None:
            raise ValueError("can't find that channel")
        return ch

    async def slash(self, cid):
        ch = await self._channel(cid)
        found = {}
        rows = []

        def walk(cmd, path, app):
            if cmd.is_group():
                for child in getattr(cmd, "children", []):
                    walk(child, [*path, child.name], app)
                return
            name = " ".join(path)
            found[name] = cmd
            rows.append(
                {
                    "path": name,
                    "description": getattr(cmd, "description", "") or "",
                    "app": app,
                    "options": [
                        {
                            "name": o.name,
                            "description": o.description or "",
                            "required": bool(o.required),
                            "type": getattr(o.type, "name", str(o.type)),
                            "choices": [c.name for c in getattr(o, "choices", []) or []],
                        }
                        for o in getattr(cmd, "options", []) or []
                    ],
                }
            )

        for cmd in await ch.application_commands():
            if type(cmd).__name__ == "SlashCommand":
                walk(cmd, [cmd.name], getattr(getattr(cmd, "application", None), "name", "") or "")
        self.commands[str(ch.id)] = found
        rows.sort(key=lambda r: (not GATE_NAMES.search(r["path"]), r["path"]))
        return rows

    async def run(self, cid, path, options):
        ch = await self._channel(cid)
        found = self.commands.get(str(ch.id))
        if found is None or path not in found:
            await self.slash(cid)
            found = self.commands.get(str(ch.id)) or {}
        cmd = found.get(path)
        if cmd is None:
            raise ValueError(f"no /{path} here")
        kwargs = {}
        for o in getattr(cmd, "options", []) or []:
            value = (options or {}).get(o.name)
            if value in (None, ""):
                if o.required:
                    raise ValueError(f"/{path} needs {o.name}")
                continue
            kind = getattr(o.type, "name", "")
            if kind == "integer":
                value = int(value)
            elif kind == "number":
                value = float(value)
            elif kind == "boolean":
                value = str(value).lower() in ("true", "yes", "1", "on")
            elif kind in ("user", "channel", "role", "mentionable"):
                value = discord.Object(int(value))
            elif kind == "attachment":
                raise ValueError("commands that need a file only work in the Discord app")
            kwargs[o.name] = value
        self.watch(getattr(getattr(ch, "guild", None), "id", None))
        log.info("used /%s in %s from the dashboard", path, ch)
        from discord.errors import InvalidData

        try:
            done = await cmd(ch, **kwargs)
        except InvalidData:
            return {"ok": None, "note": "discord didn't say whether it worked, watch for a reply"}
        ok = getattr(done, "successful", None)
        return {"ok": ok if isinstance(ok, bool) else None}
