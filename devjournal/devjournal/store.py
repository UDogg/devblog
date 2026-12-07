from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .crypto import load_key, encrypt_articles, decrypt_articles

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content" / "articles"
CONTENT_FILE = ROOT / "content" / "articles.enc.json"  # legacy single-file store, migrated on first save
KEY_FILE = ROOT / ".devjournal.key"
MAX_ARTICLES = 24
MAX_ARTICLE_BYTES = 12_000_000  # keeps each encrypted file well under GitHub's 25 MB web-upload limit
_ID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def slugify(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "article"


def unique_slug(title: str, articles: list[dict], exclude_id: str | None = None) -> str:
    """Return a slug for ``title`` that no other article already uses."""
    base = slugify(title)
    taken = {a.get("slug") for a in articles if a.get("id") != exclude_id}
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def validate_articles(articles: list[dict]) -> None:
    if not isinstance(articles, list):
        raise ValueError("Articles must be a list.")
    if len(articles) > MAX_ARTICLES:
        raise ValueError(f"DevJournal has a hard limit of {MAX_ARTICLES} articles.")
    ids, slugs = set(), set()
    required = {"id", "title", "slug", "description", "content", "created_at", "updated_at"}
    for article in articles:
        if not isinstance(article, dict) or not required.issubset(article):
            raise ValueError("An article is missing required fields.")
        if not all(isinstance(article[k], str) for k in ("id", "title", "slug", "description", "content")):
            raise ValueError("Article text fields must be strings.")
        if not article["title"].strip() or not article["content"].strip():
            raise ValueError("Article title and content are required.")
        if article["id"] in ids or article["slug"] in slugs:
            raise ValueError("Article IDs and slugs must be unique.")
        ids.add(article["id"])
        slugs.add(article["slug"])


def load_articles() -> list[dict]:
    if not CONTENT_FILE.exists():
        return []
    envelope = json.loads(CONTENT_FILE.read_text(encoding="utf-8"))
    articles = decrypt_articles(envelope, load_key(KEY_FILE))
    validate_articles(articles)
    return articles


def save_articles(articles: list[dict]) -> None:
    validate_articles(articles)
    key = load_key(KEY_FILE)
    envelope = encrypt_articles(articles, key)
    CONTENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONTENT_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(envelope, indent=2) + "\n", encoding="utf-8")
    tmp.replace(CONTENT_FILE)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_article(
    title: str, description: str, content: str, existing: list[dict] | None = None
) -> dict:
    now = utc_now()
    return {
        "id": str(uuid.uuid4()),
        "title": title.strip(),
        "slug": unique_slug(title, existing or []),
        "description": description.strip(),
        "content": content,
        "created_at": now,
        "updated_at": now,
        "published_at": now,
    }
