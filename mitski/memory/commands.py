import re

from mitski.core import logs
from mitski.core.text import cut
from mitski.memory.heuristics import IDS, norm_slot
from mitski.memory.schema import SLOTS

log = logs.get("memory")


class CommandsMixin:
    async def command(self, channel, cmd, args):
        p = self.app.cfg.COMMAND_PREFIX
        reply = (
            f"usage: `{p}mem <who>` · `{p}mem <server id>` · `{p}mem self` · `{p}mem update <who|server id>` · "
            f"`{p}mem reflect <who>` · "
            f"`{p}mem raw <who>` · `{p}mem search <who> <what>` · "
            f"`{p}forget <who> <F3|E2|T1|S3|age|real_name|portrait|jokes|all>` · "
            f"`{p}note <who> [cat] <fact>` · `{p}set <who> <field> <value>`"
        )
        changes = []
        servers = self.app.servers
        study = servers.lookup(args[1]) if len(args) >= 2 and args[0].lower() == "update" else None
        server = servers.lookup(args[0]) if args else None
        if cmd == "mem" and study is not None:
            reply = await self._study_now(channel, study)
        elif server is not None and cmd == "mem":
            reply = servers.describe(server)
        elif server is not None and cmd == "forget" and len(args) > 1:
            reply = "\n".join(servers.forget(server, " ".join(args[1:]))) or "nothing to forget there"
        elif cmd == "mem" and len(args) >= 3 and args[0].lower() == "search":
            uid, d = self.find_person(args[1])
            if d is None:
                reply = f"no one called `{args[1]}`"
            else:
                hits = await self.search(d, " ".join(args[2:]), 6)
                call = self.call_name(d) or d["name"]
                reply = f"**{d['name']}** · {self.embed.status()}\n" + (
                    "\n".join(f"- {kind}: {self._line(d, kind, obj, call)}" for kind, obj in hits) or "nothing fits"
                )
        elif cmd == "mem" and len(args) >= 2 and args[0].lower() == "reflect":
            uid, d = self.find_person(" ".join(args[1:]))
            if d is None:
                reply = f"don't know anyone called `{' '.join(args[1:])}`"
            else:
                changes = await self.reflect(d, d["name"])
                reply = "\n".join(changes) or "no changes"
        elif cmd == "mem" and len(args) >= 2 and args[0].lower() in ("update", "raw"):
            uid, d = self.find_person(" ".join(args[1:]))
            if d is None:
                reply = f"don't know anyone called `{' '.join(args[1:])}`"
            elif args[0].lower() == "raw":
                raw = self.last_raw.get(int(uid))
                reply = (
                    f"last notes output for {d['name']}:\n```\n{cut(raw, 1800)}\n```"
                    if raw
                    else f"no update for {d['name']} since start"
                )
            else:
                user, channel = self.last_user.get(int(uid)), self.last_channel.get(int(uid))
                if user is None or channel is None:
                    reply = f"{d['name']} hasn't talked since start, no chat to read"
                else:
                    self.running.add(user.id)
                    await self.update(user, channel)
                    reply = self.describe(self.get(uid))
        elif args and args[0].lower() == "self":
            if cmd == "mem":
                reply = "**about herself**\n" + (
                    "\n".join(f"`S{f['id']}` [{f['cat']}] {f['text']}" for f in self.own["facts"]) or "nothing yet"
                )
            elif cmd == "forget" and len(args) > 1:
                for _p, i in IDS.findall(" ".join(args[1:])):
                    self._forget_fact(self.own, int(i), changes, "S", "by hand")
                reply = "\n".join(changes) or "no such S number"
            elif cmd == "note" and len(args) > 1:
                cat = args[1].strip("[]") if args[1].startswith("[") else "other"
                fact = " ".join(args[2:] if args[1].startswith("[") else args[1:])
                self._add_fact(self.own, fact, cat, "said", None, changes, "S")
                reply = "\n".join(changes) or "already known"
        elif args:
            uid, d = self.find_person(args[0])
            if d is None:
                reply = f"no one called `{args[0]}`"
            elif cmd == "mem":
                reply = self.describe(d)
            elif cmd == "forget" and len(args) > 1:
                what = args[1].lower()
                if what == "all":
                    del self.people[uid]
                    changes.append(f"forgot everything about {d['name']}")
                elif norm_slot(what) and norm_slot(what) in d["slots"]:
                    changes.append(f"- {norm_slot(what)}: {self._slot_value(d, norm_slot(what))}")
                    del d["slots"][norm_slot(what)]
                elif what in ("bond", "portrait", "talk_style", "history", "jokes", "avoid", "shared"):
                    d.pop(what, None)
                    changes.append(f"- {what}")
                else:
                    rest = " ".join(args[1:])
                    for _p, i in IDS.findall(rest):
                        self._forget_fact(d, int(i), changes, "F", "by hand")
                    for kind, key in (("E", "episodes"), ("T", "threads")):
                        for i in re.findall(kind + r"\s*(\d+)", rest, re.I):
                            hit = next((x for x in d.get(key, []) if x["id"] == int(i)), None)
                            if hit is not None:
                                d[key].remove(hit)
                                changes.append(f"- {kind}{i} {hit.get('summary') or hit.get('text')}")
                reply = "\n".join(changes) or "nothing to forget"
            elif cmd == "note" and len(args) > 1:
                rest = args[1:]
                cat = rest[0].strip("[]") if rest[0].startswith("[") else "other"
                fact = " ".join(rest[1:] if rest[0].startswith("[") else rest)
                self._add_fact(d, fact, cat, "said", None, changes, "F", self._names_of(d))
                reply = "\n".join(changes) or "already known"
            elif cmd == "set" and len(args) > 2 and args[1].lower() in ("rel", "pinned"):
                value = " ".join(args[2:]).strip()
                if value == "-":
                    d.pop(args[1].lower(), None)
                    changes.append(f"- {args[1].lower()}")
                else:
                    d[args[1].lower()] = value[:600]
                    changes.append(f"+ {args[1].lower()}: {value[:600]}")
                reply = "\n".join(changes)
            elif cmd == "set" and len(args) > 2:
                key = norm_slot(args[1])
                if key:
                    self._set_slot(d, key, " ".join(args[2:]), "her" if key == "her_nick" else "said", changes)
                    reply = "\n".join(changes) or "unchanged"
                else:
                    reply = f"fields: {', '.join(list(SLOTS) + ['her_nick', 'rel', 'pinned'])}"
        if changes:
            self.dirty = True
        await self.app.admin.reply(channel, reply[:5700])

    async def _study_now(self, channel, gid):
        servers = self.app.servers
        guild = self.app.messages.guild(gid)
        if guild is None:
            return "not in that server"
        if gid in servers.studying:
            return f"already looking around {guild.name}"
        servers.studying.add(gid)
        await self.app.admin.reply(channel, f"looking around {guild.name}...")
        await servers.study(guild)
        return servers.describe(gid)
