"""Живі дані: відкриває офіційну сторінку в момент запитання і повертає її текст.

Адреси беруться лише з data/knowledge.json, тому бот ходить тільки на перевірені сторінки.
"""
import sys
import urllib.request
from html.parser import HTMLParser

TIMEOUT = 6     # секунд на одну сторінку: користувач у цей час чекає на відповідь
LIMIT = 20000   # скільки символів тексту сторінки передається моделі
SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "svg"}  # меню, шапка, код
BREAK = {"p", "div", "li", "tr", "table", "ul", "ol", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6"}


class _Text(HTMLParser):
    """Збирає видимий текст; рядки таблиць стають рядками тексту, клітинки розділяються «|»."""

    def __init__(self):
        super().__init__()
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skipping += 1
        elif tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skipping = max(0, self.skipping - 1)
        elif tag in BREAK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" | ")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def to_text(html):
    parser = _Text()
    parser.feed(html)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line.strip(" |"))[:LIMIT]


def fetch(url):
    """Текст сторінки або "", якщо сайт недоступний, не встиг відповісти чи це не HTML (наприклад, PDF)."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; KhPI-Assistant)"})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            kind = response.headers.get_content_type()
            if "html" not in kind:
                raise ValueError(f"це не вебсторінка, а {kind}")
            html = response.read(2_000_000).decode(response.headers.get_content_charset() or "utf-8", "replace")
        text = to_text(html)
        print(f"[pages] відкрито {url}: {len(text)} символів", file=sys.stderr)
        return text
    except Exception as error:  # сайт лежить, тайм-аут, помилка сертифіката: відповімо за збереженим витягом
        print(f"[pages] не вдалося відкрити {url} ({error})", file=sys.stderr)
        return ""
