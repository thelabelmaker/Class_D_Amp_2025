# Leaderboard — SQL Optimization Changelog

## Migration 001 — Initial Schema  (2026-02-28)

### Tables added

| Table    | Columns                                                             |
|----------|---------------------------------------------------------------------|
| `users`  | `id` PK · `username` UNIQUE TEXT · `avatar_url` TEXT · `created_at` INTEGER |
| `scores` | `id` PK · `user_id` FK → users · `points` INTEGER ≥ 0 · `category` TEXT · `achieved_at` INTEGER |

### Indexes added

| Index name                    | Table    | Columns                          | Purpose |
|-------------------------------|----------|----------------------------------|---------|
| `idx_users_username`          | users    | `(username)`                     | O(log n) login / duplicate checks |
| `idx_scores_user_achieved`    | scores   | `(user_id, achieved_at, points)` | Covering index for the leaderboard aggregation query |
| `idx_scores_achieved_at`      | scores   | `(achieved_at)`                  | Fast time-window range scans without user filter |

### Schema design decisions

1. **Integer timestamps** (`achieved_at`, `created_at` stored as Unix epoch `INTEGER`).  
   Avoids string-to-date casting in `WHERE` / `ORDER BY` clauses, saving CPU per row.

2. **Covering index `idx_scores_user_achieved`**.  
   The primary leaderboard query groups by `user_id` and filters by `achieved_at`.
   With columns `(user_id, achieved_at, points)` the index can satisfy the entire
   scan without touching the main table ("index-only scan").

3. **WAL journal mode** (`PRAGMA journal_mode = WAL`).  
   Allows concurrent readers while a write is in progress, keeping the leaderboard
   endpoint responsive under write load.

4. **Foreign-key cascade delete** on `scores.user_id`.  
   Prevents orphaned score rows accumulating when a user is removed.

5. **CHECK constraint** `points >= 0` enforced at the DB layer in addition to API validation.

### Query optimization notes

The leaderboard fetch uses:

```sql
SELECT
    u.id,
    u.username,
    u.avatar_url,
    SUM(s.points)   AS total_points,
    ROW_NUMBER() OVER (ORDER BY SUM(s.points) DESC) AS rank
FROM users u
JOIN scores s ON s.user_id = u.id
WHERE s.achieved_at >= :cutoff   -- absent for "all-time"
GROUP BY u.id
ORDER BY total_points DESC
LIMIT :limit OFFSET :offset
```

- **LIMIT / OFFSET pagination** keeps result sets bounded regardless of table size.
- The `GROUP BY u.id` + `SUM` aggregation is served by `idx_scores_user_achieved`
  without a full table scan.
- For "all-time" queries the `WHERE` clause is omitted, and the entire composite
  index is traversed once per `GROUP BY` group.
