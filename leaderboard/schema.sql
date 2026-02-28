-- =============================================================
-- Leaderboard Schema — Class_D_Amp_2025
-- Optimized for fast leaderboard reads with covering indexes.
-- =============================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------
-- users: one row per participant
-- ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT    NOT NULL UNIQUE,
    avatar_url TEXT    NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT (strftime('%s', 'now'))  -- Unix epoch
);

-- Fast look-up by username (login / display purposes)
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users (username);

-- ---------------------------------------------------------
-- scores: one row per scoring event
-- Each row records a discrete achievement / score entry.
-- ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS scores (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    points      INTEGER NOT NULL DEFAULT 0 CHECK (points >= 0),
    category    TEXT    NOT NULL DEFAULT 'general',   -- e.g. 'simulation', 'design', 'general'
    achieved_at INTEGER NOT NULL DEFAULT (strftime('%s', 'now'))  -- Unix epoch
);

-- Covering index for the leaderboard query:
--   SELECT user_id, SUM(points) … WHERE achieved_at BETWEEN … ORDER BY SUM DESC
CREATE INDEX IF NOT EXISTS idx_scores_user_achieved ON scores (user_id, achieved_at, points);

-- Index to support time-window filtering efficiently
CREATE INDEX IF NOT EXISTS idx_scores_achieved_at ON scores (achieved_at);
