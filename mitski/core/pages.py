import html
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

try:
    import trafilatura
except ImportError:
    trafilatura = None

TEXT_MAX = 30000
SKIP = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside", "form", "button"}
SKIP |= {"select", "iframe", "object", "embed", "canvas", "dialog", "menu"}
BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "h5", "blockquote", "pre", "td", "th", "dd", "dt", "tr", "br", "div"}
BLOCK |= {"article", "section", "main", "figcaption", "caption", "summary"}
META = ("og:title", "twitter:title", "og:description", "twitter:description", "description", "og:site_name")
LINE_MIN = 25
WORD = re.compile(r"[a-z0-9]{3,}")


@dataclass
class Page:
    url: str
    title: str
    site: str
    description: str
    text: str


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []
        self.meta = {}
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            a = {k: v for k, v in attrs if v}
            key = (a.get("property") or a.get("name") or "").lower()
            if key in META and a.get("content"):
                self.meta.setdefault(key, a["content"])
            return
        if tag == "title":
            self.in_title = True
        elif tag in SKIP:
            self.skip += 1
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def tidy(text):
    lines = (re.sub(r"\s+", " ", ln).strip() for ln in str(text or "").split("\n"))
    return "\n".join(ln for ln in lines if ln)


def _main_text(reader):
    lines = tidy("".join(reader.parts)).split("\n")
    return "\n".join(ln for ln in lines if len(ln) >= LINE_MIN or ln.endswith((".", "!", "?", ":")))


# a page as text: its title, what it says it is, and the readable part (no menus, scripts or footers)
def read(fetched):
    site = (urlsplit(fetched.url).hostname or "").removeprefix("www.")
    if fetched.kind == "text/plain":
        return Page(fetched.url, "", site, "", tidy(fetched.text)[:TEXT_MAX])
    reader = _Reader()
    try:
        reader.feed(fetched.text)
        reader.close()
    except Exception:
        pass
    meta = reader.meta
    title = tidy(meta.get("og:title") or meta.get("twitter:title") or reader.title)
    description = tidy(meta.get("og:description") or meta.get("twitter:description") or meta.get("description"))
    text = ""
    if trafilatura is not None:
        try:
            text = (
                trafilatura.extract(fetched.text, include_comments=False, include_tables=False, favor_precision=True)
                or ""
            )
        except Exception:
            text = ""
    text = tidy(text) or _main_text(reader)
    return Page(
        fetched.url, html.unescape(title), meta.get("og:site_name") or site, html.unescape(description), text[:TEXT_MAX]
    )


def passages(text, size=500):
    out, cur = [], ""
    for para in tidy(text).split("\n"):
        while len(para) > size * 2:
            cut_at = para.rfind(". ", 0, size * 2)
            cut_at = cut_at + 1 if cut_at > size // 2 else size * 2
            out.append((cur + " " + para[:cut_at]).strip())
            cur, para = "", para[cut_at:].strip()
        if len(cur) + len(para) > size and cur:
            out.append(cur.strip())
            cur = ""
        cur += " " + para
    if cur.strip():
        out.append(cur.strip())
    return [p for p in out if len(p) >= 40]


def keyword_rank(query, chunks):
    words = set(WORD.findall(query.lower()))
    scored = []
    for i, c in enumerate(chunks):
        have = set(WORD.findall(c.lower()))
        scored.append((i, len(words & have) / (1 + len(words))))
    return sorted(scored, key=lambda x: -x[1])
