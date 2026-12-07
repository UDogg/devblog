from __future__ import annotations

import html
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .store import load_articles, save_articles, new_article

HOST, PORT = "127.0.0.1", 8765
TOKEN = secrets.token_urlsafe(32)


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def layout(body: str) -> bytes:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>DevJournal Studio</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f5f6f3;color:#202722;font:16px/1.6 system-ui,sans-serif}}
header{{background:#fff;border-bottom:1px solid #e3e7e1;padding:18px max(24px,calc((100% - 900px)/2));display:flex;justify-content:space-between}}
header a{{color:#47745e;text-decoration:none;font-weight:700}}main{{max-width:900px;margin:40px auto;padding:0 22px}}
h1,h2{{letter-spacing:-.03em}}.muted{{color:#6c756e}}.panel,.item{{background:#fff;border:1px solid #e2e7e1;border-radius:12px;padding:22px;margin:16px 0}}
label{{display:block;font-weight:650;margin:14px 0 5px}}input,textarea{{width:100%;padding:11px;border:1px solid #ccd4cc;border-radius:7px;font:inherit}}
textarea{{min-height:260px;font-family:ui-monospace,monospace}}button,.button{{display:inline-block;border:0;border-radius:7px;background:#47745e;color:#fff;padding:10px 16px;font:inherit;text-decoration:none;cursor:pointer}}
.secondary{{background:#e9eee9;color:#26352a}}.danger{{background:#a43d3d}}.actions{{display:flex;gap:9px;flex-wrap:wrap;margin-top:16px}}
.notice{{background:#edf4ee;padding:12px;border-radius:8px}}.count{{font-weight:700;color:#47745e}}small{{color:#68736b}}
</style></head><body><header><a href="/">DevJournal Studio</a><small>Local authoring · 127.0.0.1 only</small></header><main>{body}</main></body></html>""".encode("utf-8")


def form_page(article: dict | None = None, error: str = "") -> bytes:
    article = article or {}
    is_edit = bool(article)
    title = esc(article.get("title", ""))
    desc = esc(article.get("description", ""))
    content = esc(article.get("content", ""))
    action = f"/edit?id={esc(article['id'])}" if is_edit else "/new"
    body = f"""
<a href="/" class="muted">← Back to articles</a><h1>{'Edit article' if is_edit else 'New article'}</h1>
<p class="muted">Maximum three articles. Content is encrypted when saved.</p>
{f'<p class="notice">{esc(error)}</p>' if error else ''}
<form class="panel" method="post" action="{action}">
<input type="hidden" name="token" value="{TOKEN}">
<label for="title">Title</label><input id="title" name="title" maxlength="160" required value="{title}">
<label for="description">Short description</label><input id="description" name="description" maxlength="300" required value="{desc}">
<label for="content">Article content (Markdown)</label><textarea id="content" name="content" required>{content}</textarea>
<div class="actions"><button type="submit">Save article</button><a class="button secondary" href="/">Cancel</a></div>
</form>"""
    return layout(body)


class Handler(BaseHTTPRequestHandler):
    def send_html(self, data: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, location: str = "/") -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 1_000_000:
            raise ValueError("Form is too large.")
        parsed = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        return {k: v[0] for k, v in parsed.items()}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            articles = load_articles()
            if parsed.path == "/":
                items = []
                for a in articles:
                    items.append(
                        f'<section class="item"><small>{esc(a.get("published_at", "")[:10])}</small>'
                        f'<h2>{esc(a["title"])}</h2><p class="muted">{esc(a["description"])}</p>'
                        f'<div class="actions"><a class="button secondary" href="/edit?id={esc(a["id"])}">Edit</a>'
                        f'<form method="post" action="/delete">'
                        f'<input type="hidden" name="token" value="{TOKEN}"><input type="hidden" name="id" value="{esc(a["id"])}">'
                        f'<button class="danger" type="submit">Delete</button></form></div></section>'
                    )
                count = len(articles)
                add = '<a class="button" href="/new">New article</a>' if count < 3 else '<span class="muted">Article limit reached (3/3)</span>'
                body = f'<h1>Your articles</h1><p class="muted">Manage the encrypted content stored in this repository.</p><p class="count">{count} / 3 articles</p><div class="actions">{add}</div>{"".join(items) or "<div class=panel><p>No articles yet. Create your first one.</p></div>"}'
                self.send_html(layout(body))
            elif parsed.path == "/new":
                if len(articles) >= 3:
                    self.send_html(layout("<h1>Article limit reached</h1><p>You can store no more than three articles.</p><a href='/'>Back</a>"), 409)
                else:
                    self.send_html(form_page())
            elif parsed.path == "/edit":
                q = parse_qs(parsed.query)
                article_id = q.get("id", [""])[0]
                article = next((a for a in articles if a["id"] == article_id), None)
                if article is None:
                    self.send_html(layout("<h1>Article not found</h1><a href='/'>Back</a>"), 404)
                else:
                    self.send_html(form_page(article))
            else:
                self.send_html(layout("<h1>Not found</h1><a href='/'>Back</a>"), 404)
        except Exception as exc:
            self.send_html(layout(f"<h1>Could not load content</h1><p>{esc(str(exc))}</p>"), 500)

    def do_POST(self) -> None:
        try:
            form = self.read_form()
            if not secrets.compare_digest(form.get("token", ""), TOKEN):
                self.send_html(layout("<h1>Request rejected</h1><p>Reload the local interface and try again.</p>"), 403)
                return
            articles = load_articles()
            path = urlparse(self.path).path
            if path == "/new":
                if len(articles) >= 3:
                    self.send_html(layout("<h1>Article limit reached</h1><a href='/'>Back</a>"), 409)
                    return
                article = new_article(form.get("title", ""), form.get("description", ""), form.get("content", ""))
                articles.insert(0, article)
            elif path == "/edit":
                article_id = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                article = next((a for a in articles if a["id"] == article_id), None)
                if article is None:
                    self.send_html(layout("<h1>Article not found</h1><a href='/'>Back</a>"), 404)
                    return
                article["title"] = form.get("title", "").strip()
                article["description"] = form.get("description", "").strip()
                article["content"] = form.get("content", "")
                from datetime import datetime, timezone
                article["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                from .store import slugify
                article["slug"] = slugify(article["title"])
                # Keep slugs unique; append a short stable suffix if titles collide.
                if any(a["id"] != article_id and a["slug"] == article["slug"] for a in articles):
                    article["slug"] += "-" + article_id[:8]
            elif path == "/delete":
                article_id = form.get("id", "")
                articles = [a for a in articles if a["id"] != article_id]
            else:
                self.send_html(layout("<h1>Not found</h1>"), 404)
                return
            save_articles(articles)
            self.redirect()
        except Exception as exc:
            self.send_html(layout(f"<h1>Could not save article</h1><p>{esc(str(exc))}</p><a href='/'>Back</a>"), 400)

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
