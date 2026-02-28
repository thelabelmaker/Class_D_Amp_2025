"""
Leaderboard API — Class_D_Amp_2025
====================================
Flask application that exposes a read/write REST API backed by SQLite.

Endpoints
---------
GET  /api/leaderboard          — paginated leaderboard (JSON)
POST /api/users                — create a user
POST /api/scores               — record a score event
GET  /                         — serves the HTML frontend
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from flask import Flask, Response, abort, g, jsonify, render_template, request

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).parent
DB_PATH = Path(os.environ.get("LEADERBOARD_DB", BASE_DIR / "leaderboard.db"))
SCHEMA_PATH = BASE_DIR / "schema.sql"

PAGE_SIZE_DEFAULT = 20
PAGE_SIZE_MAX = 100

# Time-interval helpers (seconds before *now*)
TIME_INTERVALS: dict[str, int | None] = {
    "daily": 86_400,
    "weekly": 7 * 86_400,
    "monthly": 30 * 86_400,
    "all": None,
}

app = Flask(__name__)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------


def get_db() -> sqlite3.Connection:
    """Return the per-request database connection."""
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exc: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Apply schema.sql to a fresh database."""
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA_PATH.read_text())
        db.commit()


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def _paginate_params() -> tuple[int, int]:
    """Parse and validate ?page= and ?per_page= query parameters."""
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = min(PAGE_SIZE_MAX, max(1, int(request.args.get("per_page", PAGE_SIZE_DEFAULT))))
    except (TypeError, ValueError):
        per_page = PAGE_SIZE_DEFAULT
    return page, per_page


# ---------------------------------------------------------------------------
# Routes — frontend
# ---------------------------------------------------------------------------


@app.get("/")
def index() -> str:
    return render_template("index.html")


# ---------------------------------------------------------------------------
# Routes — API
# ---------------------------------------------------------------------------


@app.get("/api/leaderboard")
def api_leaderboard() -> Response:
    """
    Return a paginated leaderboard ranked by total points.

    Query parameters
    ----------------
    interval : str   — 'daily' | 'weekly' | 'monthly' | 'all'  (default 'all')
    page     : int   — 1-based page number                      (default 1)
    per_page : int   — entries per page, max 100                (default 20)
    """
    interval_key = request.args.get("interval", "all").lower()
    if interval_key not in TIME_INTERVALS:
        abort(400, description=f"Invalid interval '{interval_key}'. Choose from: {list(TIME_INTERVALS)}")

    seconds_back = TIME_INTERVALS[interval_key]
    page, per_page = _paginate_params()
    offset = (page - 1) * per_page

    db = get_db()

    if seconds_back is None:
        where_clause = ""
        params: tuple = ()
    else:
        cutoff = int(time.time()) - seconds_back
        where_clause = "WHERE s.achieved_at >= ?"
        params = (cutoff,)

    # Main leaderboard query — uses idx_scores_user_achieved covering index.
    query = f"""
        SELECT
            u.id        AS user_id,
            u.username,
            u.avatar_url,
            SUM(s.points) AS total_points,
            ROW_NUMBER() OVER (ORDER BY SUM(s.points) DESC) AS rank
        FROM users u
        JOIN scores s ON s.user_id = u.id
        {where_clause}
        GROUP BY u.id
        ORDER BY total_points DESC
        LIMIT ? OFFSET ?
    """
    rows = db.execute(query, params + (per_page, offset)).fetchall()

    # Count total ranked users for pagination metadata
    count_query = f"""
        SELECT COUNT(DISTINCT s.user_id) AS total
        FROM scores s
        {where_clause}
    """
    total = db.execute(count_query, params).fetchone()["total"]

    return jsonify(
        {
            "interval": interval_key,
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": max(1, -(-total // per_page)),  # ceiling division
            "leaderboard": [_row_to_dict(r) for r in rows],
        }
    )


@app.post("/api/users")
def api_create_user() -> Response:
    """
    Create a new user.

    JSON body
    ---------
    username   : str  (required, unique)
    avatar_url : str  (optional)
    """
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    if not username:
        abort(400, description="'username' is required.")
    avatar_url = (data.get("avatar_url") or "").strip()

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, avatar_url) VALUES (?, ?)",
            (username, avatar_url),
        )
        db.commit()
    except sqlite3.IntegrityError:
        abort(409, description=f"Username '{username}' already exists.")

    user = _row_to_dict(db.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone())
    return jsonify(user), 201


@app.post("/api/scores")
def api_add_score() -> Response:
    """
    Record a score event for a user.

    JSON body
    ---------
    user_id  : int  (required)
    points   : int  (required, ≥ 0)
    category : str  (optional, default 'general')
    """
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    points = data.get("points")

    if user_id is None:
        abort(400, description="'user_id' is required.")
    if points is None:
        abort(400, description="'points' is required.")
    try:
        user_id = int(user_id)
        points = int(points)
    except (TypeError, ValueError):
        abort(400, description="'user_id' and 'points' must be integers.")
    if points < 0:
        abort(400, description="'points' must be >= 0.")

    category = (data.get("category") or "general").strip()
    db = get_db()

    # Verify user exists
    if db.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
        abort(404, description=f"User {user_id} not found.")

    cur = db.execute(
        "INSERT INTO scores (user_id, points, category) VALUES (?, ?, ?)",
        (user_id, points, category),
    )
    db.commit()

    score = _row_to_dict(db.execute("SELECT * FROM scores WHERE id = ?", (cur.lastrowid,)).fetchone())
    return jsonify(score), 201


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(409)
def handle_error(e) -> Response:
    return jsonify(error=str(e.description)), e.code


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    if not DB_PATH.exists():
        init_db()
    app.run(debug=False, port=5000)
