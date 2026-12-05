import io
import os
import sqlite3
import tempfile
import unittest

_tmp = tempfile.TemporaryDirectory()
os.environ["FILE_SHARE_DB"] = os.path.join(_tmp.name, "test.db")
os.environ["FILE_SHARE_DIR"] = os.path.join(_tmp.name, "uploads")

from app import app, init_db  # noqa: E402


class FileShareTests(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()
        init_db()
        with sqlite3.connect(os.environ["FILE_SHARE_DB"]) as connection:
            connection.execute("DELETE FROM files")

    def upload(self, content=b"hello world", name="hello.txt", minutes="60"):
        return self.client.post(
            "/api/upload",
            data={"file": (io.BytesIO(content), name), "minutes": minutes},
            content_type="multipart/form-data",
        )

    def test_upload_and_download(self):
        created = self.upload()
        self.assertEqual(created.status_code, 201)
        body = created.get_json()
        self.assertEqual(body["name"], "hello.txt")
        self.assertEqual(body["size"], 11)

        download = self.client.get("/d/" + body["id"])
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.data, b"hello world")

    def test_download_increments_counter(self):
        file_id = self.upload().get_json()["id"]
        self.client.get("/d/" + file_id)
        listing = self.client.get("/api/files").get_json()
        self.assertEqual(listing[0]["downloads"], 1)

    def test_expired_link_returns_410(self):
        file_id = self.upload(minutes="0").get_json()["id"]
        response = self.client.get("/d/" + file_id)
        self.assertEqual(response.status_code, 410)

    def test_delete_removes_file(self):
        file_id = self.upload().get_json()["id"]
        self.assertEqual(self.client.delete("/api/files/" + file_id).status_code, 204)
        self.assertEqual(self.client.get("/d/" + file_id).status_code, 404)

    def test_missing_file_is_rejected(self):
        response = self.client.post("/api/upload", data={}, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 400)

    def test_empty_file_is_rejected(self):
        response = self.upload(content=b"")
        self.assertEqual(response.status_code, 400)

    def test_unknown_download_404(self):
        self.assertEqual(self.client.get("/d/nope").status_code, 404)


if __name__ == "__main__":
    unittest.main()