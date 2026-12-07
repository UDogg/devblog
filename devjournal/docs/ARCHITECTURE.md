# Architecture

## Runtime components

1. **Local authoring UI**: Python standard-library HTTP server bound exclusively to `127.0.0.1:8765`.
2. **Encrypted content store**: `content/articles.enc.json`, authenticated with AES-256-GCM.
3. **Static generator**: decrypts locally or in GitHub Actions, renders Markdown, sanitizes generated HTML, and writes `_site/`.
4. **GitHub Pages**: receives only generated static files as a Pages artifact.

## Trust boundaries

- `.devjournal.key` is a local secret and is ignored by Git.
- `DEVJOURNAL_KEY` is a GitHub Actions repository secret.
- The static output is public. Encryption protects the source repository's content-at-rest, not published HTML.
- The local authoring server must remain loopback-only.

## Hard cap

`validate_articles()` rejects more than three articles. It runs on every load, save, and build. The UI also prevents creating a fourth article, but the backend validation is authoritative.

## Content format

The encrypted payload contains a versioned JSON object with an `articles` array. The encrypted envelope stores algorithm, version, nonce, and ciphertext. AES-GCM authenticates both content and associated format context.

## Deployment

GitHub Actions decrypts using the `DEVJOURNAL_KEY` secret, builds `_site`, uploads the Pages artifact, and deploys it. No plaintext article data is committed by the workflow.
