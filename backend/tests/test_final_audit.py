import os
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app
from app.core.config import settings
from app.database.session import SessionLocal
from app.models.prediction import Prediction
from app.models.news_dataset import NewsDataset


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_all_core_get_endpoints_and_cors(client):
    origin = "https://news-detector.vercel.app"
    for path in ["/", "/api/health", "/api/dashboard", "/api/history", "/api/model/metrics", "/api/model/info", "/api/dataset/stats", "/api/live-news?limit=5"]:
        r = client.get(path, headers={"Origin": origin})
        assert r.status_code == 200, (path, r.status_code, r.text)
        assert r.headers.get("access-control-allow-origin") == origin, (path, r.headers)


def test_cors_preflight_options(client):
    for origin in ["https://news-detector.vercel.app", "http://localhost:5173"]:
        r = client.options(
            "/api/predict",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == origin


def test_admin_auth_and_protection(client):
    assert client.get("/api/admin/overview").status_code == 403
    assert client.post("/api/model/admin/retrain").status_code == 403
    assert client.post("/api/admin/news/refresh").status_code == 403
    assert client.post("/api/admin/model/rollback").status_code == 403

    r = client.get("/api/admin/overview", headers={"x-admin-key": settings.ADMIN_RETRAIN_KEY})
    assert r.status_code == 200
    d = r.json()
    assert d["verified_training_samples"] >= 251
    assert d["total_news_articles"] > 0


def test_database_prediction_persistence_and_history_lookup(client):
    unique_headline = "Audit Verification Check Municipal Water Quality Report"
    r = client.post("/api/predict", json={"headline": unique_headline, "content": "City engineers published the annual water quality inspection results."})
    assert r.status_code == 200

    h = client.get(f"/api/history?search=Municipal Water Quality Report")
    assert h.status_code == 200
    items = h.json()["items"]
    assert any(it["headline"] == unique_headline for it in items)

    first_id = items[0]["id"]
    single = client.get(f"/api/history/{first_id}")
    assert single.status_code == 200
    assert single.json()["id"] == first_id

    assert client.get("/api/history/99999999").status_code == 404

    # Clean up synthetic test row from predictions table
    db = SessionLocal()
    try:
        db.query(Prediction).filter(Prediction.headline == unique_headline).delete()
        db.commit()
    finally:
        db.close()


def test_database_dataset_sample_duplicate_rejection(client):
    title = "Audit Test Verified Sample For Duplicate Check"
    payload = {
        "title": title,
        "text": "Verified editorial report created for automated duplicate-rejection testing.",
        "label": 0,
        "subject": "Technology",
        "source_dataset": "AuditTest",
    }
    r1 = client.post("/api/admin/dataset/sample", json=payload, headers={"x-admin-key": settings.ADMIN_RETRAIN_KEY})
    assert r1.status_code == 200
    r2 = client.post("/api/admin/dataset/sample", json=payload, headers={"x-admin-key": settings.ADMIN_RETRAIN_KEY})
    assert r2.status_code == 409

    # Clean up test sample so production dataset remains untouched
    db = SessionLocal()
    try:
        db.query(NewsDataset).filter(NewsDataset.title == title).delete()
        db.commit()
    finally:
        db.close()


def test_oversized_input_rejected(client):
    r = client.post("/api/predict", json={"headline": "A" * 50001, "content": ""})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "case_name,headline,content,expected_status,allowed_verdicts",
    [
        ("empty_input", "", "", 422, None),
        ("very_short_text", "News", "", 200, {"UNVERIFIED"}),
        ("long_article", "Global Research Consortium Validates Renewable Energy Storage", "International researchers published experimental results on solid-state energy storage. " * 25, 200, {"REAL NEWS", "UNVERIFIED"}),
        ("political_claim", "Parliament passes new digital privacy legislation", "Lawmakers approved the bipartisan digital privacy framework after committee review.", 200, {"REAL NEWS", "UNVERIFIED"}),
        ("tech_news", "Intel says its new hyper-threading bug won't be fixed", "Hardware engineers confirmed the silicon erratum affects specific processor generations.", 200, {"REAL NEWS", "UNVERIFIED"}),
        ("sports_news", "Michigan fires Whittingham after 6-6 season", "University athletics leadership announced a coaching change following the bowl loss.", 200, {"REAL NEWS", "UNVERIFIED"}),
        ("health_claim_misleading", "SHOCKING SECRET MIRACLE CURE DOCTORS DONT WANT YOU TO KNOW!!!", "Big Pharma suppressed this garlic trick that cures all diseases overnight!!", 200, {"MISLEADING NEWS", "FAKE NEWS", "UNVERIFIED"}),
        ("breaking_unverified", "Unconfirmed power outage reported in remote Zorblaxian valley", "Residents in a remote valley reported brief power fluctuations.", 200, {"UNVERIFIED"}),
    ],
)
def test_diverse_news_detection_inputs(client, case_name, headline, content, expected_status, allowed_verdicts):
    r = client.post("/api/predict", json={"headline": headline, "content": content})
    assert r.status_code == expected_status, (case_name, r.status_code, r.text)
    if expected_status == 200:
        d = r.json()
        assert d["final_verdict"] in allowed_verdicts, (case_name, d["final_verdict"])
