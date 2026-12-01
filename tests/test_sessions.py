"""Two browsers must never see or clear each other's usage data."""
from fastapi.testclient import TestClient

from tokenlens.server import make_app


def test_sessions_are_isolated(tmp_path):
    app = make_app(str(tmp_path))
    a, b = TestClient(app), TestClient(app)
    a.get("/")
    b.get("/")

    a.post("/api/demo")
    assert a.get("/api/dashboard").json()["summary"]["events"] > 0

    # session B sees none of A's data
    db_b = b.get("/api/dashboard").json()
    assert db_b["summary"]["events"] == 0

    # B loads its own demo data; clearing A must leave B intact
    b.post("/api/demo")
    a.post("/api/clear")
    assert a.get("/api/dashboard").json()["summary"]["events"] == 0
    assert b.get("/api/dashboard").json()["summary"]["events"] > 0
