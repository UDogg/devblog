from __future__ import annotations

import html
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from .store import MAX_ARTICLES, load_articles, new_article, save_articles, unique_slug, utc_now

HOST, PORT = "127.0.0.1", 8765
TOKEN = secrets.token_urlsafe(32)
# Only answer requests addressed to this machine. This blocks DNS-rebinding
# pages from reading articles (and the form token) through the browser.
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
MAX_FORM_BYTES = 16_000_000
WRITE_LOCK = threading.Lock()


def esc(value: str) -> str:
    return html.escape(value, quote=True)


STYLE = """
*{box-sizing:border-box}
:root{--ink:#202722;--muted:#68736b;--line:#e2e7e1;--bg:#f5f6f3;--card:#fff;--accent:#47745e;--danger:#a43d3d;--soft:#e9eee9}
@media(prefers-color-scheme:dark){:root{--ink:#e6ebe6;--muted:#9aa59c;--line:#2d352f;--bg:#151a17;--card:#1c221e;--accent:#7fb69a;--danger:#d26b6b;--soft:#28302a}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,sans-serif}
header{background:var(--card);border-bottom:1px solid var(--line);padding:18px max(24px,calc((100% - 900px)/2));display:flex;justify-content:space-between;align-items:center;gap:12px}
header a{color:var(--accent);text-decoration:none;font-weight:700}
main{max-width:900px;margin:40px auto;padding:0 22px}
a{color:var(--accent)}h1,h2{letter-spacing:-.03em;line-height:1.2}
.muted,small{color:var(--muted)}
.panel,.item{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px;margin:16px 0}
.item h2{margin:.2em 0}
label{display:block;font-weight:650;margin:14px 0 5px}
.hint{font-weight:400;color:var(--muted);font-size:.85rem}
input,textarea{width:100%;padding:11px;border:1px solid var(--line);border-radius:7px;font:inherit;background:var(--bg);color:var(--ink)}
textarea{min-height:320px;font-family:ui-monospace,monospace;font-size:.95rem;resize:vertical}
input:focus,textarea:focus,button:focus-visible,.button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button,.button{display:inline-block;border:0;border-radius:7px;background:var(--accent);color:#fff;padding:10px 16px;font:inherit;text-decoration:none;cursor:pointer}
.secondary{background:var(--soft);color:var(--ink)}.danger{background:var(--danger)}
.actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:16px;align-items:center}
.actions form{margin:0}
.notice{background:var(--soft);border-left:3px solid var(--accent);padding:12px 14px;border-radius:8px}
.error{border-left-color:var(--danger)}
.count{font-weight:700;color:var(--accent)}
.meter{height:6px;background:var(--soft);border-radius:99px;overflow:hidden;max-width:220px}
.meter span{display:block;height:100%;background:var(--accent)}
"""


def layout(body: str, title: str = "DevJournal Studio") -> bytes:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>
<style>{STYLE}</style></head><body><header><a href="/">DevJournal Studio</a><small>Local authoring · 127.0.0.1 only</small></header><main>{body}</main></body></html>""".encode("utf-8")


def message_page(heading: str, text: str = "") -> bytes:
    para = f"<p>{esc(text)}</p>" if text else ""
    return layout(f'<h1>{esc(heading)}</h1>{para}<p><a href="/">← Back to articles</a></p>', heading)


def form_page(values: dict | None = None, article_id: str | None = None, error: str = "") -> bytes:
    values = values or {}
    is_edit = article_id is not None
    action = f"/edit?id={quote(article_id)}" if is_edit else "/new"
    heading = "Edit article" if is_edit else "New article"
    error_html = f'<p class="notice error" role="alert">{esc(error)}</p>' if error else ""
    body = f"""
<a href="/">← Back to articles</a><h1>{heading}</h1>
<p class="muted">Up to {MAX_ARTICLES} articles. Content is encrypted in the repository; the published site is public.</p>
{error_html}
<form class="panel" method="post" action="{esc(action)}">
<input type="hidden" name="token" value="{TOKEN}">
<label for="title">Title</label><input id="title" name="title" maxlength="160" required autofocus value="{esc(values.get('title', ''))}">
<label for="description">Short description <span class="hint">· shown on the homepage and in search results</span></label>
<input id="description" name="description" maxlength="300" required value="{esc(values.get('description', ''))}">
<label for="content">Article content <span class="hint">· Markdown</span></label>
<textarea id="content" name="content" required>
{esc(values.get('content', ''))}</textarea>
<div class="actions"><button type="submit">Save article</button><a class="button secondary" href="/">Cancel</a></div>
</form>"""
    return layout(body, f"{heading} · DevJournal Studio")


def list_page(articles: list[dict]) -> bytes:
    items = []
    for a in articles:
        updated = a.get("updated_at", "")[:10]
        published = a.get("published_at", a.get("created_at", ""))[:10]
        dates = f"Published {esc(published)}" + (f" · updated {esc(updated)}" if updated and updated != published else "")
        items.append(
            f'<section class="item"><small>{dates}</small>'
            f'<h2>{esc(a["title"])}</h2><p class="muted">{esc(a["description"])}</p>'
            f'<div class="actions"><a class="button secondary" href="/edit?id={quote(a["id"])}">Edit</a>'
            f'<form method="post" action="/delete" onsubmit="return confirm(\'Delete this article? This cannot be undone.\')">'
            f'<input type="hidden" name="token" value="{TOKEN}"><input type="hidden" name="id" value="{esc(a["id"])}">'
            f'<button class="danger" type="submit">Delete</button></form></div></section>'
        )
    count = len(articles)
    add = (
        '<a class="button" href="/new">New article</a>'
        if count < MAX_ARTICLES
        else f'<span class="muted">Article limit reached ({count}/{MAX_ARTICLES}). Delete one to write another.</span>'
    )
    empty = '<div class="panel"><p>No articles yet. Create your first one.</p></div>'
    percent = int(100 * count / MAX_ARTICLES)
    body = (
        '<h1>Your articles</h1><p class="muted">Manage the encrypted content stored in this repository.</p>'
        f'<p class="count">{count} / {MAX_ARTICLES} articles</p>'
        f'<div class="meter" aria-hidden="true"><span style="width:{percent}%"></span></div>'
        f'<div class="actions">{add}</div>{"".join(items) or empty}'
    )
    return layout(body)


def clean_fields(form: dict[str, str]) -> tuple[dict[str, str], str]:
    """Normalise submitted fields and return (values, error message)."""
    values = {
        "title": form.get("title", "").strip(),
        "description": form.get("description", "").strip(),
        "content": form.get("content", "").replace("\r\n", "\n"),
    }
    if not values["title"]:
        return values, "Please add a title."
    if not values["description"]:
        return values, "Please add a short description."
    if not values["content"].strip():
        return values, "Please write some content before saving."
    return values, ""


class Handler(BaseHTTPRequestHandler):
    server_version = "DevJournalStudio"
    sys_version = ""

    def send_html(self, data: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, location: str = "/") -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def host_allowed(self) -> bool:
        if self.headers.get("Host", "") in ALLOWED_HOSTS:
            return True
        self.send_html(message_page("Request rejected", "Open DevJournal Studio at http://127.0.0.1:8765."), 403)
        return False

    def read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > MAX_FORM_BYTES:
            raise ValueError("Form is too large.")
        parsed = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        return {k: v[0] for k, v in parsed.items()}

    def do_GET(self) -> None:
        if not self.host_allowed():
            return
        parsed = urlparse(self.path)
        try:
            articles = load_articles()
        except Exception as exc:
            self.send_html(message_page("Could not load content", str(exc)), 500)
            return

        if parsed.path == "/":
            self.send_html(list_page(articles))
        elif parsed.path == "/new":
            if len(articles) >= MAX_ARTICLES:
                self.send_html(message_page("Article limit reached", f"You can store no more than {MAX_ARTICLES} articles."), 409)
            else:
                self.send_html(form_page())
        elif parsed.path == "/edit":
            article_id = parse_qs(parsed.query).get("id", [""])[0]
            article = next((a for a in articles if a["id"] == article_id), None)
            if article is None:
                self.send_html(message_page("Article not found"), 404)
            else:
                self.send_html(form_page(article, article_id))
        else:
            self.send_html(message_page("Not found"), 404)

    def do_POST(self) -> None:
        # Last-resort guard: an unexpected bug returns a readable 500 page
        # instead of silently dropping the connection.
        try:
            self._handle_post()
        except Exception as exc:
            print(f"[DevJournal] Unhandled error: {exc!r}")
            self.send_html(
                message_page("Something went wrong", "See the terminal for details."), 500
            )

    def _handle_post(self) -> None:
        # Everything that doesn't touch the article store happens before the lock,
        # so a slow client can't block other requests.
        if not self.host_allowed():
            return
        try:
            form = self.read_form()
        except Exception as exc:
            self.send_html(message_page("Could not read form", str(exc)), 400)
            return
        if not secrets.compare_digest(form.get("token", "").encode(), TOKEN.encode()):
            self.send_html(message_page("Request rejected", "Reload the local interface and try again."), 403)
            return

        parsed = urlparse(self.path)

        # Serialise load -> modify -> save so concurrent POSTs can't clobber each other.
        with WRITE_LOCK:
            try:
                articles = load_articles()
            except Exception as exc:
                self.send_html(message_page("Could not load content", str(exc)), 500)
                return

            if parsed.path == "/new":
                if len(articles) >= MAX_ARTICLES:
                    self.send_html(message_page("Article limit reached"), 409)
                    return
                values, error = clean_fields(form)
                if error:
                    self.send_html(form_page(values, error=error), 400)
                    return
                articles.insert(0, new_article(values["title"], values["description"], values["content"], articles))
            elif parsed.path == "/edit":
                article_id = parse_qs(parsed.query).get("id", [""])[0]
                article = next((a for a in articles if a["id"] == article_id), None)
                if article is None:
                    self.send_html(message_page("Article not found"), 404)
                    return
                values, error = clean_fields(form)
                if error:
                    self.send_html(form_page(values, article_id, error), 400)
                    return
                if values["title"] != article["title"]:
                    article["slug"] = unique_slug(values["title"], articles, exclude_id=article_id)
                article.update(values)
                article["updated_at"] = utc_now()
            elif parsed.path == "/delete":
                article_id = form.get("id", "")
                articles = [a for a in articles if a["id"] != article_id]
            else:
                self.send_html(message_page("Not found"), 404)
                return

            try:
                save_articles(articles)
            except Exception as exc:
                self.send_html(message_page("Could not save article", str(exc)), 400)
                return

        self.redirect()

    def log_message(self, fmt: str, *args) -> None:
        print("[DevJournal] " + fmt % args)


def serve() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"DevJournal Studio running at http://{HOST}:{PORT}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping DevJournal Studio.")
    finally:
        server.server_close()
