from __future__ import annotations

import html
import math
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import bleach
import markdown

from .store import MAX_ARTICLES, ROOT, validate_articles

OUTPUT = ROOT / "_site"
SITE_NAME = "DevJournal"
WORDS_PER_MINUTE = 220
FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='8' fill='%2347745e'/%3E"
    "%3Ctext x='16' y='22' font-family='Georgia,serif' font-size='18' "
    "text-anchor='middle' fill='%23fff'%3ED%3C/text%3E%3C/svg%3E"
)
ALLOWED_TAGS = set(bleach.sanitizer.ALLOWED_TAGS) | {
    "p", "pre", "code", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "br",
    "blockquote", "ul", "ol", "li", "table", "thead", "tbody",
    "tr", "th", "td", "img", "del", "sup", "sub", "input", "span", "div",
}
HEADING_ATTRS = ["id"]
ALLOWED_ATTRIBUTES = {
    **bleach.sanitizer.ALLOWED_ATTRIBUTES,
    "a": ["href", "title"],
    "img": ["src", "alt", "title", "width", "height", "loading"],
    "code": ["class"],
    "input": ["type", "checked", "disabled"],
    "th": ["align"],
    "td": ["align"],
    **{f"h{n}": HEADING_ATTRS for n in range(1, 7)},
}


def render_markdown(source: str) -> str:
    raw = markdown.markdown(
        source,
        extensions=["extra", "sane_lists", "toc", "fenced_code"],
        output_format="html5",
    )
    raw = raw.replace("<img ", '<img loading="lazy" ')
    return bleach.clean(
        raw,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols={"http", "https", "mailto"},
        strip=True,
    )


def parse_date(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def display_date(value: str) -> str:
    """'2026-12-07T13:29:16+00:00' -> 'December 7, 2026'."""
    parsed = parse_date(value)
    if parsed is None:
        return value[:10]
    return f"{parsed:%B} {parsed.day}, {parsed.year}"


def date_tag(value: str) -> str:
    if not value:
        return ""
    return f'<time datetime="{html.escape(value, quote=True)}">{html.escape(display_date(value))}</time>'


def reading_minutes(markdown_source: str) -> int:
    words = len(re.findall(r"\w+", markdown_source))
    return max(1, math.ceil(words / WORDS_PER_MINUTE))


def published(article: dict) -> str:
    return article.get("published_at") or article.get("created_at", "")


def page(title: str, description: str, body: str, prefix: str = "./", og_type: str = "website") -> str:
    year = datetime.now(timezone.utc).year
    full_title = SITE_NAME if title == SITE_NAME else f"{title} · {SITE_NAME}"
    t = html.escape(full_title, quote=True)
    d = html.escape(description, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{d}">
<meta name="color-scheme" content="light dark">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:type" content="{og_type}">
<meta name="twitter:card" content="summary">
<title>{t}</title>
<link rel="icon" href="{FAVICON}">
<link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="header"><a class="brand" href="{prefix}index.html">{SITE_NAME}<span>.</span></a><span class="header-note">A personal publication</span></header>
<main class="container" id="main">{body}</main>
<footer class="footer">© {year} {SITE_NAME} · A small, static publication.</footer>
</body></html>
"""


def article_meta(article: dict) -> str:
    parts = [date_tag(published(article)), f"{reading_minutes(article['content'])} min read"]
    return '<p class="eyebrow meta">' + '<span aria-hidden="true"> · </span>'.join(p for p in parts if p) + "</p>"

_FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")
_H1_RE = re.compile(r"^#\s+(.+?)\s*#*\s*$")


def split_chapters(source: str) -> list[dict]:
    """Split on top-level '# ' headings, ignoring fenced code.
    Returns [] unless there are at least two chapters (normal articles are untouched)."""
    chapters: list[dict] = []
    preamble: list[str] = []
    current: dict | None = None
    fence: str | None = None
    for line in source.split("\n"):
        m = _FENCE_RE.match(line)
        if m:
            fence = m.group(1) if fence is None else (None if m.group(1) == fence else fence)
        h = None if fence else _H1_RE.match(line)
        if h:
            current = {"title": h.group(1).strip(), "lines": []}
            chapters.append(current)
        elif current is None:
            preamble.append(line)
        else:
            current["lines"].append(line)
    if len(chapters) < 2:
        return []
    result = []
    intro = "\n".join(preamble).strip()
    if intro:
        result.append({"title": "Introduction", "content": intro})
    result += [{"title": c["title"], "content": "\n".join(c["lines"]).strip()} for c in chapters]
    return result


def render_toc(chapters: list[dict]) -> str:
    items = "".join(
        f'<li><a href="./chapter-{i}/index.html">{html.escape(c["title"])}</a>'
        f'<small> · {reading_minutes(c["content"])} min</small></li>'
        for i, c in enumerate(chapters, 1)
    )
    return f'<nav class="toc" aria-label="Chapters"><h2>Contents</h2><ul>{items}</ul></nav>'


def write_chapter_pages(article: dict, chapters: list[dict], out_dir: Path) -> None:
    total = len(chapters)
    for i, ch in enumerate(chapters, 1):
        nav = []
        if i > 1:
            nav.append(
                f'<a class="prev" href="../chapter-{i - 1}/index.html">'
                f'<small>← Previous</small>{html.escape(chapters[i - 2]["title"])}</a>'
            )
        if i < total:
            nav.append(
                f'<a class="next" href="../chapter-{i + 1}/index.html">'
                f'<small>Next →</small>{html.escape(chapters[i]["title"])}</a>'
            )
        nav_html = f'<nav class="post-nav" aria-label="Chapters">{"".join(nav)}</nav>' if nav else ""
        body = (
            f'<a class="back" href="../index.html">← {html.escape(article["title"])}</a>'
            f'<article class="article"><p class="eyebrow meta">{i} of {total} · {reading_minutes(ch["content"])} min read</p>'
            f'<h1>{html.escape(ch["title"])}</h1>'
            f'<div class="prose">{render_markdown(ch["content"])}</div></article>{nav_html}'
        )
        chapter_dir = out_dir / f"chapter-{i}"
        chapter_dir.mkdir(parents=True, exist_ok=True)
        (chapter_dir / "index.html").write_text(
            page(f'{ch["title"]} · {article["title"]}', article["description"], body, prefix="../../../", og_type="article"),
            encoding="utf-8",
        )

def build_site(articles: list[dict]) -> Path:
    validate_articles(articles)
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    (OUTPUT / "assets").mkdir(parents=True)
    (OUTPUT / "articles").mkdir()
    shutil.copyfile(ROOT / "site-assets" / "style.css", OUTPUT / "assets" / "style.css")

    ordered = sorted(articles, key=published, reverse=True)
    cards = []
    for index, article in enumerate(ordered):
        slug = html.escape(article["slug"], quote=True)
        title = html.escape(article["title"])
        description = html.escape(article["description"])
        cards.append(
            f'<article class="card">{article_meta(article)}'
            f'<h2><a href="./articles/{slug}/index.html">{title}</a></h2>'
            f"<p>{description}</p>"
            f'<a class="read-more" href="./articles/{slug}/index.html" aria-label="Read article: {html.escape(article["title"], quote=True)}">Read article →</a></article>'
        )

        updated = article.get("updated_at", "")
        updated_note = ""
        if updated and updated[:10] != published(article)[:10]:
            updated_note = f'<p class="updated">Updated {date_tag(updated)}</p>'

        nav = []
        if index + 1 < len(ordered):
            older = ordered[index + 1]
            nav.append(
                f'<a class="prev" href="../{html.escape(older["slug"], quote=True)}/index.html">'
                f'<small>← Older</small>{html.escape(older["title"])}</a>'
            )
        if index > 0:
            newer = ordered[index - 1]
            nav.append(
                f'<a class="next" href="../{html.escape(newer["slug"], quote=True)}/index.html">'
                f'<small>Newer →</small>{html.escape(newer["title"])}</a>'
            )
        nav_html = f'<nav class="post-nav" aria-label="More articles">{"".join(nav)}</nav>' if nav else ""

        article_dir = OUTPUT / "articles" / article["slug"]
        article_dir.mkdir(parents=True, exist_ok=True)

        chapters = split_chapters(article["content"])
        if chapters:
            content_html = render_toc(chapters)
            write_chapter_pages(article, chapters, article_dir)
        else:
            content_html = f'<div class="prose">{render_markdown(article["content"])}</div>'

        article_body = (
            '<a class="back" href="../../index.html">← All articles</a>'
            f'<article class="article">{article_meta(article)}'
            f"<h1>{title}</h1>"
            f'<p class="lead">{description}</p>'
            f"{content_html}"
            f"{updated_note}</article>{nav_html}"
        )
        (article_dir / "index.html").write_text(
            page(article["title"], article["description"], article_body, prefix="../../", og_type="article"),
            encoding="utf-8",
        )

    listing = "".join(cards) or (
        '<div class="empty"><h2>No articles yet</h2>'
        "<p>Articles will appear here after you publish them locally.</p></div>"
    )
    count = len(articles)
    home_body = (
        '<section class="hero"><p class="eyebrow">A personal publication</p>'
        "<h1>Ideas worth<br><em>keeping.</em></h1>"
        '<p class="lead">Notes, essays, and explorations across technology and beyond.</p></section>'
        f'<section class="listing" aria-labelledby="writing"><div class="section-head"><h2 id="writing">Writing</h2>'
        f'<span>{count} {"article" if count == 1 else "articles"} · {MAX_ARTICLES} max</span></div>{listing}</section>'
    )
    (OUTPUT / "index.html").write_text(
        page(SITE_NAME, "A personal publication of notes, essays, and explorations.", home_body),
        encoding="utf-8",
    )

    (OUTPUT / ".nojekyll").write_text("", encoding="utf-8")
    return OUTPUT
