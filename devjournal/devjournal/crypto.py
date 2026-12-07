from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_ENV = "DEVJOURNAL_KEY"


def create_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def load_key(key_file: Path | None = None) -> bytes:
    raw = os.environ.get(KEY_ENV)
    if raw:
        encoded = raw.strip()
    elif key_file and key_file.exists():
        encoded = key_file.read_text(encoding="ascii").strip()
    else:
        raise RuntimeError(
            "Missing encryption key. Run `python manage.py init-key` "
            "or set DEVJOURNAL_KEY."
        )
    try:
        key = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("DEVJOURNAL_KEY must be a base64-encoded 32-byte key.") from exc
    if len(key) != 32:
        raise RuntimeError("AES-256-GCM requires exactly 32 key bytes.")
    return key


def encrypt_articles(articles: list[dict], key: bytes) -> dict:
    plaintext = json.dumps(
        {"version": 1, "articles": articles},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, b"devjournal:v1")
    return {
        "format": "devjournal-encrypted-json",
        "version": 1,
        "algorithm": "AES-256-GCM",
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
    }


def decrypt_articles(envelope: dict, key: bytes) -> list[dict]:
    if envelope.get("format") != "devjournal-encrypted-json" or envelope.get("version") != 1:
        raise ValueError("Unsupported encrypted content format.")
    if envelope.get("algorithm") != "AES-256-GCM":
        raise ValueError("Unsupported encryption algorithm.")
    nonce = base64.b64decode(envelope["nonce"], validate=True)
    ciphertext = base64.b64decode(envelope["ciphertext"], validate=True)
    if len(nonce) != 12:
        raise ValueError("Invalid AES-GCM nonce.")
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, b"devjournal:v1")
    payload = json.loads(plaintext.decode("utf-8"))
    if payload.get("version") != 1 or not isinstance(payload.get("articles"), list):
        raise ValueError("Invalid decrypted content payload.")
    return payload["articles"]
