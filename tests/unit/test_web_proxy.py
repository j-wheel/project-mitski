import asyncio
import socket
import struct
from types import SimpleNamespace

import aiohttp
import pytest
from aiohttp import web

from mitski.brain.search import WebSearch
from mitski.core import webproxy
from mitski.core.safefetch import Refused, SafeFetcher


async def site():
    async def page(request):
        return web.Response(text="<html><body>hello through the proxy</body></html>", content_type="text/html")

    app = web.Application()
    app.router.add_get("/page", page)
    runner = web.AppRunner(app)
    await runner.setup()
    tcp = web.TCPSite(runner, "127.0.0.1", 0)
    await tcp.start()
    return runner, tcp._server.sockets[0].getsockname()[1]


async def socks5(target_port, seen, refuse=False):
    async def pipe(a, b):
        try:
            while data := await a.read(65536):
                b.write(data)
                await b.drain()
        finally:
            b.close()

    async def handle(reader, writer):
        try:
            head = await reader.readexactly(2)
            await reader.readexactly(head[1])
            if refuse:
                writer.write(b"\x05\xff")
                await writer.drain()
                writer.close()
                return
            writer.write(b"\x05\x00")
            await writer.drain()
            _ver, _cmd, _rsv, kind = await reader.readexactly(4)
            if kind == 3:
                size = (await reader.readexactly(1))[0]
                host = (await reader.readexactly(size)).decode()
            else:
                host = socket.inet_ntoa(await reader.readexactly(4))
            port = struct.unpack(">H", await reader.readexactly(2))[0]
            seen.append((host, port))
            up_r, up_w = await asyncio.open_connection("127.0.0.1", target_port)
            writer.write(b"\x05\x00\x00\x01" + socket.inet_aton("127.0.0.1") + struct.pack(">H", 0))
            await writer.drain()
            await asyncio.gather(pipe(reader, up_w), pipe(up_r, writer))
        except (asyncio.IncompleteReadError, ConnectionError):
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


async def test_links_go_through_the_proxy_and_the_proxy_does_the_dns():
    runner, site_port = await site()
    seen = []
    server, proxy_port = await socks5(site_port, seen)
    fetcher = SafeFetcher(proxy=webproxy.parse(f"socks5://127.0.0.1:{proxy_port}"))
    try:
        got = await fetcher.get("http://grab-test.example/page")
    finally:
        await fetcher.close()
        server.close()
        await runner.cleanup()
    assert "hello through the proxy" in got.text
    assert seen == [("grab-test.example", 80)]


async def test_a_proxy_that_refuses_fails_closed_instead_of_going_direct():
    runner, site_port = await site()
    server, proxy_port = await socks5(site_port, [], refuse=True)
    url = webproxy.parse(f"socks5://127.0.0.1:{proxy_port}")
    fetcher = SafeFetcher(proxy=url)
    try:
        with pytest.raises(Refused):
            await fetcher.get("http://grab-test.example/page")
        async with aiohttp.ClientSession(connector=webproxy.connector(url)) as http:
            with pytest.raises(aiohttp.ClientError):
                async with http.get(f"http://127.0.0.1:{site_port}/page"):
                    pass
    finally:
        await fetcher.close()
        server.close()
        await runner.cleanup()


async def test_a_dead_proxy_fails_closed_too():
    url = webproxy.parse(f"socks5://127.0.0.1:{closed_port()}")
    fetcher = SafeFetcher(proxy=url)
    try:
        with pytest.raises(Refused):
            await fetcher.get("http://grab-test.example/page")
    finally:
        await fetcher.close()


def test_proxy_addresses_are_checked_and_normalised():
    assert webproxy.parse("") == ""
    assert webproxy.parse(" socks5h://u:p@host.net:1080 ") == "socks5://u:p@host.net:1080"
    assert webproxy.parse("http://host.net:8080/") == "http://host.net:8080"
    for bad in ("https://host.net:443", "ftp://host.net:21", "socks5://host.net", "host.net:1080"):
        with pytest.raises(webproxy.ProxyError):
            webproxy.parse(bad)


def test_the_password_never_shows_in_the_log():
    assert webproxy.masked("socks5://me:secret@host.net:1080") == "socks5://me:***@host.net:1080"
    assert webproxy.masked("http://host.net:8080") == "http://host.net:8080"


def test_ddg_resolves_names_at_the_proxy_too():
    assert webproxy.for_ddgs("socks5://u:p@host.net:1080") == "socks5h://u:p@host.net:1080"
    assert webproxy.for_ddgs("http://host.net:8080") == "http://host.net:8080"
    assert webproxy.for_ddgs("") is None


def test_local_servers_are_recognised():
    for url in ("http://127.0.0.1:8888", "http://localhost:8080", "http://192.168.1.20", "http://box.lan"):
        assert webproxy.is_local(url)
    assert not webproxy.is_local("https://searx.example.org")


async def test_the_startup_check_reports_the_exit_ip(monkeypatch):
    web_s, direct_s = object(), object()

    async def fake_ip(http):
        return "203.0.113.7" if http is web_s else "198.51.100.2"

    monkeypatch.setattr(webproxy, "exit_ip", fake_ip)
    assert await webproxy.check(web_s, direct_s, "socks5://h:1") == "203.0.113.7"

    async def broken(http):
        raise aiohttp.ClientConnectionError("down")

    monkeypatch.setattr(webproxy, "exit_ip", broken)
    assert await webproxy.check(web_s, direct_s, "socks5://h:1") is None


def test_search_uses_the_proxy_except_for_a_searxng_on_this_pc():
    direct, proxied = object(), object()
    app = SimpleNamespace(http=direct, web=proxied, web_proxy="socks5://h:1080")
    search = WebSearch.__new__(WebSearch)
    search.app = app
    app.cfg = SimpleNamespace(SEARXNG_URL="http://127.0.0.1:8888")
    assert search._searxng_http is direct
    app.cfg = SimpleNamespace(SEARXNG_URL="https://searx.example.org")
    assert search._searxng_http is proxied
