# File Share

> Project #34 - [Manzi's 100 GitHub Projects Roadmap](https://github.com/Manzi-ol)

Upload a file and get a short link that expires. Useful for moving files between
your own devices without a cloud account.

## Features

- Drag-free, simple upload form
- Expiring links: 5 minutes, 1 hour, 1 day or 7 days
- Download counter per file
- 25 MB upload limit (configurable in code)
- Random IDs, so links cannot be guessed
- Delete files before they expire
- Files stored on disk under random names; original names are kept only in SQLite
- Expired files return HTTP 410 and are cleaned up on the next list request

## Install and run

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate      # macOS / Linux
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000.

## API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/files` | List active uploads |
| `POST` | `/api/upload` | Multipart `file` + optional `minutes` |
| `GET` | `/d/<id>` | Download |
| `DELETE` | `/api/files/<id>` | Delete early |

## How expiry works

Each upload stores an ISO timestamp in UTC. On download the app compares it with
the current time:

```python
expires_at = datetime.now(timezone.utc) + timedelta(minutes=minutes)
if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
    return jsonify(error="This link has expired"), 410
```

## Test

```bash
python -m unittest -v
```

The tests use a temporary database and upload folder, and cover upload,
download, expiry, size limits and deletion.

## Layout

| File | Purpose |
|------|---------|
| `app.py` | Upload, download, expiry and cleanup |
| `templates/index.html` | UI |
| `static/style.css` | Styling |
| `test_app.py` | API tests |

---

Built by [Manzi](https://github.com/Manzi-ol) - Phase 2: Real Projects.

## Deploy

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Manzi-ol/file-share)

The repo ships a `render.yaml` blueprint, a `Procfile`, and a `Dockerfile`, so it can run on any container host:

```bash
docker build -t file-share .
docker run -p 8000:8000 -e PORT=8000 file-share
```
