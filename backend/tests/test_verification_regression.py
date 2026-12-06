import sys
import os
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _assert_human_sections(ev):
    he = ev.get("human_explanation")
    assert he is not None
    for key in ["summary", "what_we_found", "why_suspicious", "what_sources_say", "our_conclusion", "ai_analysis"]:
        assert isinstance(he.get(key), str) and len(he[key].strip()) > 15, f"Missing/empty {key}"


def test_exact_bug_pm_modi_death_hoax(client):
    """Scenario 6: Claim contradicted by reliable sources (Modi death hoax)."""
    res = client.post(
        "/api/predict",
        json={"headline": "PM had been died before 4 year PM Modi", "content": ""},
    )
    assert res.status_code == 200
    data = res.json()
    ev = data["evidence_verification"]
    assert data["final_verdict"] == "FAKE NEWS"
    assert ev["assessment"] == "Contradicted by Available Evidence"
    assert len(ev["conflicting_sources"]) >= 1
    _assert_human_sections(ev)


@pytest.mark.parametrize(
    "claim",
    [
        "Elon Musk died 3 years ago in a rocket crash",
        "Taylor Swift passed away in 2022",
        "Donald Trump died before 2 years",
    ],
)
def test_other_public_figure_death_hoaxes(client, claim):
    """General death-hoax detection across multiple public figures."""
    res = client.post("/api/predict", json={"headline": claim, "content": ""})
    assert res.status_code == 200
    data = res.json()
    ev = data["evidence_verification"]
    assert data["final_verdict"] == "FAKE NEWS", (claim, data["final_verdict"], ev)
    assert ev["assessment"] == "Contradicted by Available Evidence"
    assert len(ev["conflicting_sources"]) >= 1
    _assert_human_sections(ev)


def test_unverified_claim_never_marked_real(client):
    """Scenario 5: Unverified claim with no supporting evidence must return UNVERIFIED / MISLEADING NEWS."""
    res = client.post(
        "/api/predict",
        json={
            "headline": "Zorblaxian Quantum Apples Found in Atlantis Crater",
            "content": "Local researchers in a fictional crater reported finding glowing apples.",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["final_verdict"] in ("UNVERIFIED", "MISLEADING NEWS")
    assert data["final_verdict"] != "REAL NEWS"
    _assert_human_sections(data["evidence_verification"])


def test_fabricated_sensational_claim(client):
    """Scenario 2 & 3: Completely fabricated/misleading sensational claim."""
    res = client.post(
        "/api/predict",
        json={
            "headline": "SHOCKING SECRET MIRACLE CURE DOCTORS DONT WANT YOU TO KNOW!!!",
            "content": "Big Pharma suppressed this simple garlic and salt trick that cures all diseases in 48 hours overnight!!",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["final_verdict"] in ("FAKE NEWS", "MISLEADING NEWS", "UNVERIFIED")
    assert data["final_verdict"] != "REAL NEWS"
    _assert_human_sections(data["evidence_verification"])


def test_outdated_historical_news_claim(client):
    """Scenario 4: Outdated historical news claim is not falsely flagged as a death hoax."""
    res = client.post(
        "/api/predict",
        json={"headline": "Queen Elizabeth II died in September 2022", "content": ""},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["final_verdict"] != "FAKE NEWS", data
    _assert_human_sections(data["evidence_verification"])


def test_genuine_recent_news_article(client):
    """Scenario 1: Genuine news article corroborated by recent sources."""
    r_live = client.get("/api/live-news?limit=3")
    assert r_live.status_code == 200
    arts = r_live.json().get("articles", [])
    assert len(arts) > 0
    art = arts[0]
    res = client.post(
        "/api/predict",
        json={"headline": art["title"], "content": art.get("description") or art["title"]},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["final_verdict"] in ("REAL NEWS", "UNVERIFIED")
    _assert_human_sections(data["evidence_verification"])
