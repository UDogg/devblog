#!/usr/bin/env python3
"""DevJournal local authoring and static-site management CLI."""
from __future__ import annotations

import argparse
import base64
import os
import sys

from devjournal.crypto import create_key, load_key
from devjournal.store import KEY_FILE, MAX_ARTICLES, load_articles, save_articles, validate_articles


def main() -> int:
    parser = argparse.ArgumentParser(description="DevJournal management")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-key", help="Generate the local AES-256-GCM key")
    sub.add_parser("serve", help="Start the local CRUD interface")
    sub.add_parser("build", help="Decrypt and generate the static site")
    sub.add_parser("validate", help="Validate encrypted content and article limit")
    args = parser.parse_args()

    if args.command == "init-key":
        if KEY_FILE.exists():
            print(f"Key already exists: {KEY_FILE}")
            print("Back it up securely; it is not displayed again.")
            return 0
        key = create_key()
        fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(base64.b64encode(key).decode("ascii") + "\n")
        save_articles([])
        save_articles([])
        print(f"Created {KEY_FILE} and initialized encrypted empty content.")
        print("Add the base64 value inside this file to GitHub Actions secret DEVJOURNAL_KEY.")
        print("Do not commit or share this file.")
        return 0

    if args.command == "serve":
        from devjournal.server import serve

        load_key(KEY_FILE)
        serve()
        return 0

    if args.command == "build":
        from devjournal.generator import build_site
        articles = load_articles()
        output = build_site(articles)
        print(f"Built {len(articles)} article(s) into {output}")
        return 0

    if args.command == "validate":
        articles = load_articles()
        validate_articles(articles)
        print(f"Valid encrypted content: {len(articles)}/{MAX_ARTICLES} articles")
        return 0

    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
