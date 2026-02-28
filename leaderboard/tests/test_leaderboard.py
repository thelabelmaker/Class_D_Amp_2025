"""
Tests for the leaderboard Flask API.
Run with:  python -m pytest leaderboard/tests/ -v
"""

import json
import time
import pytest

# Add the leaderboard package to sys.path so app can be imported
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import app as leaderboard_app  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path):
    """Create a test client backed by a temporary in-memory-like SQLite DB."""
    db_file = tmp_path / "test.db"
    leaderboard_app.app.config["TESTING"] = True
    leaderboard_app.DB_PATH = db_file

    with leaderboard_app.app.app_context():
        leaderboard_app.init_db()

    with leaderboard_app.app.test_client() as c:
        yield c


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def create_user(client, username, avatar_url=""):
    return client.post(
        "/api/users",
        json={"username": username, "avatar_url": avatar_url},
    )


def add_score(client, user_id, points, category="general"):
    return client.post(
        "/api/scores",
        json={"user_id": user_id, "points": points, "category": category},
    )


# ---------------------------------------------------------------------------
# User creation
# ---------------------------------------------------------------------------

class TestCreateUser:
    def test_create_user_success(self, client):
        res = create_user(client, "alice")
        assert res.status_code == 201
        data = res.get_json()
        assert data["username"] == "alice"
        assert "id" in data

    def test_create_user_with_avatar(self, client):
        res = create_user(client, "bob", "https://example.com/avatar.png")
        assert res.status_code == 201
        assert res.get_json()["avatar_url"] == "https://example.com/avatar.png"

    def test_create_user_duplicate(self, client):
        create_user(client, "carol")
        res = create_user(client, "carol")
        assert res.status_code == 409

    def test_create_user_missing_username(self, client):
        res = client.post("/api/users", json={})
        assert res.status_code == 400

    def test_create_user_empty_username(self, client):
        res = client.post("/api/users", json={"username": "  "})
        assert res.status_code == 400


# ---------------------------------------------------------------------------
# Score addition
# ---------------------------------------------------------------------------

class TestAddScore:
    def test_add_score_success(self, client):
        uid = create_user(client, "dave").get_json()["id"]
        res = add_score(client, uid, 100)
        assert res.status_code == 201
        data = res.get_json()
        assert data["points"] == 100
        assert data["user_id"] == uid

    def test_add_score_negative_points(self, client):
        uid = create_user(client, "eve").get_json()["id"]
        res = add_score(client, uid, -5)
        assert res.status_code == 400

    def test_add_score_missing_user(self, client):
        res = add_score(client, 9999, 50)
        assert res.status_code == 404

    def test_add_score_missing_user_id(self, client):
        res = client.post("/api/scores", json={"points": 10})
        assert res.status_code == 400

    def test_add_score_missing_points(self, client):
        uid = create_user(client, "frank").get_json()["id"]
        res = client.post("/api/scores", json={"user_id": uid})
        assert res.status_code == 400

    def test_add_score_zero_points(self, client):
        uid = create_user(client, "grace").get_json()["id"]
        res = add_score(client, uid, 0)
        assert res.status_code == 201


# ---------------------------------------------------------------------------
# Leaderboard endpoint
# ---------------------------------------------------------------------------

class TestLeaderboard:
    def _seed(self, client):
        """Seed three users with different total scores."""
        alice = create_user(client, "alice").get_json()["id"]
        bob   = create_user(client, "bob").get_json()["id"]
        carol = create_user(client, "carol").get_json()["id"]
        add_score(client, alice, 300)
        add_score(client, alice, 200)   # alice total = 500
        add_score(client, bob,   400)   # bob   total = 400
        add_score(client, carol, 150)   # carol total = 150
        return alice, bob, carol

    def test_leaderboard_order(self, client):
        self._seed(client)
        res = client.get("/api/leaderboard?interval=all")
        assert res.status_code == 200
        lb = res.get_json()["leaderboard"]
        scores = [e["total_points"] for e in lb]
        assert scores == sorted(scores, reverse=True)

    def test_leaderboard_rank_field(self, client):
        self._seed(client)
        lb = client.get("/api/leaderboard").get_json()["leaderboard"]
        assert lb[0]["rank"] == 1
        assert lb[1]["rank"] == 2
        assert lb[2]["rank"] == 3

    def test_leaderboard_user_fields(self, client):
        self._seed(client)
        lb = client.get("/api/leaderboard").get_json()["leaderboard"]
        entry = lb[0]
        assert "username"     in entry
        assert "avatar_url"   in entry
        assert "total_points" in entry
        assert "rank"         in entry

    def test_leaderboard_empty(self, client):
        res = client.get("/api/leaderboard")
        assert res.status_code == 200
        data = res.get_json()
        assert data["leaderboard"] == []
        assert data["total"] == 0

    def test_leaderboard_pagination(self, client):
        # Create 5 users
        for i in range(5):
            uid = create_user(client, f"user{i}").get_json()["id"]
            add_score(client, uid, (i + 1) * 10)
        res = client.get("/api/leaderboard?per_page=2&page=1")
        data = res.get_json()
        assert len(data["leaderboard"]) == 2
        assert data["total_pages"] == 3  # ceil(5/2)

    def test_leaderboard_invalid_interval(self, client):
        res = client.get("/api/leaderboard?interval=badvalue")
        assert res.status_code == 400

    def test_leaderboard_daily_interval(self, client):
        """Scores recorded now should appear under daily filter."""
        uid = create_user(client, "dana").get_json()["id"]
        add_score(client, uid, 99)
        res = client.get("/api/leaderboard?interval=daily")
        assert res.status_code == 200
        lb = res.get_json()["leaderboard"]
        assert any(e["username"] == "dana" for e in lb)

    def test_leaderboard_weekly_interval(self, client):
        uid = create_user(client, "eli").get_json()["id"]
        add_score(client, uid, 77)
        res = client.get("/api/leaderboard?interval=weekly")
        assert res.status_code == 200
        lb = res.get_json()["leaderboard"]
        assert any(e["username"] == "eli" for e in lb)

    def test_leaderboard_page_defaults(self, client):
        res = client.get("/api/leaderboard")
        data = res.get_json()
        assert data["page"] == 1
        assert data["per_page"] == 20


# ---------------------------------------------------------------------------
# Frontend route
# ---------------------------------------------------------------------------

class TestFrontend:
    def test_index_returns_html(self, client):
        res = client.get("/")
        assert res.status_code == 200
        assert b"Leaderboard" in res.data
