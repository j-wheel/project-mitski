import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver

from mitski.core import logs, webproxy

log = logs.get("fetch")

MAX_BYTES = 1_500_000
IMAGE_MAX_BYTES = 8 * 1024 * 1024
IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}
CONVERT_TYPES = {"image/bmp", "image/tiff", "image/avif", "image/heic"}
IMAGE_EXTS = {
    ".png",
    ".apng",
    ".jpg",
    ".jpeg",
    ".jfif",
    ".pjpeg",
    ".gif",
    ".webp",
    ".avif",
    ".bmp",
    ".tif",
    ".tiff",
    ".heic",
    ".heif",
    ".mp4",
    ".webm",
}
SNIFFED_TYPES = ("application/octet-stream", "binary/octet-stream", "")
FTYP_STILLS = {
    b"avif": "image/avif",
    b"avis": "image/avif",
    b"heic": "image/heic",
    b"heix": "image/heic",
    b"heif": "image/heic",
    b"mif1": "image/heic",
    b"msf1": "image/heic",
}
FTYP_VIDEOS = {
    b"isom",
    b"iso2",
    b"iso4",
    b"iso5",
    b"iso6",
    b"mp41",
    b"mp42",
    b"avc1",
    b"dash",
    b"M4V ",
    b"MSNV",
    b"mmp4",
}
MAX_REDIRECTS = 3
TIMEOUT = aiohttp.ClientTimeout(total=12, sock_connect=5, sock_read=8)
PAGE_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
JSON_TYPES = ("application/json", "text/json")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0"
FILE_EXT = re.compile(
    r"\.(?:exe|msi|msix|msp|appx|appxbundle|bat|cmd|com|scr|pif|cpl|ps1|psm1|psd1|vbs|vbe|js|jse|mjs|wsf|wsh|hta|"
    r"jar|class|apk|aab|xapk|ipa|dmg|pkg|mpkg|deb|rpm|snap|flatpak|appimage|sh|bash|run|bin|elf|so|dll|sys|drv|ocx|"
    r"iso|img|vhd|vhdx|vmdk|zip|rar|7z|tar|gz|tgz|bz2|xz|zst|lz|lzma|cab|arj|ace|lnk|url|reg|inf|scf|chm|torrent|"
    r"py|pyc|pyw|pl|rb|swf|xpi|crx|vsix|docm|xlsm|pptm|dotm|xltm|one|pdf|doc|docx|xls|xlsx|ppt|pptx|rtf|odt|"
    r"svg|mp3|mp4|m4a|wav|flac|ogg|webm|mov|avi|mkv|png|jpe?g|gif|webp|bmp|ico|tiff?|heic|psd|ttf|otf|woff2?)$",
    re.I,
)
MAGIC = (b"MZ", b"\x7fELF", b"PK\x03\x04", b"Rar!", b"7z\xbc\xaf", b"%PDF", b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe")
IP_LOGGERS = re.compile(
    r"(?:^|\.)(?:grabify|iplogger|iplis|ipgrabber|ipgraber|2no|yip|blasze|ezstat|whatstheirip|ps3cfw|bmwforum|"
    r"leancoding|spottyfly|stopify|freegiftcards|quickmessage|fortnight|fortnitechat|joinmy|curiouscat|catsnthings|"
    r"youshouldclick|headshot|gaming-at-my|progaming|yourmy|imageshare|screenshot|gamingfun|shrekis|dateing|"
    r"otherhalf|datingshit|xda-developers|canarytokens|webresolver|grabify-link|iplogger-org|lovebird|trulove|"
    r"bestfriend|myipgrab|ipaddresslogger|linkify|loggrab)\.[a-z.]+$",
    re.I,
)


@dataclass
class Fetched:
    url: str
    kind: str
    text: str


class Refused(Exception):
    def __init__(self, why, unsafe=False):
        super().__init__(why)
        self.unsafe = unsafe


def public_ip(text):
    try:
        ip = ipaddress.ip_address(text.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def media_kind(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM") and len(data) > 26:
        return "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    if data[4:8] == b"ftyp":
        brand = data[8:12]
        return FTYP_STILLS.get(brand) or ("video/mp4" if brand in FTYP_VIDEOS else None)
    if data.startswith(b"\x1aE\xdf\xa3"):
        return "video/webm"
    return None


def unsafe(url, local_ok=False, image=False):
    try:
        parts = urlsplit(url)
    except ValueError:
        return "a broken link"
    host = (parts.hostname or "").lower().rstrip(".")
    local = local_ok and host == "127.0.0.1"
    if parts.scheme not in ("http", "https"):
        return "not a web page"
    if not host or parts.username or parts.password:
        return "a weird link"
    try:
        host.encode("ascii")
    except UnicodeEncodeError:
        return "a lookalike link"
    if host.startswith("xn--") or ".xn--" in host:
        return "a lookalike link"
    if host == "localhost" or host.endswith((".local", ".localhost", ".internal", ".lan", ".home", ".arpa")):
        return "a private address"
    bare = host.strip("[]")
    try:
        ipaddress.ip_address(bare)
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip and not local:
        return "a bare ip address, not a website"
    if not is_ip and re.fullmatch(r"[\d.]+|0x[0-9a-f.x]+", bare):
        return "a weird link"
    try:
        port = parts.port
    except ValueError:
        return "a weird link"
    if port not in (None, 80, 443, 8080, 8443) and not local:
        return "a weird link"
    if IP_LOGGERS.search(host):
        return "an ip logger"
    ext = FILE_EXT.search(parts.path or "")
    if ext and not (image and ext.group(0).lower() in IMAGE_EXTS):
        return "a file download"
    return None


class PublicOnly(AbstractResolver):
    def __init__(self, local_ok=False):
        self.inner = aiohttp.ThreadedResolver()
        self.local_ok = local_ok

    async def resolve(self, host, port=0, family=socket.AF_INET):
        rows = await self.inner.resolve(host, port, family)
        ok = [r for r in rows if public_ip(r["host"]) or (self.local_ok and r["host"] == "127.0.0.1")]
        if not ok:
            raise OSError(f"{host} doesn't point at a public address")
        return ok

    async def close(self):
        await self.inner.close()


class SafeFetcher:
    def __init__(self, local_ok=False, proxy=""):
        self.session = None
        self.local_ok = local_ok
        self.proxy = proxy

    def _connector(self):
        if self.proxy:
            return webproxy.connector(self.proxy, limit=4)
        return aiohttp.TCPConnector(resolver=PublicOnly(self.local_ok), limit=4, ttl_dns_cache=60)

    def _session(self):
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                connector=self._connector(),
                cookie_jar=aiohttp.DummyCookieJar(),
                timeout=TIMEOUT,
                trust_env=False,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,application/json;q=0.5",
                    "Accept-Language": "en;q=0.9",
                },
            )
        return self.session

    async def close(self):
        if self.session is not None and not self.session.closed:
            await self.session.close()

    async def get(self, url, json=False, params=None):
        try:
            return await self._get(url, json, params)
        except Refused as e:
            log.info("didn't open %s: %s", url, e)
            raise
        except (aiohttp.ClientError, TimeoutError, OSError, UnicodeError, ValueError, *webproxy.SOCKS_ERRORS) as e:
            raise Refused(f"couldn't open it ({type(e).__name__})") from e

    async def _get(self, url, json, params):
        wanted = JSON_TYPES if json else PAGE_TYPES
        for _hop in range(MAX_REDIRECTS + 1):
            why = unsafe(url, self.local_ok)
            if why:
                raise Refused(why, unsafe=True)
            async with self._session().get(url, allow_redirects=False, params=params) as r:
                params = None
                if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    url = urljoin(str(r.url), r.headers["Location"])
                    continue
                if r.status != 200:
                    raise Refused(f"the site said {r.status}")
                kind = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if kind not in wanted:
                    raise Refused(f"not a web page ({kind or 'no type'})", unsafe=True)
                disposition = (r.headers.get("Content-Disposition") or "").lower()
                if "attachment" in disposition:
                    raise Refused("a file download", unsafe=True)
                if (r.content_length or 0) > MAX_BYTES:
                    raise Refused("too big")
                body = await self._read(r)
                if body.lstrip()[:8].startswith(MAGIC):
                    raise Refused("a file download", unsafe=True)
                try:
                    text = body.decode(r.charset or "utf-8", errors="replace")
                except LookupError:
                    text = body.decode("utf-8", errors="replace")
                return Fetched(str(r.url), kind, text)
        raise Refused("too many redirects")

    async def _read(self, r, limit=MAX_BYTES):
        chunks, size = [], 0
        async for chunk in r.content.iter_chunked(64 * 1024):
            size += len(chunk)
            if size > limit:
                raise Refused("too big")
            chunks.append(chunk)
        return b"".join(chunks)

    async def get_image(self, url, limit=IMAGE_MAX_BYTES):
        try:
            return await self._get_image(url, limit)
        except Refused as e:
            log.info("didn't fetch the image %s: %s", url, e)
            raise
        except (aiohttp.ClientError, TimeoutError, OSError, UnicodeError, ValueError, *webproxy.SOCKS_ERRORS) as e:
            raise Refused(f"couldn't fetch it ({type(e).__name__})") from e

    async def _get_image(self, url, limit):
        for _hop in range(MAX_REDIRECTS + 1):
            why = unsafe(url, self.local_ok, image=True)
            if why:
                raise Refused(why, unsafe=True)
            accept = {"Accept": "image/*,video/mp4;q=0.8,video/webm;q=0.8"}
            async with self._session().get(url, allow_redirects=False, headers=accept) as r:
                if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    url = urljoin(str(r.url), r.headers["Location"])
                    continue
                if r.status != 200:
                    raise Refused(f"the site said {r.status}")
                said = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if not (said.startswith(("image/", "video/")) or said in SNIFFED_TYPES):
                    raise Refused(f"not an image ({said or 'no type'})", unsafe=True)
                if (r.content_length or 0) > limit:
                    raise Refused("too big")
                data = await self._read(r, limit)
                kind = media_kind(data)
                if kind is None:
                    raise Refused("not really an image", unsafe=True)
                return data, kind
        raise Refused("too many redirects")


async def get_all(fetcher, urls, limit=3, deadline=None):
    async def one(u):
        try:
            return await fetcher.get(u)
        except Refused:
            return None

    tasks = [asyncio.ensure_future(one(u)) for u in urls[:limit]]
    if not tasks:
        return []
    done, pending = await asyncio.wait(tasks, timeout=deadline)
    for t in pending:
        t.cancel()
    return [t.result() if t in done else None for t in tasks]
