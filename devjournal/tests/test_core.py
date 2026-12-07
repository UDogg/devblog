import unittest
from devjournal.crypto import create_key, encrypt_articles, decrypt_articles
from devjournal.store import MAX_ARTICLES, new_article, unique_slug, validate_articles


class CoreTests(unittest.TestCase):
    def test_encrypt_round_trip(self):
        key = create_key()
        articles = [new_article("A title", "A description", "Hello **world**")]
        encrypted = encrypt_articles(articles, key)
        self.assertEqual(decrypt_articles(encrypted, key), articles)
        self.assertNotIn("Hello", str(encrypted))

    def test_hard_cap(self):
        articles = [
            new_article(f"Title {i}", "Description", "Content")
            for i in range(MAX_ARTICLES)
        ]
        validate_articles(articles)  # exactly at the cap is allowed
        articles.append(new_article("One too many", "Description", "Content"))
        with self.assertRaises(ValueError):
            validate_articles(articles)

    def test_tampering_is_rejected(self):
        key = create_key()
        envelope = encrypt_articles([], key)
        c = envelope["ciphertext"]
        # Always change the ciphertext (flip the first base64 character).
        envelope["ciphertext"] = ("B" if c[0] == "A" else "A") + c[1:]
        with self.assertRaises(Exception):
            decrypt_articles(envelope, key)

    def test_duplicate_titles_get_unique_slugs(self):
        first = new_article("Hello World", "d", "c")
        second = new_article("Hello world!", "d", "c", [first])
        self.assertEqual(first["slug"], "hello-world")
        self.assertEqual(second["slug"], "hello-world-2")
        validate_articles([first, second])

    def test_unique_slug_ignores_the_article_being_edited(self):
        article = new_article("Same", "d", "c")
        self.assertEqual(unique_slug("Same", [article], exclude_id=article["id"]), "same")


class GeneratorTests(unittest.TestCase):
    def test_markdown_is_sanitised_and_keeps_heading_ids(self):
        from devjournal.generator import render_markdown

        out = render_markdown("# Intro\n\n<script>alert(1)</script>\n\n[x](javascript:alert(1))")
        self.assertIn('id="intro"', out)
        self.assertNotIn("<script", out)
        self.assertNotIn("javascript:", out)

    def test_reading_time_and_dates(self):
        from devjournal.generator import display_date, reading_minutes

        self.assertEqual(reading_minutes("word " * 10), 1)
        self.assertEqual(reading_minutes("word " * 500), 3)
        self.assertEqual(display_date("2026-12-07T13:29:16+00:00"), "December 7, 2026")
        self.assertEqual(display_date("not a date"), "not a date")

    def test_build_site_writes_pages(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from devjournal import generator

        a = new_article("First post", "One", "Hello **world**")
        b = new_article("Second post", "Two", "More words")
        b["published_at"] = "2027-01-01T00:00:00+00:00"
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(generator, "OUTPUT", Path(tmp) / "_site"):
                out = generator.build_site([a, b])
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertLess(home.index("Second post"), home.index("First post"))
            post = (out / "articles" / "first-post" / "index.html").read_text(encoding="utf-8")
            self.assertIn("<strong>world</strong>", post)
            self.assertIn("Newer →", post)
            self.assertTrue((out / "assets" / "style.css").exists())


if __name__ == "__main__":
    unittest.main()
