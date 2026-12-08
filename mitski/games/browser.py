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


class BrowserMissing(RuntimeError):
    pass


class DiscordBrowser:
    def __init__(self, profile_dir, shots_dir, headless=True):
        self.profile_dir = profile_dir
        self.shots_dir = shots_dir
        self.headless = headless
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
            )
        except Exception as e:
            await self.pw.stop()
            raise BrowserMissing(f"chromium didn't start ({e}). {INSTALL}") from e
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

    async def _click(self, locator, timeout=4):
        try:
            await locator.first.wait_for(state="visible", timeout=timeout * 1000)
            await locator.first.click()
            return True
        except Exception:
            return False

    async def launch(self, app_name):
        page = self.page
        opened = await self._click(page.get_by_role("button", name=LAUNCHERS))
        if not opened:
            opened = await self._click(page.locator('[aria-label*="app" i][role="button"]'))
        await self.shot("launcher")
        if not opened:
            raise RuntimeError("couldn't find the apps button in the chat bar")
        search = page.locator('input[placeholder*="search" i]')
        if await self._click(search, 3):
            await search.first.fill(app_name)
            await asyncio.sleep(1.5)
        await self.shot("searched")
        if not await self._click(page.get_by_text(app_name, exact=True)):
            raise RuntimeError(f"couldn't find {app_name} in the apps list")
        await asyncio.sleep(1.5)
        await self.shot("app-page")
        await self._click(page.get_by_role("button", name=GO_BUTTONS), 6)
        await asyncio.sleep(2)
        await self.shot("launched")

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

    async def frame(self, host="discordsays.com", timeout=45):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            for f in self.page.frames:
                if host in (f.url or ""):
                    return f
            await asyncio.sleep(1)
        await self.shot("no-game-frame")
        raise RuntimeError("the game didn't open (no activity frame)")
