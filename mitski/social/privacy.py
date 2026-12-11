import asyncio

from mitski.chat import guard
from mitski.config import ConfigError
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import fill, say, wording

log = logs.get("privacy")

FORGOT = wording("chat.privacy_forgot")
REMEMBERING = wording("chat.privacy_remembering")
ALREADY_REMEMBERING = wording("chat.privacy_already")
WHAT = {
    "forgot": wording("chat.privacy_what_forgot"),
    "remembering": wording("chat.privacy_what_remembering"),
    "already": wording("chat.privacy_what_already"),
}
WRITE_SEC = 20
WRITE_TOKENS = 60
LINE_MAX = 200


class PrivacyCommands(Component):
    async def forget_me(self, uid):
        self.cfg.memory_optout.add(uid)
        self.memory.forget(uid)
        self.state.forget_user(uid)
        await self._save()
        log.info("%s used forgetme", uid)
        prefix = self.cfg.COMMAND_PREFIX
        return await self._voiced(
            uid,
            "forgot",
            fill(FORGOT, prefix=prefix),
            f"forgot everything about you, `{prefix}rememberme` undoes it",
        )

    async def remember_me(self, uid):
        known = uid in self.cfg.memory_optout
        self.cfg.memory_optout.discard(uid)
        await self._save()
        log.info("%s used rememberme", uid)
        if known:
            return await self._voiced(uid, "remembering", REMEMBERING, "remembering you again")
        return await self._voiced(uid, "already", ALREADY_REMEMBERING, "nothing changed, you weren't forgotten")

    async def _voiced(self, uid, kind, fallback, facts):
        line = await self._her_line(uid, kind)
        return f"{line}\n-# {facts}" if line else fallback

    async def _her_line(self, uid, kind):
        user = self.app.get_user(uid)
        name = self.messages.call(user) if user is not None else "someone"
        task = say("chat.privacy_task", name=name, what=WHAT[kind])
        try:
            prompt = self.llm.fmt.chat(self.cfg.PERSONA, [["user", task]])
            text = await asyncio.wait_for(self.llm.generate(prompt, n_predict=WRITE_TOKENS), WRITE_SEC)
        except Exception as e:
            log.info("her model couldn't write the %s line (%r), using the plain one", kind, e)
            return ""
        lines = self.app.drafts.tidy(str(text or ""), 0)[:1]
        if not lines or guard.internal(lines[0]):
            return ""
        return cut(lines[0], LINE_MAX)

    async def _save(self):
        try:
            self.cfg.save_list("MEMORY_OPTOUT", sorted(self.cfg.memory_optout))
        except (OSError, ValueError, ConfigError):
            log.warning("couldn't save MEMORY_OPTOUT to the config", exc_info=True)
        await self.memory.flush()
