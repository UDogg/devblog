# DevJournal

A tiny, single-author publishing tool with a hard limit of **three articles**.

- A local-only authoring UI performs create, read, update, and delete.
- The repository stores only authenticated, encrypted JSON (`content/articles.enc.json`).
- A Python build step decrypts the content and generates a static website.
- GitHub Actions builds and deploys the static output to GitHub Pages.

There is no hosted CMS, database, browser-side admin, or runtime backend.

## Important: GitHub Pages and repository visibility

On GitHub Free, GitHub Pages requires a **public source repository**. GitHub Pages is publicly accessible, even when the source repository is private on plans that permit private-source Pages. Therefore, assume the published articles are public.

The encrypted source file is safe to keep in a public repository only while the encryption key remains secret. Do not put private or sensitive information in articles that you intend to publish.

Official documentation: <https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages>

## Requirements

- Python 3.11+
- Git
- A GitHub account

## 1. Install dependencies

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. Create your encryption key

```bash
python manage.py init-key
```

This creates `.devjournal.key` in the repository root. It is ignored by Git. Back it up securely. If you lose it, the encrypted articles cannot be recovered.

For GitHub Actions, copy the key value (the single base64 string inside the file) into a repository Actions secret named `DEVJOURNAL_KEY`.

GitHub: **Settings → Secrets and variables → Actions → New repository secret**.

Never commit `.devjournal.key`, paste the key into source code, or add it to a workflow file.

## 3. Start the local authoring interface

```bash
python manage.py serve
```

Open <http://127.0.0.1:8765>.

The server binds to loopback only. Keep it local; do not change the bind address to `0.0.0.0`.

The interface supports:
- Create an article, only while fewer than three exist.
- Read all saved articles.
- Edit an existing article.
- Delete an article.
- Markdown content.
- Friendly validation: if a save fails, the form keeps what you typed.
- Unique article URLs, even for duplicate titles. Editing an article only changes its URL when the title changes.

The server only answers requests addressed to `127.0.0.1:8765` or `localhost:8765`, which blocks other websites from reaching it through your browser.

Every save encrypts the complete article collection and writes it to `content/articles.enc.json`.

## 4. Preview the static site locally

```bash
python manage.py build
python -m http.server 8000 --directory _site
```

Open <http://127.0.0.1:8000>.

`_site/` is generated output and is ignored by Git.

The generated site includes reading time, readable dates, links between newer and older articles, linkable headings, and automatic dark mode.

Run the tests with:

```bash
python -m unittest tests/test_core.py
```

## 5. Publish to GitHub

1. Create a GitHub repository named `devjournal`.
2. On GitHub Free, make the repository **public** to use GitHub Pages. (You can keep it private only if your plan supports Pages from private repositories.)
3. Add the `DEVJOURNAL_KEY` Actions secret as described above.
4. Push this project to the repository's default branch, normally `main`.
5. In **Settings → Pages**, set **Build and deployment → Source** to **GitHub Actions**.
6. The `Deploy DevJournal` workflow will build and deploy on pushes to `main`.
7. Find the published URL in the repository's **Settings → Pages** or the Actions deployment summary.

For a project repository, the URL is usually `https://YOUR-USERNAME.github.io/devjournal/`.

## 6. Your normal writing workflow

1. Run `python manage.py serve`.
2. Create/edit/delete articles in the local interface.
3. Stop the server with `Ctrl+C`.
4. Commit and push the changed `content/articles.enc.json`.
5. GitHub Actions decrypts it using the Actions secret, builds static HTML, and deploys the site.

Do not commit generated `_site/` files or the local key.

## Security model and limitations

- Encryption: AES-256-GCM (authenticated encryption).
- A fresh random 96-bit nonce is generated for each save.
- The encryption key is a base64-encoded 32-byte value.
- The key is stored locally in `.devjournal.key` and in GitHub Actions as `DEVJOURNAL_KEY`.
- The static website contains decrypted article text and is public.
- Anyone who can read the published site can read the articles.
- Anyone who obtains both the encrypted repository content and the key can decrypt it.
- Git history retains old encrypted versions. Treat the key as long-lived secret material and rotate it if exposed.
- This local UI is intended for the machine owner, not as an internet-facing CMS.

## GitHub contribution streak note

A Pages deployment or scheduled workflow does not guarantee a personal contribution. A qualifying commit must be attributed to an email associated with your GitHub account and meet GitHub's contribution graph rules. Workflow bot commits are not automatically your personal commits. Keep your existing issue-update workflow separate until its behavior has been checked.

## Troubleshooting

**`Missing encryption key`**: run `python manage.py init-key` locally. For Actions, confirm the repository secret is named exactly `DEVJOURNAL_KEY`.

**`InvalidTag` / decryption failure**: the key does not match the encrypted content, or the file was altered. Restore the matching key or a matching encrypted backup.

**Pages workflow succeeds but site is not enabled**: set Pages source to **GitHub Actions** in repository settings.

**No articles yet**: the generator creates a valid empty homepage.
