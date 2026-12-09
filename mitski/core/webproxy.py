import importlib.util
import ipaddress
from urllib.parse import urlsplit, urlunsplit

import aiohttp

from mitski.core import logs

log = logs.get("proxy")


def socks_errors():
    found = []
    for module in ("aiohttp_socks", "python_socks"):
        try:
            lib = __import__(module)
        except ImportError:
            continue
        found += [
            getattr(lib, n) for n in ("ProxyError", "ProxyTimeoutError", "ProxyConnectionError") if hasattr(lib, n)
        ]
    return tuple(found) or (OSError,)


SOCKS_ERRORS = socks_errors()

SCHEMES = {"socks5": "socks5", "socks5h": "socks5", "socks4": "socks4", "socks4a": "socks4", "http": "http"}
IP_CHECK = "https://api.ipify.org?format=json"
CHECK_TIMEOUT = aiohttp.ClientTimeout(total=20)
LOCAL_NAMES = ("localhost", ".local", ".localhost", ".internal", ".lan", ".home")


class ProxyError(ValueError):
    pass


def parse(url):
    url = str(url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as e:
        raise ProxyError(f"WEB_PROXY {masked(url)!r} isn't a proxy address ({e})") from e
    scheme = parts.scheme.lower()
    if scheme == "https":
        raise ProxyError("WEB_PROXY: https:// proxies aren't supported, use the http:// or socks5:// address instead")
    if scheme not in SCHEMES:
        raise ProxyError(
            f"WEB_PROXY {masked(url)!r}: start it with socks5://, socks4:// or http:// "
            "(like socks5://user:pass@host:1080)"
        )
    if not parts.hostname or port is None:
        raise ProxyError(f"WEB_PROXY {masked(url)!r} needs a host and a port, like socks5://host:1080")
    return urlunsplit((SCHEMES[scheme], parts.netloc, "", "", ""))


def ready(url):
    url = parse(url)
    if url and importlib.util.find_spec("aiohttp_socks") is None:
        raise ProxyError("WEB_PROXY is set but aiohttp-socks isn't installed: pip install aiohttp-socks")
    return url


def masked(url):
    try:
        parts = urlsplit(str(url))
    except ValueError:
        return "(unreadable)"
    if parts.password is None:
        return str(url)
    user = parts.username or ""
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    return urlunsplit((parts.scheme, f"{user}:***@{host}{port}", parts.path, "", ""))


def connector(url, **kwargs):
    if not url:
        return aiohttp.TCPConnector(**kwargs)
    try:
        from aiohttp_socks import ProxyConnector
    except ImportError as e:
        raise ProxyError("WEB_PROXY is set but aiohttp-socks isn't installed: pip install aiohttp-socks") from e

    class Connector(ProxyConnector):
        async def _wrap_create_connection(self, *args, **kw):
            try:
                return await super()._wrap_create_connection(*args, **kw)
            except SOCKS_ERRORS as e:
                raise aiohttp.ClientConnectionError(f"the proxy refused the connection: {e}") from e

    return Connector.from_url(url, rdns=True, **kwargs)


def for_ddgs(url):
    if not url:
        return None
    scheme, rest = url.split("://", 1)
    return f"socks5h://{rest}" if scheme == "socks5" else f"{scheme}://{rest}"


def is_local(url):
    try:
        host = (urlsplit(str(url)).hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    if host == "localhost" or host.endswith(LOCAL_NAMES):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


async def exit_ip(http):
    async with http.get(IP_CHECK, timeout=CHECK_TIMEOUT) as r:
        r.raise_for_status()
        return str((await r.json(content_type=None)).get("ip") or "")


async def check(web, direct, url):
    try:
        through = await exit_ip(web)
    except Exception as e:
        log.error(
            "WEB_PROXY %s isn't working (%s): her searches, links, gifs and images fail until it does, "
            "nothing goes around it",
            masked(url),
            type(e).__name__,
        )
        return None
    try:
        own = await exit_ip(direct)
    except Exception:
        own = ""
    if own and own == through:
        log.error("WEB_PROXY %s goes out from your own ip (%s), it isn't hiding anything", masked(url), own)
    else:
        log.info("her web traffic goes out through %s (%s), not your ip", through, masked(url))
    return through
