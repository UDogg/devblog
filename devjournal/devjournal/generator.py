from __future__ import annotations

import html
import shutil
from pathlib import Path

import bleach
import markdown

from .store import ROOT, validate_articles

OUTPUT = ROOT / "_site"
ALLOWED_TAGS = set(bleach.sanitizer.ALLOWED_TAGS) | {
    "p", "pre", "code", "h1", "h2", "h3", "h4", "hr", "br",
    "blockquote", "ul", "ol", "li", "table", "thead", "tbody",
    "tr", "th", "td", "img", "del", "sup", "sub", "input",
}
ALLOWED_ATTRIBUTES = {
    **bleach.sanitizer.ALLOWED_ATTRIBUTES,
    "a": ["href", "title"],
    "img": ["src", "alt", "title", "width", "height"],
    "code": ["class"],
    "input": ["type", "checked", "disabled"],
}


def render_markdown(source: str) -> str:
    raw = markdown.markdown(
        source,
        extensions=["extra", "sane_lists", "toc", "fenced_code"],
        output_format="html5",
    )
    return bleach.clean(
        raw,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols={"http", "https", "mailto"},
        strip=True,
    )


def page(title: str, description: str, body: str, prefix: str = "./") -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{html.escape(description, quote=True)}">
<title>{html.escape(title)} · DevJournal</title>
<link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body>
<header class="header"><a class="brand" href="{prefix}index.html">DevJournal<span>.</span></a><span class="header-note">A personal publication</span></header>
<main class="container">{body}</main>
<footer class="footer">© DevJournal · Built as a small, static publication.</footer>
</body></html>
"""


def build_site(articles: list[dict]) -> Path:
    validate_articles(articles)
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    (OUTPUT / "assets").mkdir(parents=True)
    (OUTPUT / "articles").mkdir()
    shutil.copyfile(ROOT / "site-assets" / "style.css", OUTPUT / "assets" / "style.css")

    cards = []
    for article in sorted(articles, key=lambda x: x.get("published_at", ""), reverse=True):
        slug = article["slug"]
        cards.append(
            f'<article class="card"><p class="eyebrow">{html.escape(article.get("published_at", "")[:10])}</p>'
            f'<h2><a href="./articles/{html.escape(slug, quote=True)}/index.html">{html.escape(article["title"])}</a></h2>'
            f'<p>{html.escape(article["description"])}</p>'
            f'<a class="read-more" href="./articles/{html.escape(slug, quote=True)}/index.html">Read article →</a></article>'
        )
        article_dir = OUTPUT / "articles" / slug
        article_dir.mkdir(parents=True, exist_ok=True)
        article_body = (
            '<a class="back" href="../../index.html">← All articles</a>'
            f'<article class="article"><p class="eyebrow">{html.escape(article.get("published_at", "")[:10])}</p>'
            f'<h1>{html.escape(article["title"])}</h1>'
            f'<p class="lead">{html.escape(article["description"])}</p>'
            f'<div class="prose">{render_markdown(article["content"])}</div></article>'
        )
        (article_dir / "index.html").write_text(
            page(article["title"], article["description"], article_body, prefix="../../"),
            encoding="utf-8",
        )

    listing = "".join(cards) if cards else '<div class="empty"><h2>No articles yet</h2><p>Articles will appear here after you publish them locally.</p></div>'
    home_body = (
        '<section class="hero"><p class="eyebrow">A personal publication</p>'
        '<h1>Ideas worth<br><em>keeping.</em></h1>'
        '<p class="lead">Notes, essays, and explorations across technology and beyond.</p></section>'
        f'<section class="listing"><div class="section-head"><h2>Writing</h2><span>{len(articles)} / 3 articles</span></div>{listing}</section>'
    )
    (OUTPUT / "index.html").write_text(
        page("Home", "A personal publication of notes, essays, and explorations.", home_body),
        encoding="utf-8",
    )
    (OUTPUT / ".nojekyll").write_text("", encoding="utf-8")
    return OUTPUT
