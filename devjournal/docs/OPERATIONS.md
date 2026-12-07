# Operations

## Local authoring

```bash
python manage.py serve
```

Visit `http://127.0.0.1:8765`. Use Ctrl+C to stop the server.

## Local preview

```bash
python manage.py build
python -m http.server 8000 --directory _site
```

## Key backup

Back up `.devjournal.key` to a password manager or encrypted offline storage. Never place it in this repository. The key is required to recover every encrypted version of the content.

## GitHub Pages setup

- Repository Pages source: GitHub Actions.
- Actions secret: `DEVJOURNAL_KEY`.
- Workflow: `.github/workflows/deploy-pages.yml`.
- Push to `main` to build and deploy.

## Recovery

Restore the matching key and encrypted content file from backup. If the key is lost, AES-GCM content cannot be recovered.
