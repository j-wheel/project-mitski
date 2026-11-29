from mitski.core import pages
from mitski.core.safefetch import Fetched, public_ip, unsafe
from mitski.media.links import urls_in
from mitski.media.music import song_from_page_title, song_from_youtube


def test_normal_pages_are_fine():
    for url in (
        "https://en.wikipedia.org/wiki/Mitski",
        "https://www.reddit.com/r/Music/comments/abc/some_thread/",
        "http://example.com/forum/showthread.php?t=5",
        "https://store.steampowered.com/app/730/",
    ):
        assert unsafe(url) is None, url


def test_downloads_and_files_are_never_opened():
    for url in (
        "https://example.com/setup.exe",
        "https://example.com/free-nitro.EXE",
        "https://example.com/cheat.zip",
        "https://example.com/a/b/tool.msi?x=1",
        "https://example.com/script.ps1",
        "https://example.com/app.apk",
        "https://example.com/invoice.pdf",
        "https://example.com/run.bat",
        "https://example.com/mod.jar",
        "https://example.com/disk.iso",
        "https://example.com/doc.docm",
    ):
        assert unsafe(url) == "a file download", url


def test_ip_loggers_lookalikes_and_private_places_are_never_opened():
    assert unsafe("https://grabify.link/ABC123") == "an ip logger"
    assert unsafe("https://iplogger.org/2abc") == "an ip logger"
    assert unsafe("https://xn--dscord-yva.com/gift") == "a lookalike link"
    assert unsafe("https://dіscord.com/gift") == "a lookalike link"
    for url in ("http://127.0.0.1:5111/props", "http://192.168.1.1/", "http://[::1]/", "http://10.0.0.2/admin"):
        assert unsafe(url) == "a bare ip address, not a website", url
    assert unsafe("http://8.8.8.8/") == "a bare ip address, not a website"
    assert unsafe("http://localhost:5111/") == "a private address"
    assert unsafe("http://router.local/") == "a private address"
    assert unsafe("http://2130706433/") == "a weird link"
    assert unsafe("http://user:pass@example.com/") == "a weird link"
    assert unsafe("https://example.com:22/") == "a weird link"
    assert unsafe("file:///C:/Windows/system32") == "not a web page"
    assert unsafe("javascript:alert(1)") == "not a web page"
    assert unsafe("ftp://example.com/x") == "not a web page"


def test_the_test_switch_only_lets_this_machine_through():
    assert unsafe("http://127.0.0.1:61234/page", local_ok=True) is None
    assert unsafe("http://127.0.0.1:61234/setup.exe", local_ok=True) == "a file download"
    assert unsafe("http://192.168.1.1/", local_ok=True) == "a bare ip address, not a website"


def test_only_global_addresses_count_as_public():
    assert public_ip("93.184.216.34")
    for ip in ("127.0.0.1", "10.1.2.3", "192.168.0.5", "172.16.0.1", "169.254.1.1", "100.64.0.1", "::1", "fe80::1"):
        assert not public_ip(ip), ip
    assert not public_ip("::ffff:127.0.0.1")
    assert not public_ip("not an ip")


def test_links_are_pulled_out_of_messages_without_trailing_punctuation():
    text = "look at this https://example.com/a?b=1). and (https://site.org/x!"
    assert urls_in(text) == ["https://example.com/a?b=1", "https://site.org/x"]


PAGE = """<html><head><title>Ignored title</title>
<meta property="og:title" content="Cats are great">
<meta name="description" content="A page all about cats.">
<script>alert('no')</script><style>body{}</style></head>
<body><nav>Home About Contact Login Sign up</nav>
<p>Cats sleep for around sixteen hours a day, which is more than most animals do.</p>
<p>They also purr when they are happy, and sometimes when they are hurt or stressed.</p>
<footer>Copyright cats inc, all rights reserved forever and ever</footer></body></html>"""


def test_a_page_is_read_as_its_text_without_scripts_or_menus():
    page = pages.read(Fetched("https://www.cats.example/facts", "text/html", PAGE))
    assert page.title == "Cats are great" and page.description == "A page all about cats."
    assert page.site == "cats.example"
    assert "sixteen hours" in page.text and "purr" in page.text
    if pages.trafilatura is None:
        assert "alert" not in page.text and "Home About" not in page.text and "Copyright" not in page.text


def test_pages_are_cut_into_passages_and_ranked_by_words():
    text = "\n".join(f"paragraph {i} about " + ("dogs " if i == 3 else "weather ") * 20 for i in range(6))
    chunks = pages.passages(text, size=200)
    assert len(chunks) >= 3 and all(len(c) <= 420 for c in chunks)
    best = pages.keyword_rank("how do dogs sleep", chunks)[0][0]
    assert "dogs" in chunks[best]


def test_songs_are_read_from_page_titles_and_youtube_videos():
    assert song_from_page_title("Washing Machine Heart - song and lyrics by Mitski | Spotify") == (
        "Mitski",
        "Washing Machine Heart",
    )
    assert song_from_page_title("Nobody by Mitski on Apple Music") == ("Mitski", "Nobody")
    assert song_from_page_title("Some random page") is None
    assert song_from_youtube("Mitski - Nobody (Official Video)", "Mitski") == ("Mitski", "Nobody")
    assert song_from_youtube("Nobody", "Mitski - Topic") == ("Mitski", "Nobody")
    assert song_from_youtube("Laufey - From The Start", "LaufeyVEVO") == ("Laufey", "From The Start")
    assert song_from_youtube("cs2 - best clutches 2026", "somegamer") is None
