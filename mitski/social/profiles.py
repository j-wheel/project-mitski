import discord

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.social import profile_read

log = logs.get("profiles")

NEW_NAMES_PER_READ = 6


class ProfileReader(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("app_names.json"))
        self.names = None

    def _names(self):
        if self.names is None:
            self.names = {str(k): str(v) for k, v in self.file.load().items()}
        return self.names

    async def _game_names(self, raw):
        names = self._names()
        missing = [i for i in profile_read.game_ids(raw) if i not in names][:NEW_NAMES_PER_READ]
        for app_id in missing:
            try:
                app = await self.app.client.fetch_partial_application(int(app_id))
                names[app_id] = str(getattr(app, "name", "") or "")
            except (discord.HTTPException, ValueError, TypeError, AttributeError) as e:
                log.debug("couldn't look up app %s: %r", app_id, e)
                names[app_id] = ""
        if missing:
            self.file.save(names)
        return names

    async def raw(self, user, guild=None):
        return await self.app.client.http.get_user_profile(
            user.id,
            getattr(guild, "id", None),
            with_mutual_guilds=True,
            with_mutual_friends_count=True,
        )

    async def read(self, user, guild=None):
        raw = await self.raw(user, guild)
        member = guild.get_member(user.id) if guild is not None else None
        seen = member or user
        status = getattr(seen, "status", None)
        status = str(status) if status is not None and str(status) not in ("offline", "invisible") else None
        mine = self.me is not None and user.id == self.me.id
        activities = () if mine else getattr(seen, "activities", None) or ()
        return profile_read.read(raw, await self._game_names(raw), status, activities), raw
