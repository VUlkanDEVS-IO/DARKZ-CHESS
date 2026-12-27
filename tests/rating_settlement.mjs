import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { settleFinishedGame } from "../server/worker/src/rating_settlement.js";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

class Statement {
  constructor(db, sql) { this.db = db; this.sql = sql; this.args = []; }
  bind(...args) { this.args = args; return this; }
  first() {
    const row = this.db.prepare(this.sql).get(...this.args);
    return row ? { ...row } : null;
  }
  all() {
    return { results: this.db.prepare(this.sql).all(...this.args).map(row => ({ ...row })) };
  }
  run() {
    const result = this.db.prepare(this.sql).run(...this.args);
    return { success: true, meta: { changes: Number(result.changes) } };
  }
}

class D1TestDatabase {
  constructor(db) { this.db = db; }
  prepare(sql) { return new Statement(this.db, sql); }
  async batch(statements) {
    this.db.exec("BEGIN IMMEDIATE");
    try {
      const result = statements.map(statement => statement.run());
      this.db.exec("COMMIT");
      return result;
    } catch (error) {
      this.db.exec("ROLLBACK");
      throw error;
    }
  }
}

function setup() {
  const raw = new DatabaseSync(":memory:");
  raw.exec("PRAGMA foreign_keys = ON");
  raw.exec(readFileSync(resolve(root, "server/migrations/0001_initial.sql"), "utf8"));
  const insert = raw.prepare(
    "INSERT INTO users (id, username, username_norm, password_salt, password_hash, created_at) " +
    "VALUES (?, ?, ?, 'salt', 'hash', '2026-12-01T00:00:00.000Z')"
  );
  insert.run("white-id", "WhitePlayer", "whiteplayer");
  insert.run("black-id", "BlackPlayer", "blackplayer");
  raw.exec(readFileSync(resolve(root, "server/migrations/0002_build003_ratings_social.sql"), "utf8"));
  return { raw, db: new D1TestDatabase(raw) };
}

function payload(overrides = {}) {
  return {
    game_id: "ranked-game-0001",
    white_id: "white-id",
    black_id: "black-id",
    white_name: "WhitePlayer",
    black_name: "BlackPlayer",
    result: "1-0",
    result_reason: "checkmate",
    mode: "ranked",
    pool: "rapid",
    base_ms: 600000,
    increment_ms: 0,
    final_pgn: "1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0",
    final_fen: "fen-checkmate-snapshot",
    started_at: "2026-12-27T10:00:00.000Z",
    finished_at: "2026-12-27T10:04:00.000Z",
    ...overrides
  };
}

{
  const { raw, db } = setup();
  try {
    const result = await settleFinishedGame(db, payload());
    assert.equal(result.ok, true);
    assert.equal(result.duplicate, false);
    assert.equal(result.rated, true);
    assert.equal(result.rating_events.length, 2);

    const white = raw.prepare("SELECT rating, rated_games, wins, draws, losses FROM user_ratings WHERE user_id='white-id'").get();
    const black = raw.prepare("SELECT rating, rated_games, wins, draws, losses FROM user_ratings WHERE user_id='black-id'").get();
    assert.deepEqual({ ...white }, { rating: 1220, rated_games: 1, wins: 1, draws: 0, losses: 0 });
    assert.deepEqual({ ...black }, { rating: 1180, rated_games: 1, wins: 0, draws: 0, losses: 1 });

    const retry = await settleFinishedGame(db, payload());
    assert.equal(retry.duplicate, true);
    assert.equal(retry.rating_events.length, 2);
    assert.equal(raw.prepare("SELECT COUNT(*) AS n FROM finished_games").get().n, 1);
    assert.equal(raw.prepare("SELECT COUNT(*) AS n FROM rating_events").get().n, 2);
    assert.deepEqual(
      raw.prepare("SELECT rating, rated_games FROM user_ratings ORDER BY user_id").all().map(row => ({ ...row })),
      [{ rating: 1180, rated_games: 1 }, { rating: 1220, rated_games: 1 }]
    );
  } finally { raw.close(); }
}

{
  const { raw, db } = setup();
  try {
    raw.prepare("UPDATE user_ratings SET rated_games=30 WHERE user_id='black-id'").run();
    const result = await settleFinishedGame(db, payload({ game_id: "mixed-k-game" }));
    const white = raw.prepare("SELECT rating, rated_games FROM user_ratings WHERE user_id='white-id'").get();
    const black = raw.prepare("SELECT rating, rated_games FROM user_ratings WHERE user_id='black-id'").get();
    assert.deepEqual({ ...white }, { rating: 1220, rated_games: 1 });
    assert.deepEqual({ ...black }, { rating: 1190, rated_games: 31 });
    assert.equal(result.rating_events.find(event => event.player_id === "white-id").k_factor, 40);
    assert.equal(result.rating_events.find(event => event.player_id === "black-id").k_factor, 20);
  } finally { raw.close(); }
}

{
  const { raw, db } = setup();
  try {
    await settleFinishedGame(db, payload({ game_id: "casual-game", mode: "casual", pool: null, result: "0-1", result_reason: "resignation" }));
    await settleFinishedGame(db, payload({ game_id: "friend-game", mode: "friend_challenge", pool: null, result: "1/2-1/2", result_reason: "agreement" }));
    assert.equal(raw.prepare("SELECT COUNT(*) AS n FROM finished_games").get().n, 2);
    assert.equal(raw.prepare("SELECT COUNT(*) AS n FROM rating_events").get().n, 0);
    assert.deepEqual(
      raw.prepare("SELECT rating, rated_games FROM user_ratings ORDER BY user_id").all().map(row => ({ ...row })),
      [{ rating: 1200, rated_games: 0 }, { rating: 1200, rated_games: 0 }]
    );
  } finally { raw.close(); }
}

{
  const { raw, db } = setup();
  try {
    const sameGame = payload({ game_id: "parallel-retry-game" });
    await Promise.all([settleFinishedGame(db, sameGame), settleFinishedGame(db, sameGame)]);
    assert.equal(raw.prepare("SELECT COUNT(*) AS n FROM finished_games").get().n, 1);
    assert.equal(raw.prepare("SELECT COUNT(*) AS n FROM rating_events").get().n, 2);
    assert.deepEqual(
      raw.prepare("SELECT rating, rated_games FROM user_ratings ORDER BY user_id").all().map(row => ({ ...row })),
      [{ rating: 1180, rated_games: 1 }, { rating: 1220, rated_games: 1 }]
    );
  } finally { raw.close(); }
}

{
  const { raw, db } = setup();
  try {
    await settleFinishedGame(db, payload());
    await assert.rejects(settleFinishedGame(db, payload({ result: "0-1" })), /cannot be reused/i);
    await assert.rejects(settleFinishedGame(db, payload({ mode: "unknown" })), /invalid game mode/i);
  } finally { raw.close(); }
}


// Duplicate settlement must return the committed player summaries as well as
// the immutable event ledger so a reconnect can redraw the exact game result.
{
  const { raw, db } = setup();
  try {
    const game = payload({ game_id: "duplicate-summary-game" });
    await settleFinishedGame(db, game);
    const retry = await settleFinishedGame(db, game);
    assert.equal(retry.duplicate, true);
    assert.equal(retry.white.rating, 1220);
    assert.equal(retry.black.rating, 1180);
    assert.equal(retry.white.rated_games, 1);
    assert.equal(retry.black.rated_games, 1);
  } finally { raw.close(); }
}

console.log("DARKZ CHESS RATING SETTLEMENT TESTS: PASS");

