import asyncio
import itertools
import re
import time

import discord

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.text import cut

log = logs.get("dashboard")

CAPTCHA_WAIT_SEC = 300
GUILD_WAIT_SEC = 15
DM_LIST = 100
HISTORY_MAX = 100
SEND_MAX = 2000
TERMS = "TERMS"
DONE = {"unfriend": "unfriended", "decline": "declined", "cancel": "cancelled the request to"}


def _when(dt):
    return dt.timestamp() if dt else None


def _user(u):
    if u is None:
        return None
    return {
        "id": str(u.id),
        "name": getattr(u, "name", "") or str(u.id),
        "display": getattr(u, "display_name", None) or getattr(u, "global_name", None) or getattr(u, "name", ""),
        "avatar": str(getattr(getattr(u, "display_avatar", None), "url", "") or ""),
    }


MENTION = re.compile(r"<(@[!&]?|#)(\d+)>|<a?:(\w+):\d+>")


def readable(m):
    guild = getattr(m, "guild", None)
    client_user = {u.id: u for u in getattr(m, "mentions", None) or []}

    def name(match):
        kind, i, emoji = match.group(1), match.group(2), match.group(3)
        if emoji:
            return f":{emoji}:"
        i = int(i)
        if kind == "#":
            ch = guild.get_channel(i) if guild is not None else None
            return f"#{getattr(ch, 'name', 'channel')}"
        if kind == "@&":
            role = guild.get_role(i) if guild is not None else None
            return f"@{getattr(role, 'name', 'role')}"
        user = client_user.get(i) or (guild.get_member(i) if guild is not None else None)
        return f"@{getattr(user, 'display_name', None) or getattr(user, 'name', 'someone')}"

    return MENTION.sub(name, getattr(m, "content", "") or "")


def _emoji(e):
    if not e or not (e.get("id") or e.get("name")):
        return "", ""
    if e.get("id"):
        ext = "gif" if e.get("animated") else "png"
        return f":{e.get('name') or 'emoji'}:", f"https://cdn.discordapp.com/emojis/{e['id']}.{ext}?size=32"
    return e.get("name") or "", ""


def _prompt(p):
    options = []
    for o in p.get("options") or []:
        text, img = _emoji(o.get("emoji"))
        options.append(
            {
                "id": str(o["id"]),
                "title": o.get("title") or "",
                "description": o.get("description") or "",
                "emoji": text,
                "emoji_img": img,
            }
        )
    return {
        "id": str(p["id"]),
        "title": p.get("title") or "",
        "single": bool(p.get("single_select")),
        "required": bool(p.get("required")),
        "before_joining": bool(p.get("in_onboarding", True)),
        "dropdown": p.get("type") == 1,
        "options": options,
    }


def _stamps(seen):
    now = int(time.time() * 1000)
    if isinstance(seen, dict):
        return {str(k): int(v) for k, v in seen.items()}
    return {str(k): now for k in seen or []}


class Captchas:
    _ids = itertools.count(1)

    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.pending = {}

    async def solve(self, exception, client=None):
        if not self.dashboard.on or self.dashboard.runner is None:
            raise exception
        cid = str(next(self._ids))
        future = asyncio.get_running_loop().create_future()
        self.pending[cid] = {
            "id": cid,
            "service": getattr(exception, "service", "hcaptcha"),
            "sitekey": getattr(exception, "sitekey", ""),
            "rqdata": getattr(exception, "rqdata", None),
            "rqtoken": getattr(exception, "rqtoken", None),
            "invisible": bool(getattr(exception, "should_serve_invisible", False)),
            "t": time.time(),
            "future": future,
        }
        log.warning("discord wants a captcha, waiting for it to be solved on the dashboard")
        self.dashboard.tap.publish({"type": "captcha", "t": time.time(), "captcha": self.public(cid)})
        try:
            return await asyncio.wait_for(future, CAPTCHA_WAIT_SEC)
        except TimeoutError:
            log.warning("nobody solved the captcha in time")
            raise exception from None
        finally:
            self.pending.pop(cid, None)

    def public(self, cid):
        c = self.pending.get(cid)
        return {k: v for k, v in c.items() if k != "future"} if c else None

    def listing(self):
        return [self.public(cid) for cid in list(self.pending)]

    def answer(self, cid, token):
        c = self.pending.get(cid)
        if c is None or c["future"].done():
            return False
        if token:
            c["future"].set_result(str(token))
        else:
            c["future"].set_exception(discord.ClientException("captcha cancelled from the dashboard"))
        return True


class Ops(Component):
    async def preview(self, url):
        invite = await self.app.client.fetch_invite(url, with_counts=True)
        guild = invite.guild
        return {
            "code": invite.code,
            "guild": {
                "id": str(getattr(guild, "id", "") or ""),
                "name": getattr(guild, "name", "") or "",
                "description": getattr(guild, "description", "") or "",
                "icon": str(getattr(getattr(guild, "icon", None), "url", "") or ""),
            }
            if guild
            else None,
            "channel": getattr(invite.channel, "name", "") or "",
            "members": invite.approximate_member_count,
            "online": invite.approximate_presence_count,
            "inviter": _user(invite.inviter),
            "already": bool(guild and self.app.client.get_guild(guild.id)),
            "verification_form": bool(getattr(invite, "show_verification_form", False)),
            "expires": _when(getattr(invite, "expires_at", None)),
        }

    async def join(self, url):
        accepted = await self.app.client.accept_invite(url)
        guild = accepted.guild
        if guild is None:
            return {"joined": True, "guild": None, "note": "that invite wasn't for a server (a group dm or a friend)"}
        log.info("joined %s from the dashboard", getattr(guild, "name", guild.id))
        steps = await self.steps(guild.id)
        return {"joined": True, "guild": {"id": str(guild.id), "name": getattr(guild, "name", "")}, **steps}

    async def _guild(self, gid):
        client = self.app.client
        for _ in range(GUILD_WAIT_SEC * 2):
            guild = client.get_guild(int(gid))
            if guild is not None:
                return guild
            await asyncio.sleep(0.5)
        return None

    async def steps(self, gid):
        out = {"verification": None, "onboarding": None, "pending": False, "onboarded": False, "errors": []}
        http = self.app.client.http
        try:
            form = await http.get_member_verification(int(gid))
            fields = (form or {}).get("form_fields") or []
            if fields:
                out["verification"] = {
                    "version": form.get("version"),
                    "description": form.get("description") or "",
                    "fields": fields,
                }
        except discord.NotFound:
            pass
        except discord.HTTPException as e:
            out["errors"].append(f"couldn't load the rules: discord said {e.status}: {e.text or e}")
        try:
            data = await http.get_guild_onboarding(int(gid))
        except discord.NotFound:
            data = None
        except discord.HTTPException as e:
            data = None
            out["errors"].append(f"couldn't load the onboarding: discord said {e.status}: {e.text or e}")
        if data and data.get("enabled") and data.get("prompts"):
            out["onboarding"] = {
                "mode": data.get("mode", 0),
                "prompts": [_prompt(p) for p in data["prompts"]],
                "chosen": [str(o) for o in data.get("responses") or []],
            }
        guild = await self._guild(gid)
        member = getattr(guild, "me", None) if guild is not None else None
        out["pending"] = bool(getattr(member, "pending", False))
        out["onboarded"] = bool(getattr(getattr(member, "flags", None), "completed_onboarding", False))
        return out

    async def verify(self, gid, version, fields, answers):
        filled = []
        for i, field in enumerate(fields):
            field = dict(field)
            given = answers.get(str(i))
            if field.get("field_type") == TERMS:
                field["response"] = True
            elif given is not None:
                field["response"] = given
            filled.append(field)
        result = await self.app.client.http.accept_member_verification(int(gid), version=version, form_fields=filled)
        status = (result or {}).get("application_status") if isinstance(result, dict) else None
        log.info("answered %s's rules/questions from the dashboard (%s)", gid, status or "accepted")
        return {"status": status or "accepted"}

    async def onboard(self, gid, option_ids, prompts_seen, options_seen=None, first=False):
        from discord.http import Route

        payload = {
            "onboarding_responses": [str(o) for o in option_ids],
            "onboarding_prompts_seen": _stamps(prompts_seen),
            "onboarding_responses_seen": _stamps(option_ids if options_seen is None else options_seen),
        }
        http = self.app.client.http

        def route(method):
            return Route(method, "/guilds/{guild_id}/onboarding-responses", guild_id=int(gid))

        if first:
            try:
                await http.request(route("POST"), json=payload)
            except discord.HTTPException as created:
                if created.status >= 500:
                    raise
                try:
                    await http.request(route("PUT"), json=payload)
                except discord.HTTPException:
                    raise created from None
        else:
            await http.request(route("PUT"), json=payload)
        log.info("answered %s's onboarding from the dashboard (%s)", gid, "before joining" if first else "customize")
        return {"ok": True}

    async def leave(self, gid):
        guild = self.app.client.get_guild(int(gid))
        if guild is None:
            raise ValueError("she isn't in that server")
        name = guild.name
        mine = [c.id for c in getattr(guild, "text_channels", []) if c.id in self.cfg.channels]
        await guild.leave()
        if mine:
            before = self.cfg.saved_list("CHANNELS")
            self.cfg.save_list("CHANNELS", [c for c in before if c not in mine])
            self.cfg.refresh_live("CHANNELS", [*before, *mine])
        log.info("left %s from the dashboard", name)
        return {"left": name, "channels_dropped": len(mine)}

    def dms(self):
        rows = []
        for ch in list(self.app.client.private_channels)[:DM_LIST]:
            recipients = list(getattr(ch, "recipients", None) or [getattr(ch, "recipient", None)])
            recipients = [r for r in recipients if r is not None]
            group = isinstance(ch, discord.GroupChannel)
            name = getattr(ch, "name", None) or ", ".join(getattr(r, "display_name", r.name) for r in recipients)
            rows.append(
                {
                    "id": str(ch.id),
                    "group": group,
                    "name": name or "dm",
                    "users": [_user(r) for r in recipients],
                    "mode": self.app.policy.mode(ch),
                    "media": self.app.media_filter.chosen(ch.id),
                    "pace": self.app.pace.own(ch.id),
                    "last": getattr(ch, "last_message_id", None) or 0,
                }
            )
        rows.sort(key=lambda r: -int(r["last"]))
        for r in rows:
            r["last"] = str(r["last"])
        return rows

    async def _channel(self, cid=None, uid=None):
        client = self.app.client
        if cid:
            ch = client.get_channel(int(cid))
            if ch is None:
                ch = await client.fetch_channel(int(cid))
            return ch
        user = client.get_user(int(uid)) or await client.fetch_user(int(uid))
        return user.dm_channel or await user.create_dm()

    async def history(self, cid, before=None, limit=50):
        ch = await self._channel(cid)
        me = self.me.id if self.me else None
        kwargs = {"limit": max(1, min(HISTORY_MAX, int(limit)))}
        if before:
            kwargs["before"] = discord.Object(id=int(before))
        out = []
        async for m in ch.history(**kwargs):
            replied = getattr(getattr(m, "reference", None), "resolved", None)
            out.append(
                {
                    "id": str(m.id),
                    "author": _user(m.author),
                    "mine": m.author.id == me,
                    "text": m.content,
                    "shown": readable(m),
                    "t": m.created_at.timestamp(),
                    "edited": bool(m.edited_at),
                    "attachments": [{"name": a.filename, "url": a.url} for a in m.attachments],
                    "stickers": [s.name for s in getattr(m, "stickers", [])],
                    "reply_to": str(m.reference.message_id) if m.reference and m.reference.message_id else None,
                    "replied": {
                        "who": getattr(replied.author, "display_name", "?"),
                        "text": cut(readable(replied) or "", 120),
                    }
                    if isinstance(replied, discord.Message)
                    else None,
                    "reactions": [
                        {"emoji": str(r.emoji), "count": r.count, "me": bool(getattr(r, "me", False))}
                        for r in getattr(m, "reactions", None) or []
                        if isinstance(getattr(r, "count", None), int)
                    ],
                    "embeds": [
                        {
                            "title": e.title or "",
                            "text": cut(e.description or "", 400),
                            "image": getattr(getattr(e, "image", None), "url", None)
                            or getattr(getattr(e, "thumbnail", None), "url", None),
                        }
                        for e in getattr(m, "embeds", None) or []
                    ],
                    "system": m.type not in (discord.MessageType.default, discord.MessageType.reply),
                }
            )
        out.reverse()
        return out

    def browse_tree(self):
        out = []
        for g in sorted(self.app.client.guilds, key=lambda g: g.name.lower()):
            me = getattr(g, "me", None)
            channels = []
            for ch in sorted(
                [c for c in g.channels if isinstance(c, discord.ForumChannel) or callable(getattr(c, "history", None))],
                key=lambda c: (getattr(getattr(c, "category", None), "position", -1), getattr(c, "position", 0)),
            ):
                channels.append(self._browse_channel(ch, me))
                for t in sorted(getattr(ch, "threads", None) or [], key=lambda t: -(t.last_message_id or 0))[:10]:
                    channels.append(self._browse_channel(t, me))
            out.append(
                {
                    "id": str(g.id),
                    "name": g.name,
                    "icon": str(getattr(getattr(g, "icon", None), "url", "") or ""),
                    "channels": channels,
                    **self.server_settings(g),
                }
            )
        return out

    def server_settings(self, g):
        cfg, app = self.cfg, self.app
        return {
            "members": getattr(g, "member_count", None) or len(getattr(g, "members", []) or []),
            "mode": app.policy.mode_in(g),
            "media": app.media_filter.chosen(g.id),
            "voice_excluded": g.id in cfg.voice_exclude,
            "sleep_excluded": g.id in cfg.sleep_exclude,
            "no_delay": g.id in cfg.no_delay,
            "away": app.away.state(g.id) or "",
            "pace": app.pace.own(g.id),
            "nick": app.nicknames.current(g),
            "her_channels": sum(1 for c in getattr(g, "channels", []) if c.id in cfg.channels),
        }

    def pace_limits(self):
        low, high = self.app.pace.bounds
        return {"default": self.app.pace.default, "low": low, "high": high}

    def _browse_channel(self, ch, me):
        perms = ch.permissions_for(me) if me is not None else None
        thread = isinstance(ch, discord.Thread)
        forum = isinstance(ch, discord.ForumChannel)
        read = perms is None or (perms.view_channel and perms.read_message_history)
        write = perms is None or (
            perms.view_channel and (perms.send_messages_in_threads if thread else perms.send_messages)
        )
        return {
            "id": str(ch.id),
            "name": ch.name,
            "kind": "thread" if thread else type(ch).__name__.replace("Channel", "").lower(),
            "category": getattr(getattr(ch if not thread else ch.parent, "category", None), "name", "") or "",
            "parent": str(ch.parent_id) if thread else None,
            "can_read": bool(read) and not forum,
            "can_send": bool(write) and not forum,
            "hers": ch.id in self.cfg.channels,
            "muted": ch.id in self.cfg.muted or getattr(ch, "parent_id", None) in self.cfg.muted,
            "pace": self.app.pace.own(ch.id),
            "nsfw": bool(getattr(ch, "is_nsfw", lambda: False)()),
            "topic": cut(getattr(ch, "topic", None) or "", 200),
        }

    async def send(self, text, cid=None, uid=None, reply_to=None):
        text = str(text or "").strip()
        if not text:
            raise ValueError("nothing to send")
        if len(text) > SEND_MAX:
            raise ValueError(f"discord takes at most {SEND_MAX} characters")
        ch = await self._channel(cid, uid)
        reference = None
        if reply_to:
            try:
                reference = await ch.fetch_message(int(reply_to))
            except (discord.HTTPException, ValueError):
                reference = None
        sent = await ch.send(text, allowed_mentions=discord.AllowedMentions.none(), reference=reference)
        self.state.recent_said[ch.id].append(text)
        log.info("sent as her from the dashboard to %s: %s", getattr(ch, "recipient", None) or ch.id, text[:120])
        return {"id": str(sent.id), "channel": str(ch.id)}

    def relationships(self):
        rows = []
        for r in list(getattr(self.app.client, "relationships", None) or []):
            kind = getattr(r.type, "name", str(r.type))
            rows.append(
                {
                    "user": _user(r.user),
                    "type": kind,
                    "nick": r.nick or "",
                    "since": _when(r.since),
                    "known": self.memory.get(r.user.id) is not None,
                }
            )
        order = {"incoming_request": 0, "friend": 1, "outgoing_request": 2, "blocked": 3}
        rows.sort(key=lambda r: (order.get(r["type"], 9), r["user"]["display"].lower()))
        return rows

    def _relationship(self, uid):
        for r in getattr(self.app.client, "relationships", None) or []:
            if r.user.id == int(uid):
                return r
        return None

    async def friend_action(self, uid, action):
        blocking = self.app.blocking
        if action == "block":
            user = self.app.client.get_user(int(uid)) or await self.app.client.fetch_user(int(uid))
            return await blocking.block(user, "blocked from the dashboard", delay=False)
        if action == "unblock":
            return await blocking.unblock(int(uid))
        r = self._relationship(uid)
        if r is None:
            raise ValueError("no friend or request with them")
        if action == "accept":
            await r.accept()
            return f"accepted {r.user}"
        if action in DONE:
            await r.delete()
            return f"{DONE[action]} {r.user}"
        raise ValueError(f"unknown action {action}")
