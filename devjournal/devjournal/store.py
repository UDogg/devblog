from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from cryptography.exceptions import InvalidTag

from .crypto import load_key, encrypt_articles, decrypt_articles

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content" / "articles"
CONTENT_FILE = ROOT / "content" / "articles.enc.json"  # legacy single-file store, migrated on first save
KEY_FILE = ROOT / ".devjournal.key"
MAX_ARTICLES = 24
MAX_ARTICLE_BYTES = 24_000_000  # keeps each encrypted file well under GitHub's 25 MB web-upload limit
_ID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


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
        if not _ID_RE.fullmatch(article["id"]):
            raise ValueError("Article IDs must be UUIDs (they become file names).")
        if not _SLUG_RE.fullmatch(article["slug"]):
            raise ValueError("Article slugs may only contain a-z, 0-9 and hyphens.")
        if len(article["content"].encode("utf-8")) > MAX_ARTICLE_BYTES:
            raise ValueError(f"Article content is over {MAX_ARTICLE_BYTES // 1_000_000} MB.")
        if article["id"] in ids or article["slug"] in slugs:
            raise ValueError("Article IDs and slugs must be unique.")
        ids.add(article["id"])
        slugs.add(article["slug"])


def _article_path(article_id: str) -> Path:
    return CONTENT_DIR / f"{article_id}.enc.json"


def _read_article_file(path: Path, key: bytes) -> dict:
    envelope = json.loads(path.read_text(encoding="utf-8"))
    try:
        items = decrypt_articles(envelope, key)  # crypto.py is reused unchanged: one article per envelope
    except InvalidTag:
        raise ValueError(f"{path.name}: wrong key, or the file was modified.") from None
    if len(items) != 1:
        raise ValueError(f"{path.name} must hold exactly one article.")
    item = items[0]
    if item.get("id") != path.name.removesuffix(".enc.json"):
        raise ValueError(f"{path.name}: article ID does not match the file name.")
    return item


def _newest_first(articles: list[dict]) -> list[dict]:
    return sorted(articles, key=lambda a: a.get("published_at") or a.get("created_at", ""), reverse=True)


def load_articles() -> list[dict]:
    paths = sorted(CONTENT_DIR.glob("*.enc.json")) if CONTENT_DIR.exists() else []
    if not paths and not CONTENT_FILE.exists():
        return []
    key = load_key(KEY_FILE)
    if paths and CONTENT_FILE.exists():
        raise RuntimeError(
            "Both content/articles/ and the legacy articles.enc.json exist. "
            "Merge or remove the legacy file; the next save would delete it."
        )
    if paths:
        articles = [_read_article_file(p, key) for p in paths]
    else:  # legacy single-file store; the next save migrates it
        envelope = json.loads(CONTENT_FILE.read_text(encoding="utf-8"))
        articles = decrypt_articles(envelope, key)
    validate_articles(articles)
    return _newest_first(articles)


def save_articles(articles: list[dict]) -> None:
    validate_articles(articles)
    key = load_key(KEY_FILE)
    CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    on_disk = {p.name: _read_article_file(p, key) for p in CONTENT_DIR.glob("*.enc.json")}
    wanted = {_article_path(a["id"]).name: a for a in articles}

    for name, article in wanted.items():
        if on_disk.get(name) == article:
            continue  # unchanged: leave the file alone so git stores nothing new
        path = CONTENT_DIR / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(encrypt_articles([article], key), indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)

    for name in on_disk.keys() - wanted.keys():  # deleted articles
        (CONTENT_DIR / name).unlink()
    if CONTENT_FILE.exists():  # legacy file is now migrated
        CONTENT_FILE.unlink()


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
