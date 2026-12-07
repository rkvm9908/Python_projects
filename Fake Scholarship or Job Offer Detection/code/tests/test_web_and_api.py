import re

from app import create_app
from app.models import Analysis
from tests.conftest import TestConfig

SCAM = ("Dear candidate, pay Rs 1,500 registration fee on UPI 9876543210 to confirm your joining. "
        "No interview, 100% guaranteed job. Contact only on WhatsApp. Hurry, limited seats!")
OK = ("Hi Meera, thank you for applying for the Backend Developer role. We would like to schedule an interview "
      "on Wednesday at 11:00 AM IST via Google Meet. Please confirm your availability.")


def test_pages_load(client):
    for path in ("/", "/history", "/about", "/healthz"):
        assert client.get(path).status_code == 200


def test_analyze_saves_and_redirects_to_result(client):
    r = client.post("/analyze", data={"text": SCAM, "save": "on"})
    assert r.status_code == 302
    page = client.get(r.headers["Location"])
    assert page.status_code == 200 and b"High risk" in page.data


def test_analyze_without_saving_renders_directly(client, app):
    r = client.post("/analyze", data={"text": OK})
    assert r.status_code == 200 and b"Low risk" in r.data
    with app.app_context():
        assert Analysis.query.count() == 0


def test_short_text_rejected_with_message(client):
    r = client.post("/analyze", data={"text": "Job offer"})
    assert r.status_code == 422 and b"at least 5 words" in r.data


def test_too_long_text_rejected(client):
    r = client.post("/analyze", data={"text": "word " * 5000})
    assert r.status_code == 422


def test_history_is_private_per_browser(app):
    a, b = app.test_client(), app.test_client()
    loc = a.post("/analyze", data={"text": SCAM, "save": "on"}).headers["Location"]
    assert b"High risk" in a.get(loc).data
    assert b.get(loc).status_code == 404               # another visitor cannot open it
    assert b"Nothing saved yet" in b.get("/history").data
    assert b"registration fee" in a.get("/history").data


def test_delete_one_and_clear_all(client):
    loc = client.post("/analyze", data={"text": SCAM, "save": "on"}).headers["Location"]
    aid = loc.rsplit("/", 1)[1]
    assert client.post(f"/result/{aid}/delete").status_code == 302
    assert client.get(loc).status_code == 404
    client.post("/analyze", data={"text": SCAM, "save": "on"})
    client.post("/history/clear")
    assert b"Nothing saved yet" in client.get("/history").data


def test_user_text_is_html_escaped_in_result(client):
    evil = '<script>alert(1)</script> Pay Rs 1500 registration fee on UPI <img src=x onerror=alert(2)> now please'
    html = client.post("/analyze", data={"text": evil}).get_data(as_text=True)
    assert "<script>alert(1)" not in html and "<img src=x" not in html
    assert "&lt;script&gt;" in html


def test_csrf_enforced_on_forms():
    class Strict(TestConfig):
        WTF_CSRF_ENABLED = True
    c = create_app(Strict).test_client()
    assert c.post("/analyze", data={"text": SCAM}).status_code == 302   # CSRFError -> redirect with flash
    page = c.get("/").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    r = c.post("/analyze", data={"text": OK, "csrf_token": token})
    assert r.status_code == 200 and b"Low risk" in r.data


def test_security_headers(client):
    h = client.get("/").headers
    assert "default-src 'self'" in h["Content-Security-Policy"] and h["X-Content-Type-Options"] == "nosniff"


def test_api_predict_ok(client):
    r = client.post("/api/v1/predict", json={"text": SCAM})
    body = r.get_json()
    assert r.status_code == 200 and body["verdict"] == "high" and body["red_flags"]
    assert set(body) >= {"verdict", "risk_score", "risk_percent", "offer_type", "red_flags", "ml", "model", "disclaimer"}


def test_api_validation(client):
    assert client.post("/api/v1/predict", data="not json", content_type="application/json").status_code == 400
    assert client.post("/api/v1/predict", json=[1, 2]).status_code == 400
    assert client.post("/api/v1/predict", json={"text": ["a", "b"]}).status_code == 400   # used to crash with 500
    assert client.post("/api/v1/predict", json={"text": "hi"}).status_code == 422
    assert client.post("/api/v1/predict", json={"text": "x " * 6000}).status_code == 413


def test_api_key_required_when_configured():
    class Keyed(TestConfig):
        API_KEY = "s3cret"
    c = create_app(Keyed).test_client()
    assert c.post("/api/v1/predict", json={"text": SCAM}).status_code == 401
    assert c.post("/api/v1/predict", json={"text": SCAM}, headers={"X-API-Key": "wrong"}).status_code == 401
    assert c.post("/api/v1/predict", json={"text": SCAM}, headers={"X-API-Key": "s3cret"}).status_code == 200


def test_oversized_body_rejected(client):
    r = client.post("/api/v1/predict", data=b"x" * (70 * 1024), content_type="application/json")
    assert r.status_code == 413 and r.get_json()["error"]["code"]


def test_app_survives_missing_model(tmp_path):
    class NoModel(TestConfig):
        MODEL_PATH = str(tmp_path / "missing.joblib")
    c = create_app(NoModel).test_client()
    r = c.post("/api/v1/predict", json={"text": SCAM}).get_json()
    assert r["ml"]["available"] is False and r["verdict"] in ("high", "suspicious")
    assert b"Model not loaded" in c.get("/about").data
