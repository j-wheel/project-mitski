import asyncio
import re
import time

from mitski.core import logs

log = logs.get("browser")

INSTALL = "pip install playwright, then: python -m playwright install chromium"
LOGIN_JS = """(token) => {
  const box = document.body.appendChild(document.createElement("iframe"));
  box.contentWindow.localStorage.token = `"${token}"`;
}"""
SIGNED_IN = '[data-list-id="guildsnav"], nav[aria-label*="Servers" i]'
CHAT_BOX = '[role="textbox"][data-slate-editor="true"], [class*="channelTextArea"]'
LAUNCHERS = re.compile(r"^(?:apps|app launcher|open apps|start an activity|activities|use apps)$", re.I)
GO_BUTTONS = re.compile(r"^(?:launch|play|play now|start|open|join|join activity|play wordle)$", re.I)
AUTHORIZE = re.compile(r"^\s*(?:authori[sz]e|allow)\s*$", re.I)
CONSENT = re.compile(r"keep scrolling|authori[sz]e|^\s*allow\s*$", re.I)
ASKING = "wants to access your Discord account"
LAUNCH_FAILED = re.compile(r"failed to launch activity|(?:can'?t|cannot|unable to) launch (?:this )?activit", re.I)
NO_PERMISSION = re.compile(r"permission|not allowed|cannot launch activities in this channel", re.I)
NOT_INSTALLED = re.compile(r"executable doesn'?t exist|playwright install", re.I)
GAME_HOST = "discordsays.com"
LAUNCH_CLICKS = 3
IN_CHAT_JS = """e => !!e.closest('[data-list-id^="chat-messages"], [id^="chat-messages"], [id^="message-"]')"""
NEAR_SEARCH_JS = """([input, name]) => {
  const same = e => (e.textContent || '').trim().toLowerCase() === name.toLowerCase();
  const seen = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  for (let p = input.parentElement; p && p !== document.body; p = p.parentElement) {
    const hits = [...p.querySelectorAll('*')].filter(e => !e.children.length && same(e) && seen(e));
    if (hits.length) return hits[0];
  }
  return null;
}"""


class BrowserMissing(RuntimeError):
    pass


class LaunchRefused(RuntimeError):
    pass


class DiscordBrowser:
    def __init__(self, profile_dir, shots_dir, headless=True, timezone=None):
        self.profile_dir = profile_dir
        self.shots_dir = shots_dir
        self.headless = headless
        self.timezone = timezone
        self.pw = self.ctx = self.page = None
        self.count = 0

    async def __aenter__(self):
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise BrowserMissing(f"playwright isn't installed ({INSTALL})") from e
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self.pw = await async_playwright().start()
        try:
            self.ctx = await self.pw.chromium.launch_persistent_context(
                str(self.profile_dir),
                headless=self.headless,
                viewport={"width": 1366, "height": 900},
                args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"],
                **({"timezone_id": self.timezone} if self.timezone else {}),
            )
        except Exception as e:
            await self.pw.stop()
            if NOT_INSTALLED.search(str(e)):
                raise BrowserMissing(f"chromium isn't installed. {INSTALL}") from e
            raise RuntimeError(f"chromium didn't start: {str(e).splitlines()[0][:160]}") from e
        self.page = self.ctx.pages[0] if self.ctx.pages else await self.ctx.new_page()
        return self

    async def __aexit__(self, *exc):
        try:
            if self.ctx is not None:
                await self.ctx.close()
        finally:
            if self.pw is not None:
                await self.pw.stop()

    async def shot(self, name, frame=None):
        self.count += 1
        path = self.shots_dir / f"{self.count:02d}-{name}.png"
        try:
            await self.page.screenshot(path=str(path))
            if frame is not None:
                html = await frame.content()
                (self.shots_dir / f"{self.count:02d}-{name}.html").write_text(html, encoding="utf-8")
        except Exception as e:
            log.debug("couldn't save %s: %r", path.name, e)
        return path

    async def signed_in(self, timeout=15):
        try:
            await self.page.wait_for_selector(SIGNED_IN, timeout=timeout * 1000)
            return True
        except Exception:
            return False

    async def login(self, token):
        await self.page.goto("https://discord.com/app", wait_until="domcontentloaded")
        if await self.signed_in():
            return
        log.info("logging her into discord in the browser")
        await self.page.goto("https://discord.com/login", wait_until="domcontentloaded")
        await self.page.evaluate(LOGIN_JS, token)
        await asyncio.sleep(1.5)
        await self.page.goto("https://discord.com/app", wait_until="domcontentloaded")
        if not await self.signed_in(45):
            await self.shot("login-failed")
            raise RuntimeError("couldn't log her into discord in the browser (it may want a captcha or a new login)")

    async def open_channel(self, guild_id, channel_id):
        await self.page.goto(f"https://discord.com/channels/{guild_id}/{channel_id}", wait_until="domcontentloaded")
        await self.page.wait_for_selector(CHAT_BOX, timeout=40000)
        await asyncio.sleep(2)
        await self.dismiss()

    async def dismiss(self):
        for _ in range(2):
            await self.page.keyboard.press("Escape")
            await asyncio.sleep(0.3)

    async def _outside_chat(self, locator, timeout=4):
        until = time.monotonic() + timeout
        while True:
            for i in reversed(range(await locator.count())):
                found = locator.nth(i)
                try:
                    if await found.is_visible() and not await found.evaluate(IN_CHAT_JS):
                        return found
                except Exception:
                    continue
            if time.monotonic() >= until:
                return None
            await asyncio.sleep(0.3)

    async def _go_button(self, timeout=6):
        until = time.monotonic() + timeout
        buttons = self.page.get_by_role("button", name=GO_BUTTONS)
        while True:
            for i in reversed(range(await buttons.count())):
                found = buttons.nth(i)
                try:
                    if not await found.is_visible() or await found.evaluate(IN_CHAT_JS):
                        continue
                    if GO_BUTTONS.match((await found.inner_text()).strip()):
                        return found
                except Exception:
                    continue
            if time.monotonic() >= until:
                return None
            await asyncio.sleep(0.3)

    async def _pick_app(self, search, app_name):
        if search is not None:
            until = time.monotonic() + 8
            while time.monotonic() < until:
                try:
                    handle = await self.page.evaluate_handle(NEAR_SEARCH_JS, [await search.element_handle(), app_name])
                    element = handle.as_element()
                    if element is not None:
                        await element.click(timeout=4000)
                        return True
                except Exception as e:
                    log.debug("couldn't pick %s from the list yet: %r", app_name, e)
                await asyncio.sleep(0.4)
        found = await self._outside_chat(self.page.get_by_text(app_name, exact=True))
        if found is None:
            return False
        await found.click(timeout=4000)
        return True

    async def launch(self, app_name):
        page = self.page
        button = await self._outside_chat(page.get_by_role("button", name=LAUNCHERS))
        if button is None:
            button = await self._outside_chat(page.locator('[aria-label*="app" i][role="button"]'), 2)
        if button is None:
            await self.shot("no-launcher")
            raise RuntimeError("couldn't find the apps button in the chat bar")
        await button.click(timeout=5000)
        await self.shot("launcher")
        search = await self._outside_chat(page.locator('input[placeholder*="search" i]'), 4)
        if search is not None:
            await search.fill(app_name)
            await asyncio.sleep(1.5)
        await self.shot("searched")
        if not await self._pick_app(search, app_name):
            raise RuntimeError(f"couldn't find {app_name} in the apps list")
        await asyncio.sleep(1.5)
        await self.shot("app-page")
        for _ in range(LAUNCH_CLICKS):
            go = await self._go_button()
            if go is not None:
                try:
                    await go.click(timeout=5000)
                except Exception as e:
                    log.debug("the launch button didn't take the click: %r", e)
            if await self._opening():
                break
            log.info("%s didn't open yet, pressing play again", app_name)
        await self.shot("launched")

    async def _opening(self, timeout=12):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            await self.check_launch()
            if self.game_frames():
                return True
            await asyncio.sleep(0.5)
        return False

    async def check_launch(self):
        failed = self.page.get_by_text(LAUNCH_FAILED)
        try:
            shown = bool(await failed.count()) and await failed.first.is_visible()
        except Exception:
            shown = False
        if shown:
            text = ""
            try:
                text = await self.page.locator('[role="dialog"]').last.inner_text(timeout=2000)
            except Exception:
                log.debug("couldn't read why the launch failed", exc_info=True)
            await self.shot("launch-failed")
            await self.dismiss()
            why = re.sub(r"\s+", " ", text or "discord couldn't launch the activity").strip()[:160]
            raise (LaunchRefused if NO_PERMISSION.search(why) else RuntimeError)(f"discord said: {why}")
        asked = self.page.get_by_text(ASKING, exact=False)
        try:
            waiting = bool(await asked.count()) and await asked.first.is_visible()
        except Exception:
            waiting = False
        if waiting:
            await self.authorize(timeout=3)

    def game_frames(self, host=GAME_HOST):
        return [f for f in self.page.frames if host in (f.url or "") and not f.is_detached()]

    async def authorize(self, timeout=20):
        page = self.page
        until = time.monotonic() + timeout
        asked = page.get_by_text(ASKING, exact=False)
        while time.monotonic() < until:
            try:
                if await asked.count() and await asked.first.is_visible():
                    break
            except Exception:
                pass
            await asyncio.sleep(1)
        else:
            return False
        await self.shot("authorize")
        button = page.get_by_role("button", name=CONSENT)
        for _ in range(12):
            try:
                await button.first.wait_for(state="visible", timeout=3000)
                label = (await button.first.inner_text()).strip()
                await button.first.click()
            except Exception:
                return False
            await asyncio.sleep(0.8)
            if AUTHORIZE.match(label):
                log.info("authorized the activity on her account")
                await asyncio.sleep(3)
                await self.shot("authorized")
                return True
        return False
