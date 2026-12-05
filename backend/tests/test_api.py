"""End-to-end through the API with the offline demo OCR provider."""

import os
import tempfile
import time

import cv2
import numpy as np

_tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{_tmp}/t.db", LOCAL_STORAGE_DIR=f"{_tmp}/up", OCR_PROVIDER="demo",
                  SUPABASE_URL="", OPENAI_API_KEY="")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def _sheet_jpeg() -> bytes:
    img = np.full((1200, 1700, 3), 235, np.uint8)
    for y in range(100, 1150, 60):
        cv2.line(img, (50, y), (1650, y), (40, 40, 40), 2)
    return cv2.imencode(".jpg", img)[1].tobytes()


def test_full_flow():
    with TestClient(app) as c:
        tpl = c.get("/api/templates").json()[0]
        dest = c.get("/api/destinations").json()[0]
        r = c.post("/api/batches", data={"name": "Demo", "template_id": tpl["id"], "destination_id": dest["id"],
                                          "header": '{"venue": "Test venue"}'},
                   files=[("files", ("sheet.jpg", _sheet_jpeg(), "image/jpeg"))])
        assert r.status_code == 200, r.text
        bid = r.json()["id"]
        for _ in range(50):
            data = c.get(f"/api/batches/{bid}").json()
            if data["batch"]["status"] != "processing" and data["batch"]["status"] != "uploaded":
                break
            time.sleep(0.1)
        assert data["batch"]["status"] == "review", data
        assert data["stats"]["total"] >= 8
        assert data["stats"]["needs_review"] >= 1
        assert data["batch"]["header"]["venue"] == "Test venue"  # user value wins over OCR

        flagged = next(r for r in data["records"] if r["needs_review"])
        fixed = c.patch(f"/api/records/{flagged['id']}", json={"values": {"phone": "08031234567", "sex": "f", "age": "33"}}).json()
        assert fixed["cells"]["sex"]["value"] == "Female" and fixed["cells"]["phone"]["edited"]

        v = c.post(f"/api/batches/{bid}/verify", json={"all_clean": True}).json()
        assert v["verified"] >= 1

        prev = c.get(f"/api/batches/{bid}/preview").json()
        assert prev["rows"][0]["values"]["client_name"]

        x = c.get(f"/api/batches/{bid}/export?format=xlsx")
        assert x.status_code == 200 and x.content[:2] == b"PK"
        csv = c.get(f"/api/batches/{bid}/export?format=csv")
        assert "Client Name" in csv.text

        img = c.get(f"/api/pages/{data['pages'][0]['id']}/image")
        assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
