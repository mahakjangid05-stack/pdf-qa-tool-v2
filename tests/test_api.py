from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_status_ok():
    r = client.get("/status/")
    assert r.status_code == 200


def test_missing_api_key_returns_401():
    r = client.post("/ask/", json={"question": "hi"})
    assert r.status_code == 401


def test_duplicate_upload(headers, sample_pdf):
    client.post("/upload-pdf/", files=sample_pdf, headers=headers)
    r = client.post("/upload-pdf/", files=sample_pdf, headers=headers)
    assert "duplicate" in r.text.lower()
