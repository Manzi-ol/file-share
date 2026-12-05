#!/usr/bin/env python3
"""Expiring file sharing with Flask.

Project #34 - Manzi's 100 GitHub Projects Roadmap
"""
from __future__ import annotations

import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import (
    Flask,
    g,
    jsonify,
    render_template,
    request,
    send_file,
)

DB_PATH = Path(os.environ.get("FILE_SHARE_DB", "files.db"))
UPLOAD_DIR = Path(os.environ.get("FILE_SHARE_DIR", "uploads"))
MAX_BYTES = 25 * 1024 * 1024

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exception=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS files (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                stored TEXT NOT NULL,
                size INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                downloads INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def serialize(row: sqlite3.Row, base_url: str) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "size": row["size"],
        "expires_at": row["expires_at"],
        "downloads": row["downloads"],
        "url": f"{base_url}/d/{row['id']}",
    }


def cleanup_expired(connection: sqlite3.Connection) -> None:
    now = datetime.now(timezone.utc)
    rows = connection.execute("SELECT id, stored, expires_at FROM files").fetchall()
    for row in rows:
        if datetime.fromisoformat(row["expires_at"]) <= now:
            try:
                (UPLOAD_DIR / row["stored"]).unlink(missing_ok=True)
            finally:
                connection.execute("DELETE FROM files WHERE id = ?", (row["id"],))
    connection.commit()


@app.get("/")
def index():
    return render_template("index.html", max_mb=MAX_BYTES // (1024 * 1024))


@app.get("/api/files")
def list_files():
    connection = get_db()
    cleanup_expired(connection)
    rows = connection.execute("SELECT * FROM files ORDER BY created_at DESC").fetchall()
    return jsonify([serialize(row, request.host_url.rstrip("/")) for row in rows])


@app.post("/api/upload")
def upload():
    file = request.files.get("file")
    if file is None or not file.filename:
        return jsonify(error="No file provided"), 400

    try:
        minutes = int(request.form.get("minutes", "60"))
    except ValueError:
        return jsonify(error="minutes must be a number"), 400
    minutes = max(0, min(minutes, 7 * 24 * 60))

    file_id = uuid.uuid4().hex
    suffix = Path(file.filename).suffix[:20]
    stored = file_id + suffix
    target = UPLOAD_DIR / stored
    file.save(target)

    size = target.stat().st_size
    if size == 0:
        target.unlink(missing_ok=True)
        return jsonify(error="File is empty"), 400
    if size > MAX_BYTES:
        target.unlink(missing_ok=True)
        return jsonify(error="File is too large"), 413

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    connection = get_db()
    connection.execute(
        "INSERT INTO files (id, name, stored, size, expires_at) VALUES (?, ?, ?, ?, ?)",
        (file_id, file.filename, stored, size, expires_at.isoformat()),
    )
    connection.commit()

    row = connection.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    return jsonify(serialize(row, request.host_url.rstrip("/"))), 201


@app.get("/d/<file_id>")
def download(file_id: str):
    connection = get_db()
    row = connection.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    if row is None:
        return jsonify(error="Not found"), 404

    if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
        (UPLOAD_DIR / row["stored"]).unlink(missing_ok=True)
        connection.execute("DELETE FROM files WHERE id = ?", (file_id,))
        connection.commit()
        return jsonify(error="This link has expired"), 410

    connection.execute("UPDATE files SET downloads = downloads + 1 WHERE id = ?", (file_id,))
    connection.commit()

    return send_file(
        UPLOAD_DIR / row["stored"],
        as_attachment=True,
        download_name=row["name"],
        max_age=0,
    )


@app.delete("/api/files/<file_id>")
def delete(file_id: str):
    connection = get_db()
    row = connection.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    if row is None:
        return jsonify(error="Not found"), 404
    (UPLOAD_DIR / row["stored"]).unlink(missing_ok=True)
    connection.execute("DELETE FROM files WHERE id = ?", (file_id,))
    connection.commit()
    return "", 204


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error=f"File exceeds the {MAX_BYTES // (1024 * 1024)} MB limit"), 413


init_db()

if __name__ == "__main__":
    app.run(debug=True)