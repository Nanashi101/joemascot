"""Web search for Joe, only when you ask for it. Only your question is sent, never notes, files or chats.

Without a key he searches Wikipedia. With a free key from tavily.com, saved in
~/.config/joemascot/search-key, he searches the whole web.
"""
import concurrent.futures
import html.parser
import ipaddress
import json
import os
import re
import socket
import time
import urllib.parse
import urllib.request

from assistant import words
from cat import config_file

AGENT = "JoeMascot/1.0 (personal desktop assistant)"
RESULTS = 3
BIGGEST = 1_500_000


def public(url):
    """Only ordinary websites: a search result must not reach into this computer or the home network."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
        return bool(found) and all(ipaddress.ip_address(f[4][0].split("%")[0]).is_global for f in found)
    except (OSError, ValueError):
        return False


class Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, reply, code, message, headers, url):
        if not public(url):
            raise OSError("not a public address")
        return super().redirect_request(request, reply, code, message, headers, url)


def get(url, data=None, timeout=8, headers=()):
    if not public(url):
        raise OSError("not a public address")
    request = urllib.request.Request(url, data, {"User-Agent": AGENT, "Accept-Language": "en,fr;q=0.8,ar;q=0.8", **dict(headers)})
    with urllib.request.build_opener(Careful).open(request, timeout=timeout) as reply:
        if not re.match(r"text/|application/(json|xhtml)", reply.headers.get_content_type()):
            raise OSError("not a text page")
        return reply.read(BIGGEST).decode(reply.headers.get_content_charset() or "utf-8", "replace")


def key():
    """The Tavily key, if you saved one."""
    try:
        with open(config_file("search-key"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def everywhere(question, secret):
    """The whole web, through tavily.com: a search service made for programs, with a free key."""
    body = json.dumps({"query": question[:380], "max_results": RESULTS, "search_depth": "basic"}).encode()
    data = json.loads(get("https://api.tavily.com/search", body, 15,
                          {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}))
    return [{"title": r.get("title") or r["url"], "url": r["url"], "text": r.get("content") or ""}
            for r in data["results"] if r["url"].startswith(("http://", "https://"))]


ASKING = set("""what when where which who whom whose why how was were are is did does do the a an and or of in on at by for from to with
    it its his her their they there that this some many much old tall long far high current currently please joe tell me about""".split())


def names(question):
    """Names in a question, such as Ibn Battuta or Season of Migration to the North. The first word has a capital anyway."""
    rest = re.sub(r"^\W*[\w']+", "", question)
    found = re.findall(r"(?<![\w])[A-Z][\w'’-]+(?:\s+(?:(?:of|the|to|and|al|de|la|du|ibn|for)\s+){0,2}[A-Z][\w'’-]+)*", rest)
    return sorted(dict.fromkeys(found), key=len, reverse=True)


def titles(site, wanted):
    """The names of the articles that a search finds."""
    query = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": wanted[:280], "format": "json", "srlimit": 8})
    for wait in (1, 0):  # the search is sometimes too busy for a moment
        data = json.loads(get(f"{site}/w/api.php?{query}"))
        if "query" in data:
            break
        time.sleep(wait)
    return [r["title"] for r in data["query"]["search"]]


def wikipedia(question, best, article=""):
    """Free and without a key. The start of each article, and the passages that fit. article: open this one first."""
    language = "ar" if re.search("[\u0600-\u06ff]", question) else "en"
    site = f"https://{language}.wikipedia.org"
    asked = words(question)
    if article:
        chosen = titles(site, article)[:RESULTS - 1]
    else:  # the words that matter find better articles than the whole sentence
        short = " ".join(w for w in re.findall(r"[\w'’-]+", question) if w.lower() not in ASKING) or question
        chosen = sorted(titles(site, short), key=lambda title: -len(asked & words(title)))[:RESULTS]
        for name in names(question)[:1]:
            if name.lower() != short.lower() and not any(name.lower() == t.lower() for t in chosen):
                try:
                    chosen[1:] = (titles(site, name)[:1] + chosen[1:])[:RESULTS - 1]  # what the question starts from
                except (OSError, KeyError, ValueError):
                    pass
    chosen = list(dict.fromkeys(chosen))

    def read(title):
        url = f"{site}/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
        try:
            page = get(url)
        except OSError:
            return None  # the other articles may still do
        parts = [p for p in paragraphs(page) if not re.match(r"[\^↑]|\[?edit", p) and "Retrieved" not in p
                 and "redirects here" not in p and "(disambiguation)" not in p and "redirect here" not in p]
        first = title == chosen[0]  # the best match gets the most room, and its start has the main facts
        long = [p for p in parts if len(p) > 120]
        start = "\n".join(long[:4])[:2100 if first else 250]
        rest = [p for p in parts if p not in long[:4 if first else 1]]
        return {"title": title, "url": url, "text": start + "\n" + best(rest, question, 350 if first else 150)}

    with concurrent.futures.ThreadPoolExecutor(RESULTS) as pool:
        return [found for found in pool.map(read, chosen) if found]


class Paragraphs(html.parser.HTMLParser):
    SKIP, BLOCK = {"script", "style", "nav", "footer", "noscript", "form", "svg"}, {"p", "li", "td", "h1", "h2", "h3", "div", "tr"}

    def __init__(self):
        super().__init__()
        self.skipping, self.now, self.found = 0, [], []

    def end(self):
        text = " ".join("".join(self.now).split())
        if len(text) > 50:
            self.found.append(text)
        self.now = []

    def handle_starttag(self, tag, attrs):
        self.skipping += tag in self.SKIP
        if tag in self.BLOCK:
            self.end()

    def handle_endtag(self, tag):
        self.skipping = max(0, self.skipping - (tag in self.SKIP))
        if tag in self.BLOCK:
            self.end()

    def handle_data(self, data):
        if not self.skipping:
            self.now.append(data)


def paragraphs(page):
    reader = Paragraphs()
    reader.feed(page)
    reader.end()
    return reader.found


def engine():
    """Which one to use: "tavily" or "wikipedia". Tavily needs a key."""
    try:
        with open(config_file("search-engine"), encoding="utf-8") as f:
            chosen = f.read().strip()
    except OSError:
        chosen = ""
    return "tavily" if key() and chosen != "wikipedia" else "wikipedia"


def switch(name=None):
    """Use this engine from now on, or the other one. Returns what to tell the user."""
    name = name or ("wikipedia" if engine() == "tavily" else "tavily")
    if name == "tavily" and not key():
        return "Tavily needs a key first. AI.md explains how to add one."
    path = config_file("search-engine")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(name)
    return f"Web search now uses {name.capitalize()}."


def search(question, best, use=None, article=""):
    """Results with text. best(paragraphs, question, room) picks passages. Raises if it can't be reached."""
    if (use or engine()) == "tavily":
        return everywhere(f"{article}: {question}" if article else question, key())
    return wikipedia(question, best, article)
