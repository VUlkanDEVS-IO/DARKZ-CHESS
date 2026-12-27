-- DARKZ CHESS BUILD003: additive rating, game history and social schema.
-- This migration preserves BUILD001/BUILD002 identity and session rows.
-- Apply to staging first; it has not been applied to production.

CREATE TABLE IF NOT EXISTS user_ratings (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  pool TEXT NOT NULL CHECK (pool IN ('rapid')),
  rating INTEGER NOT NULL DEFAULT 1200 CHECK (rating >= 0),
  rated_games INTEGER NOT NULL DEFAULT 0 CHECK (rated_games >= 0),
  wins INTEGER NOT NULL DEFAULT 0 CHECK (wins >= 0),
  draws INTEGER NOT NULL DEFAULT 0 CHECK (draws >= 0),
  losses INTEGER NOT NULL DEFAULT 0 CHECK (losses >= 0),
  peak_rating INTEGER NOT NULL DEFAULT 1200 CHECK (peak_rating >= rating),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, pool)
);

CREATE TABLE IF NOT EXISTS finished_games (
  game_id TEXT PRIMARY KEY,
  white_id TEXT NOT NULL REFERENCES users(id),
  black_id TEXT NOT NULL REFERENCES users(id),
  white_name TEXT NOT NULL,
  black_name TEXT NOT NULL,
  result TEXT NOT NULL CHECK (result IN ('1-0', '0-1', '1/2-1/2')),
  result_reason TEXT NOT NULL,
  mode TEXT NOT NULL CHECK (mode IN ('ranked', 'casual', 'friend_challenge')),
  pool TEXT CHECK (pool IS NULL OR pool = 'rapid'),
  base_ms INTEGER NOT NULL CHECK (base_ms > 0),
  increment_ms INTEGER NOT NULL CHECK (increment_ms >= 0),
  final_pgn TEXT NOT NULL DEFAULT '',
  final_fen TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT NOT NULL,
  rated INTEGER NOT NULL DEFAULT 0 CHECK (rated IN (0, 1)),
  white_rating_before INTEGER,
  white_rating_after INTEGER,
  black_rating_before INTEGER,
  black_rating_after INTEGER,
  CHECK (white_id <> black_id),
  CHECK (
    (rated = 0 AND mode <> 'ranked' AND pool IS NULL)
    OR
    (rated = 1 AND mode = 'ranked' AND pool = 'rapid')
  )
);

CREATE INDEX IF NOT EXISTS idx_finished_games_white
  ON finished_games (white_id, finished_at DESC);
CREATE INDEX IF NOT EXISTS idx_finished_games_black
  ON finished_games (black_id, finished_at DESC);
CREATE INDEX IF NOT EXISTS idx_finished_games_finished
  ON finished_games (finished_at DESC);

CREATE TABLE IF NOT EXISTS rating_events (
  event_id TEXT PRIMARY KEY,
  game_id TEXT NOT NULL REFERENCES finished_games(game_id) ON DELETE CASCADE,
  player_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  opponent_id TEXT NOT NULL REFERENCES users(id),
  pool TEXT NOT NULL CHECK (pool = 'rapid'),
  rating_before INTEGER NOT NULL CHECK (rating_before >= 0),
  opponent_rating_before INTEGER NOT NULL CHECK (opponent_rating_before >= 0),
  rating_after INTEGER NOT NULL CHECK (rating_after >= 0),
  delta INTEGER NOT NULL,
  k_factor INTEGER NOT NULL CHECK (k_factor IN (20, 40)),
  score REAL NOT NULL CHECK (score IN (0, 0.5, 1)),
  created_at TEXT NOT NULL,
  CHECK (player_id <> opponent_id),
  UNIQUE (game_id, player_id)
);

CREATE INDEX IF NOT EXISTS idx_rating_events_player
  ON rating_events (player_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_rating_events_opponent
  ON rating_events (opponent_id, created_at DESC);

CREATE TABLE IF NOT EXISTS friend_requests (
  request_id TEXT PRIMARY KEY,
  requester_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  recipient_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  pair_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'accepted', 'declined', 'cancelled')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  CHECK (requester_id <> recipient_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_friend_requests_one_pending_pair
  ON friend_requests (pair_key) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_friend_requests_incoming
  ON friend_requests (recipient_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_friend_requests_outgoing
  ON friend_requests (requester_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS friendships (
  user_low_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  user_high_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  CHECK (user_low_id < user_high_id),
  PRIMARY KEY (user_low_id, user_high_id)
);

CREATE INDEX IF NOT EXISTS idx_friendships_high
  ON friendships (user_high_id, user_low_id);

CREATE TABLE IF NOT EXISTS user_blocks (
  blocker_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  blocked_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  CHECK (blocker_id <> blocked_id),
  PRIMARY KEY (blocker_id, blocked_id)
);

CREATE INDEX IF NOT EXISTS idx_user_blocks_blocked
  ON user_blocks (blocked_id, blocker_id);

CREATE TABLE IF NOT EXISTS presence_leases (
  session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ('online', 'in_game')),
  last_seen_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_presence_user_expiry
  ON presence_leases (user_id, expires_at);
CREATE INDEX IF NOT EXISTS idx_presence_expiry
  ON presence_leases (expires_at);

-- Existing DARK LOGIN users start with a provisional Rapid rating of 1200.
INSERT OR IGNORE INTO user_ratings (
  user_id, pool, rating, rated_games, wins, draws, losses, peak_rating, updated_at
)
SELECT id, 'rapid', 1200, 0, 0, 0, 0, 1200, created_at
FROM users;
