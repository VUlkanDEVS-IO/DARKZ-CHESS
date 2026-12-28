import { Chess } from "chess.js";
import { buildMoveSpec } from "./chess_rules.js";
import { settleFinishedGame } from "./rating_settlement.js";
import { selectRankedOpponent, queueExpiryMs, RANKED_QUEUE_TTL_MS } from "./ranked_matchmaking.js";
import { DEFAULT_BASE_MS, DEFAULT_INCREMENT_MS, normalizeMatchOptions, getQueuePosition, assignPlayers, calculateRemainingClocks, freezeGameClocks, isWaitingGameExpired } from "./matchmaking_logic.js";
import { DurableObject } from "cloudflare:workers";
import { startDeviceAuthorization, getDeviceAuthorizationInfo, approveDeviceAuthorization, denyDeviceAuthorization, pollDeviceAuthorization, deviceVerificationPage } from "./device_auth.js";

const APP_VERSION = "0.3.1-device-login";
const SESSION_DAYS = 30;
const PBKDF2_ITERATIONS = 100000;
const encoder = new TextEncoder();
const QUEUE_TTL_MS = 120000;

function json(data, status = 200, origin = "*") {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": origin,
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer"
    }
  });
}

function cleanUser(user) {
  return {
    id: user.id,
    username: user.username,
    dark_points: Number(user.dark_points || 0),
    avatar_id: user.avatar_id || "knight",
    created_at: user.created_at,
    rapid_rating: Number(user.rapid_rating ?? 1200),
    rapid_rated_games: Number(user.rapid_rated_games || 0),
    rapid_wins: Number(user.rapid_wins || 0),
    rapid_draws: Number(user.rapid_draws || 0),
    rapid_losses: Number(user.rapid_losses || 0),
    rapid_peak_rating: Number(user.rapid_peak_rating ?? user.rapid_rating ?? 1200)
  };
}

function bytesToHex(bytes) {
  return Array.from(bytes, x => x.toString(16).padStart(2, "0")).join("");
}

function bytesToBase64Url(bytes) {
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

async function sha256(value) {
  return bytesToHex(new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value))));
}

async function hashPassword(password, saltHex) {
  const salt = new Uint8Array(saltHex.match(/.{2}/g).map(x => parseInt(x, 16)));
  const key = await crypto.subtle.importKey("raw", encoder.encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", salt, iterations: PBKDF2_ITERATIONS, hash: "SHA-256" },
    key,
    256
  );
  return bytesToHex(new Uint8Array(bits));
}

async function rateLimit(request, env, action, username) {
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const key = await sha256([env.RATE_LIMIT_PEPPER || "darkz-chess-rate-v1", ip, action, username].join(":"));
  const now = Math.floor(Date.now() / 1000);
  const row = await env.DB.prepare("SELECT window_started, hits FROM rate_limits WHERE key = ?").bind(key).first();
  if (!row || now - Number(row.window_started) >= 60) {
    await env.DB.prepare(
      "INSERT INTO rate_limits (key, window_started, hits) VALUES (?, ?, 1) ON CONFLICT(key) DO UPDATE SET window_started = excluded.window_started, hits = 1"
    ).bind(key, now).run();
    return true;
  }
  if (Number(row.hits) >= 8) return false;
  await env.DB.prepare("UPDATE rate_limits SET hits = hits + 1 WHERE key = ?").bind(key).run();
  return true;
}

function validUsername(value) {
  return typeof value === "string" && value.length >= 3 && value.length <= 20 && /^[A-Za-z0-9_]+$/.test(value);
}

function validPassword(value) {
  return typeof value === "string" && value.length >= 8 && value.length <= 64;
}

async function issueSession(env, user) {
  const raw = new Uint8Array(32);
  crypto.getRandomValues(raw);
  const token = bytesToBase64Url(raw);
  const now = new Date();
  const createdAt = now.toISOString();
  const expiresAt = new Date(now.getTime() + SESSION_DAYS * 86400000).toISOString();
  await env.DB.prepare(
    "INSERT INTO sessions (id, user_id, token_hash, created_at, expires_at, last_seen_at) VALUES (?, ?, ?, ?, ?, ?)"
  ).bind(crypto.randomUUID(), user.id, await sha256(token), createdAt, expiresAt, createdAt).run();
  return { token, expires_at: expiresAt };
}

async function authenticate(request, env) {
  let value = request.headers.get("Authorization") || "";
  if (!value && (request.headers.get("Upgrade") || "").toLowerCase() === "websocket") {
    const offered = (request.headers.get("Sec-WebSocket-Protocol") || "").split(",").map(x => x.trim());
    const credential = offered.find(x => x.startsWith("darkz-auth."));
    if (credential) value = "Bearer " + credential.slice("darkz-auth.".length);
  }
  const match = /^Bearer\s+([A-Za-z0-9_-]{30,100})$/i.exec(value);
  if (!match) return null;
  const tokenHash = await sha256(match[1]);
  const now = new Date().toISOString();
  const row = await env.DB.prepare(
    "SELECT u.id, u.username, u.dark_points, u.avatar_id, u.created_at, s.id AS session_id, " +
    "r.rating AS rapid_rating, r.rated_games AS rapid_rated_games, r.wins AS rapid_wins, " +
    "r.draws AS rapid_draws, r.losses AS rapid_losses, r.peak_rating AS rapid_peak_rating " +
    "FROM sessions s JOIN users u ON u.id = s.user_id " +
    "LEFT JOIN user_ratings r ON r.user_id = u.id AND r.pool = 'rapid' " +
    "WHERE s.token_hash = ? AND s.expires_at > ?"
  ).bind(tokenHash, now).first();
  if (!row) return null;
  await env.DB.prepare("UPDATE sessions SET last_seen_at = ? WHERE id = ?").bind(now, row.session_id).run();
  return { user: row, session_id: row.session_id };
}

function colorResult(color) {
  return color === "w" ? "1-0" : "0-1";
}

function ensureSqlColumn(sql, table, column, declaration) {
  const columns = sql.exec("PRAGMA table_info(" + table + ")").toArray();
  if (!columns.some(item => item.name === column)) {
    sql.exec("ALTER TABLE " + table + " ADD COLUMN " + column + " " + declaration);
  }
}

export class Matchmaker extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.ctx = ctx;
    this.env = env;
    this.ready = ctx.blockConcurrencyWhile(async () => {
      const sql = ctx.storage.sql;
      sql.exec("CREATE TABLE IF NOT EXISTS queue (user_id TEXT PRIMARY KEY, username TEXT NOT NULL, rating INTEGER NOT NULL DEFAULT 1200, joined_at INTEGER NOT NULL, mode TEXT NOT NULL DEFAULT 'casual', pool TEXT NOT NULL DEFAULT 'rapid')");
      sql.exec("CREATE INDEX IF NOT EXISTS idx_queue_joined ON queue(joined_at)");
      sql.exec("CREATE TABLE IF NOT EXISTS games (game_id TEXT PRIMARY KEY, white_id TEXT NOT NULL, white_name TEXT NOT NULL, black_id TEXT NOT NULL, black_name TEXT NOT NULL, base_ms INTEGER NOT NULL, increment_ms INTEGER NOT NULL, created_at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'waiting_players', mode TEXT NOT NULL DEFAULT 'casual', pool TEXT NOT NULL DEFAULT 'rapid')");
      sql.exec("CREATE TABLE IF NOT EXISTS assignments (user_id TEXT PRIMARY KEY, game_id TEXT NOT NULL, color TEXT NOT NULL, opponent_id TEXT NOT NULL, opponent_name TEXT NOT NULL, assigned_at INTEGER NOT NULL)");
      sql.exec("CREATE INDEX IF NOT EXISTS idx_assignments_game ON assignments(game_id)");
      ensureSqlColumn(sql, "queue", "mode", "TEXT NOT NULL DEFAULT 'casual'");
      ensureSqlColumn(sql, "queue", "pool", "TEXT NOT NULL DEFAULT 'rapid'");
      ensureSqlColumn(sql, "games", "mode", "TEXT NOT NULL DEFAULT 'casual'");
      ensureSqlColumn(sql, "games", "pool", "TEXT NOT NULL DEFAULT 'rapid'");
    });
  }

  _rows(query, ...args) {
    return this.ctx.storage.sql.exec(query, ...args).toArray();
  }

  async join(userId, username, options = {}) {
    await this.ready;
    const now = Date.now();
    const mode = options.mode ?? "casual";
    if (!["ranked", "casual"].includes(mode)) throw new Error("Unsupported matchmaking mode.");
    const pool = "rapid";
    const currentRating = mode === "ranked" ? Number(options.rating) : 1200;
    if (mode === "ranked" && (!Number.isSafeInteger(currentRating) || currentRating < 0)) {
      throw new Error("A trusted Rapid rating is required for ranked matchmaking.");
    }

    const existing = this._rows(
      "SELECT a.game_id, a.color, a.opponent_id, a.opponent_name, g.status, g.mode, g.pool FROM assignments a JOIN games g ON g.game_id = a.game_id WHERE a.user_id = ?",
      userId
    )[0];
    if (existing && existing.status !== "finished" && existing.status !== "aborted") {
      return {
        status: "matched",
        game_id: existing.game_id,
        color: existing.color,
        mode: existing.mode || "casual",
        pool: existing.pool || "rapid",
        opponent: { id: existing.opponent_id, username: existing.opponent_name }
      };
    }
    if (existing) this.ctx.storage.sql.exec("DELETE FROM assignments WHERE user_id = ?", userId);

    this.ctx.storage.sql.exec(
      "DELETE FROM queue WHERE (mode = 'casual' AND joined_at < ?) OR (mode = 'ranked' AND joined_at < ?)",
      now - QUEUE_TTL_MS, now - RANKED_QUEUE_TTL_MS
    );

    const alreadyQueued = this._rows(
      "SELECT user_id, username, joined_at, mode, pool, rating FROM queue WHERE user_id = ?",
      userId
    )[0];
    if (alreadyQueued) {
      const position = getQueuePosition(
        this._rows("SELECT user_id, joined_at FROM queue WHERE mode = ? AND pool = ?", alreadyQueued.mode, alreadyQueued.pool),
        userId
      );
      await this.ctx.storage.setAlarm(Number(alreadyQueued.joined_at) + queueExpiryMs(alreadyQueued.mode));
      return {
        status: "waiting",
        position: position ?? 1,
        joined_at: Number(alreadyQueued.joined_at),
        mode: alreadyQueued.mode || "casual",
        pool: alreadyQueued.pool || "rapid",
        rating: Number(alreadyQueued.rating || 1200)
      };
    }

    const candidates = this._rows(
      "SELECT user_id, username, rating, joined_at FROM queue WHERE user_id != ? AND mode = ? AND pool = ? ORDER BY joined_at ASC, user_id ASC",
      userId, mode, pool
    );
    let opponent = null;
    if (mode === "ranked") {
      opponent = selectRankedOpponent(candidates, {
        userId,
        rating: currentRating,
        now
      });
    } else {
      opponent = candidates[0] || null;
    }

    if (!opponent) {
      this.ctx.storage.sql.exec(
        "INSERT INTO queue (user_id, username, rating, joined_at, mode, pool) VALUES (?, ?, ?, ?, ?, ?)",
        userId, username, currentRating, now, mode, pool
      );
      await this.ctx.storage.setAlarm(now + queueExpiryMs(mode));
      return { status: "waiting", position: 1, joined_at: now, mode, pool, rating: currentRating };
    }

    const gameId = crypto.randomUUID();
    const random = new Uint8Array(1);
    crypto.getRandomValues(random);
    const currentIsWhite = (random[0] & 1) === 0;
    const { white, black } = assignPlayers(
      { user_id: userId, username },
      { user_id: opponent.user_id, username: opponent.username },
      currentIsWhite
    );
    const { base_ms: baseMs, increment_ms: incrementMs } = normalizeMatchOptions(options);

    this.ctx.storage.transactionSync(() => {
      this.ctx.storage.sql.exec("DELETE FROM queue WHERE user_id IN (?, ?)", userId, opponent.user_id);
      this.ctx.storage.sql.exec(
        "INSERT INTO games (game_id, white_id, white_name, black_id, black_name, base_ms, increment_ms, created_at, status, mode, pool) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'waiting_players', ?, ?)",
        gameId, white.user_id, white.username, black.user_id, black.username,
        baseMs, incrementMs, now, mode, pool
      );
      this.ctx.storage.sql.exec(
        "INSERT OR REPLACE INTO assignments (user_id, game_id, color, opponent_id, opponent_name, assigned_at) VALUES (?, ?, 'w', ?, ?, ?)",
        white.user_id, gameId, black.user_id, black.username, now
      );
      this.ctx.storage.sql.exec(
        "INSERT OR REPLACE INTO assignments (user_id, game_id, color, opponent_id, opponent_name, assigned_at) VALUES (?, ?, 'b', ?, ?, ?)",
        black.user_id, gameId, white.user_id, white.username, now
      );
    });

    await this.ctx.storage.setAlarm(now + QUEUE_TTL_MS);
    return {
      status: "matched",
      game_id: gameId,
      color: currentIsWhite ? "w" : "b",
      mode,
      pool,
      opponent: currentIsWhite
        ? { id: black.user_id, username: black.username }
        : { id: white.user_id, username: white.username }
    };
  }

  async status(userId) {
    await this.ready;
    const assignment = this._rows(
      "SELECT a.game_id, a.color, a.opponent_id, a.opponent_name, g.status, g.mode, g.pool FROM assignments a JOIN games g ON g.game_id = a.game_id WHERE a.user_id = ?",
      userId
    )[0];
    if (assignment && assignment.status !== "finished" && assignment.status !== "aborted") {
      return {
        status: "matched",
        game_id: assignment.game_id,
        color: assignment.color,
        mode: assignment.mode || "casual",
        pool: assignment.pool || "rapid",
        opponent: { id: assignment.opponent_id, username: assignment.opponent_name },
        game_status: assignment.status
      };
    }
    const queued = this._rows(
      "SELECT joined_at, mode, pool, rating FROM queue WHERE user_id = ?",
      userId
    )[0];
    if (!queued) return { status: "idle" };
    const position = getQueuePosition(
      this._rows("SELECT user_id, joined_at FROM queue WHERE mode = ? AND pool = ?", queued.mode, queued.pool),
      userId
    );
    return {
      status: "waiting",
      position: position ?? 1,
      joined_at: Number(queued.joined_at),
      mode: queued.mode || "casual",
      pool: queued.pool || "rapid",
      rating: Number(queued.rating || 1200)
    };
  }

  async cancel(userId) {
    await this.ready;
    const assignment = this._rows("SELECT game_id FROM assignments WHERE user_id = ?", userId)[0];
    if (assignment) return { ok: false, status: "matched", game_id: assignment.game_id };
    this.ctx.storage.sql.exec("DELETE FROM queue WHERE user_id = ?", userId);
    return { ok: true, status: "idle" };
  }

  async getGame(gameId) {
    await this.ready;
    return this._rows("SELECT * FROM games WHERE game_id = ?", gameId)[0] || null;
  }

  async updateGameStatus(gameId, status) {
    await this.ready;
    if (!["waiting_players", "playing", "finished", "aborted"].includes(status)) return { ok: false };
    this.ctx.storage.sql.exec("UPDATE games SET status = ? WHERE game_id = ?", status, gameId);
    return { ok: true };
  }

  async complete(gameId, status = "finished") {
    await this.ready;
    if (!["finished", "aborted"].includes(status)) return { ok: false };
    this.ctx.storage.sql.exec("UPDATE games SET status = ? WHERE game_id = ?", status, gameId);
    this.ctx.storage.sql.exec("DELETE FROM assignments WHERE game_id = ?", gameId);
    return { ok: true };
  }

  async alarm() {
    await this.ready;
    const now = Date.now();
    this.ctx.storage.sql.exec(
      "DELETE FROM queue WHERE (mode = 'casual' AND joined_at < ?) OR (mode = 'ranked' AND joined_at < ?)",
      now - QUEUE_TTL_MS, now - RANKED_QUEUE_TTL_MS
    );
    const expiredGames = this._rows(
      "SELECT game_id FROM games WHERE status = 'waiting_players' AND created_at < ?",
      now - QUEUE_TTL_MS
    );
    for (const item of expiredGames) {
      this.ctx.storage.sql.exec("UPDATE games SET status = 'aborted' WHERE game_id = ?", item.game_id);
      this.ctx.storage.sql.exec("DELETE FROM assignments WHERE game_id = ?", item.game_id);
    }
    const queueRows = this._rows("SELECT mode, joined_at FROM queue");
    const waitingRows = this._rows("SELECT created_at FROM games WHERE status = 'waiting_players'");
    let nextAlarm = Infinity;
    for (const row of queueRows) {
      nextAlarm = Math.min(nextAlarm, Number(row.joined_at) + queueExpiryMs(row.mode));
    }
    for (const row of waitingRows) {
      nextAlarm = Math.min(nextAlarm, Number(row.created_at) + QUEUE_TTL_MS);
    }
    if (Number.isFinite(nextAlarm)) {
      await this.ctx.storage.setAlarm(Math.max(now + 1000, nextAlarm));
    } else {
      await this.ctx.storage.deleteAlarm();
    }
  }

}

export class GameRoom extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.ctx = ctx;
    this.env = env;
    this.gameQueue = Promise.resolve();
    this.ready = ctx.blockConcurrencyWhile(async () => {
      const sql = ctx.storage.sql;
      sql.exec("CREATE TABLE IF NOT EXISTS game_state (game_id TEXT PRIMARY KEY, white_id TEXT NOT NULL, white_name TEXT NOT NULL, black_id TEXT NOT NULL, black_name TEXT NOT NULL, pgn TEXT NOT NULL DEFAULT '', fen TEXT NOT NULL, status TEXT NOT NULL, result TEXT NOT NULL DEFAULT '', result_reason TEXT NOT NULL DEFAULT '', turn TEXT NOT NULL DEFAULT 'w', white_ms INTEGER NOT NULL, black_ms INTEGER NOT NULL, increment_ms INTEGER NOT NULL DEFAULT 0, turn_started_at INTEGER NOT NULL DEFAULT 0, draw_offer_by TEXT NOT NULL DEFAULT '', last_from TEXT NOT NULL DEFAULT '', last_to TEXT NOT NULL DEFAULT '', updated_at INTEGER NOT NULL, base_ms INTEGER NOT NULL DEFAULT 600000, mode TEXT NOT NULL DEFAULT 'casual', pool TEXT NOT NULL DEFAULT 'rapid', started_at INTEGER NOT NULL DEFAULT 0, settlement_state TEXT NOT NULL DEFAULT 'not_started', rating_result_json TEXT NOT NULL DEFAULT '')");
      ensureSqlColumn(sql, "game_state", "base_ms", "INTEGER NOT NULL DEFAULT 600000");
      ensureSqlColumn(sql, "game_state", "mode", "TEXT NOT NULL DEFAULT 'casual'");
      ensureSqlColumn(sql, "game_state", "pool", "TEXT NOT NULL DEFAULT 'rapid'");
      ensureSqlColumn(sql, "game_state", "started_at", "INTEGER NOT NULL DEFAULT 0");
      ensureSqlColumn(sql, "game_state", "settlement_state", "TEXT NOT NULL DEFAULT 'not_started'");
      ensureSqlColumn(sql, "game_state", "rating_result_json", "TEXT NOT NULL DEFAULT ''");
    });
  }

  _rows(query, ...args) {
    return this.ctx.storage.sql.exec(query, ...args).toArray();
  }

  async _ensureGame(gameId) {
    await this.ready;
    let row = this._rows("SELECT * FROM game_state WHERE game_id = ?", gameId)[0];
    if (row) return row;
    const match = await this.env.MATCHMAKER.getByName("global").getGame(gameId);
    if (!match) return null;
    if (match.status === "aborted" || match.status === "finished") return null;
    const now = Date.now();
    this.ctx.storage.sql.exec(
      "INSERT OR IGNORE INTO game_state (game_id, white_id, white_name, black_id, black_name, pgn, fen, status, result, result_reason, turn, white_ms, black_ms, increment_ms, turn_started_at, draw_offer_by, last_from, last_to, updated_at, base_ms, mode, pool, started_at, settlement_state, rating_result_json) VALUES (?, ?, ?, ?, ?, '', ?, 'waiting_players', '', '', 'w', ?, ?, ?, 0, '', '', '', ?, ?, ?, ?, 0, 'not_started', '')",
      gameId,
      match.white_id, match.white_name, match.black_id, match.black_name,
      new Chess().fen(),
      Number(match.base_ms || DEFAULT_BASE_MS),
      Number(match.base_ms || DEFAULT_BASE_MS),
      Number(match.increment_ms || 0),
      now,
      Number(match.base_ms || DEFAULT_BASE_MS),
      match.mode || "casual",
      match.pool || "rapid"
    );
    row = this._rows("SELECT * FROM game_state WHERE game_id = ?", gameId)[0];
    return row || null;
  }

  _chess(row) {
    const chess = new Chess();
    if (row.pgn) {
      try {
        chess.loadPgn(row.pgn, { strict: false });
      } catch (_) {
        chess.load(row.fen);
      }
    } else if (row.fen) {
      chess.load(row.fen);
    }
    return chess;
  }

  _player(ws) {
    try {
      return ws.deserializeAttachment() || {};
    } catch (_) {
      return {};
    }
  }

  _isPlayer(row, userId) {
    return userId === row.white_id || userId === row.black_id;
  }

  async _complete(gameId, status = "finished") {
    try {
      await this.env.MATCHMAKER.getByName("global").complete(gameId, status);
    } catch (error) {
      console.error("match completion failed", String(error));
    }
  }

  async _settleFinishedRow(row, now = Date.now()) {
    if (!row || row.status !== "finished") return row;
    if (row.settlement_state === "settled") {
      await this._complete(row.game_id, "finished");
      return row;
    }

    this.ctx.storage.sql.exec(
      "UPDATE game_state SET settlement_state = 'pending', updated_at = ? WHERE game_id = ?",
      now, row.game_id
    );
    const pending = this._rows("SELECT * FROM game_state WHERE game_id = ?", row.game_id)[0];
    try {
      const mode = pending.mode || "casual";
      const settled = await settleFinishedGame(this.env.DB, {
        game_id: pending.game_id,
        white_id: pending.white_id,
        black_id: pending.black_id,
        white_name: pending.white_name,
        black_name: pending.black_name,
        result: pending.result,
        result_reason: pending.result_reason || "finished",
        mode,
        pool: mode === "ranked" ? (pending.pool || "rapid") : null,
        base_ms: Number(pending.base_ms || DEFAULT_BASE_MS),
        increment_ms: Number(pending.increment_ms || 0),
        final_pgn: pending.pgn || "",
        final_fen: pending.fen,
        started_at: new Date(Number(pending.started_at || pending.updated_at)).toISOString(),
        finished_at: new Date(now).toISOString()
      });
      const ratingJson = JSON.stringify({
        rated: Boolean(settled.rated),
        duplicate: Boolean(settled.duplicate),
        rating_events: settled.rating_events || [],
        white: settled.white || null,
        black: settled.black || null
      });
      this.ctx.storage.sql.exec(
        "UPDATE game_state SET settlement_state = 'settled', rating_result_json = ?, updated_at = ? WHERE game_id = ?",
        ratingJson, now, row.game_id
      );
      await this._complete(row.game_id, "finished");
      await this.ctx.storage.deleteAlarm();
      return this._rows("SELECT * FROM game_state WHERE game_id = ?", row.game_id)[0];
    } catch (error) {
      console.error("finished game settlement pending", row.game_id, String(error));
      this.ctx.storage.sql.exec(
        "UPDATE game_state SET settlement_state = 'pending', updated_at = ? WHERE game_id = ?",
        now, row.game_id
      );
      await this.ctx.storage.setAlarm(now + 5000);
      return this._rows("SELECT * FROM game_state WHERE game_id = ?", row.game_id)[0];
    }
  }

  async _finish(row, status, result, reason, now = Date.now()) {
    const clocks = freezeGameClocks(row, now);
    this.ctx.storage.sql.exec(
      "UPDATE game_state SET status = ?, result = ?, result_reason = ?, white_ms = ?, black_ms = ?, turn_started_at = 0, updated_at = ? WHERE game_id = ?",
      status, result, reason, clocks.white_ms, clocks.black_ms, now, row.game_id
    );
    const updated = this._rows("SELECT * FROM game_state WHERE game_id = ?", row.game_id)[0];
    if (status === "finished") return await this._settleFinishedRow(updated, now);
    await this._complete(row.game_id, status);
    await this.ctx.storage.deleteAlarm();
    return updated;
  }

  async _expire(row, now = Date.now()) {
    if (!row || row.status !== "playing") return row;
    const start = Number(row.turn_started_at || now);
    const elapsed = Math.max(0, now - start);
    const remaining = row.turn === "w"
      ? Number(row.white_ms) - elapsed
      : Number(row.black_ms) - elapsed;
    if (remaining > 0) return row;
    const result = row.turn === "w" ? "0-1" : "1-0";
    return this._finish(row, "finished", result, "timeout", now);
  }

  _remaining(row, now = Date.now()) {
    return calculateRemainingClocks({
      white_ms: row.white_ms,
      black_ms: row.black_ms,
      turn: row.turn,
      turn_started_at: row.turn_started_at,
      now,
      status: row.status
    });
  }

  async _stateFor(ws, row) {
    const attachment = this._player(ws);
    const chess = this._chess(row);
    const history = chess.history({ verbose: true });
    const now = Date.now();
    const clocks = this._remaining(row, now);
    const state = {
      type: "state",
      game_id: row.game_id,
      color: attachment.color || "",
      players: {
        white: { id: row.white_id, username: row.white_name },
        black: { id: row.black_id, username: row.black_name }
      },
      fen: chess.fen(),
      pgn: chess.pgn(),
      turn: chess.turn(),
      status: row.status,
      mode: row.mode || "casual",
      pool: row.pool || "rapid",
      settlement_state: row.settlement_state || "not_started",
      rating_result: row.rating_result_json ? (() => { try { return JSON.parse(row.rating_result_json); } catch (_) { return null; } })() : null,
      result: row.result,
      result_reason: row.result_reason,
      white_ms: clocks.white_ms,
      black_ms: clocks.black_ms,
      increment_ms: Number(row.increment_ms),
      server_time: now,
      turn_started_at: Number(row.turn_started_at),
      check: chess.isCheck(),
      checkmate: chess.isCheckmate(),
      draw_offer_by: row.draw_offer_by || "",
      last_move: history.length ? {
        from: history[history.length - 1].from,
        to: history[history.length - 1].to,
        san: history[history.length - 1].san,
        color: history[history.length - 1].color,
        flags: history[history.length - 1].flags
      } : null,
      ply: history.length,
      opponent_connected: this.ctx.getWebSockets().some(peer => {
        const p = this._player(peer);
        return p.userId && p.userId !== attachment.userId;
      })
    };
    return state;
  }

  async _sendState(ws) {
    try {
      let attachment = this._player(ws);
      const rowBefore = await this._ensureGame(attachment.gameId);
      if (!rowBefore) {
        ws.send(JSON.stringify({ type: "error", message: "Game not found." }));
        return;
      }
      const row = await this._expire(rowBefore);
      ws.send(JSON.stringify(await this._stateFor(ws, row)));
      if (row.status === "aborted" || (row.status === "finished" && row.settlement_state === "settled")) {
        await this._complete(row.game_id, row.status);
      }
    } catch (error) {
      console.error("send state failed", String(error));
      try { ws.send(JSON.stringify({ type: "error", message: "Could not read game state." })); } catch (_) {}
    }
  }

  async _broadcast(gameId) {
    const sockets = this.ctx.getWebSockets();
    for (const ws of sockets) {
      const attachment = this._player(ws);
      if (attachment.gameId === gameId) await this._sendState(ws);
    }
  }

  async _activateIfReady(gameId) {
    const row = await this._ensureGame(gameId);
    if (!row || row.status !== "waiting_players") return;
    const connected = new Set();
    for (const ws of this.ctx.getWebSockets()) {
      const p = this._player(ws);
      if (p.gameId === gameId && p.userId) connected.add(p.userId);
    }
    if (connected.has(row.white_id) && connected.has(row.black_id)) {
      const now = Date.now();
      this.ctx.storage.sql.exec(
        "UPDATE game_state SET status = 'playing', turn_started_at = ?, started_at = ?, updated_at = ? WHERE game_id = ? AND status = 'waiting_players'",
        now, now, now, gameId
      );
      await this.env.MATCHMAKER.getByName("global").updateGameStatus(gameId, "playing");
      await this.ctx.storage.setAlarm(now + Number(row.white_ms));
      await this._broadcast(gameId);
    }
  }

  async fetch(request) {
    const upgrade = (request.headers.get("Upgrade") || "").toLowerCase();
    if (upgrade !== "websocket") return new Response("WebSocket upgrade required.", { status: 426 });
    const userId = request.headers.get("X-DARKZ-USER-ID") || "";
    const username = request.headers.get("X-DARKZ-USERNAME") || "";
    const gameId = request.headers.get("X-DARKZ-GAME-ID") || "";
    if (!userId || !gameId) return new Response("Unauthorized.", { status: 401 });
    const match = await this.env.MATCHMAKER.getByName("global").getGame(gameId);
    if (!match || match.status === "aborted") {
      return new Response("This matchmaking room has expired.", { status: 410 });
    }
    const row = await this._ensureGame(gameId);
    if (!row || !this._isPlayer(row, userId)) return new Response("You are not part of this game.", { status: 403 });

    for (const existing of this.ctx.getWebSockets()) {
      const attachment = this._player(existing);
      if (attachment.userId === userId && attachment.gameId === gameId) {
        try { existing.close(4001, "Replaced by a new connection"); } catch (_) {}
      }
    }

    const pair = new WebSocketPair();
    const client = pair[0];
    const server = pair[1];
    const color = userId === row.white_id ? "w" : "b";
    this.ctx.acceptWebSocket(server);
    server.serializeAttachment({ gameId, userId, username, color });
    try {
      server.send(JSON.stringify({ type: "connected", game_id: gameId, color }));
    } catch (_) {}
    await this._activateIfReady(gameId);
    const liveRow = this._rows("SELECT status, updated_at FROM game_state WHERE game_id = ?", gameId)[0];
    if (liveRow?.status === "waiting_players") {
      await this.ctx.storage.setAlarm(Date.now() + QUEUE_TTL_MS);
    }
    await this._broadcast(gameId);
    return new Response(null, { status: 101, webSocket: client, headers: { "Sec-WebSocket-Protocol": "darkz-v1" } });
  }

  async _sendError(ws, message) {
    try { ws.send(JSON.stringify({ type: "error", message })); } catch (_) {}
  }

  webSocketMessage(ws, message) {
    const run = () => this._handleGameMessage(ws, message);
    const current = this.gameQueue.then(run, run);
    this.gameQueue = current.catch(error => {
      console.error("serialized game event failed", String(error));
    });
    return current;
  }

  async _handleGameMessage(ws, message) {
    let payload;
    try {
      const raw = typeof message === "string" ? message : new TextDecoder().decode(message);
      payload = JSON.parse(raw);
    } catch (_) {
      await this._sendError(ws, "Invalid message.");
      return;
    }
    const attachment = this._player(ws);
    const gameId = attachment.gameId;
    const rowBefore = await this._ensureGame(gameId);
    if (!rowBefore || !this._isPlayer(rowBefore, attachment.userId)) {
      await this._sendError(ws, "Unauthorized game session.");
      return;
    }
    const row = await this._expire(rowBefore, Date.now());
    if (row.status === "finished") {
      await this._broadcast(gameId);
      return;
    }

    if (payload.type === "ping" || payload.type === "state") {
      await this._sendState(ws);
      return;
    }

    const chess = this._chess(row);
    const color = attachment.color;
    if (payload.type === "legal") {
      if (row.status !== "playing" || row.turn !== color || chess.turn() !== color) {
        await this._sendError(ws, "Aguarde a sua vez.");
        await this._sendState(ws);
        return;
      }
      const square = String(payload.square || "");
      if (!/^[a-h][1-8]$/.test(square)) {
        await this._sendError(ws, "Casa inválida.");
        return;
      }
      const piece = chess.get(square);
      if (!piece || piece.color !== color) {
        await this._sendError(ws, "Selecione uma peça sua.");
        return;
      }
      const moves = chess.moves({ square, verbose: true }).map(m => ({
        from: m.from,
        to: m.to,
        san: m.san,
        promotion: m.promotion || "",
        flags: m.flags
      }));
      ws.send(JSON.stringify({ type: "legal", square, moves, ply: chess.history().length }));
      return;
    }

    if (payload.type === "move") {
      if (row.status !== "playing" || row.turn !== color || chess.turn() !== color) {
        await this._sendError(ws, "Não é a sua vez.");
        await this._sendState(ws);
        return;
      }
      if (payload.ply !== undefined && Number(payload.ply) !== chess.history().length) {
        await this._sendError(ws, "O tabuleiro mudou. Atualizando posição.");
        await this._sendState(ws);
        return;
      }
      const from = String(payload.from || "");
      const to = String(payload.to || "");
      const promotion = payload.promotion ? String(payload.promotion).toLowerCase() : "";
      if (!/^[a-h][1-8]$/.test(from) || !/^[a-h][1-8]$/.test(to) || (promotion && !["q", "r", "b", "n"].includes(promotion))) {
        await this._sendError(ws, "Lance inválido.");
        return;
      }

      const now = Date.now();
      const elapsed = Math.max(0, now - Number(row.turn_started_at || now));
      let whiteMs = Number(row.white_ms);
      let blackMs = Number(row.black_ms);
      if (color === "w") whiteMs = Math.max(0, whiteMs - elapsed);
      else blackMs = Math.max(0, blackMs - elapsed);
      if ((color === "w" ? whiteMs : blackMs) <= 0) {
        const timeout = await this._finish(row, "finished", colorResult(color === "w" ? "b" : "w"), "timeout", now);
        await this._broadcast(gameId);
        return;
      }

      let played;
      try {
        played = chess.move(buildMoveSpec(chess, from, to, promotion));
      } catch (_) {
        played = null;
      }
      if (!played) {
        await this._sendError(ws, "Lance ilegal.");
        return;
      }
      if (color === "w") whiteMs += Number(row.increment_ms || 0);
      else blackMs += Number(row.increment_ms || 0);

      let status = "playing";
      let result = "";
      let reason = "";
      if (chess.isCheckmate()) {
        status = "finished";
        result = colorResult(color);
        reason = "checkmate";
      } else if (chess.isStalemate()) {
        status = "finished";
        result = "1/2-1/2";
        reason = "stalemate";
      } else if (chess.isThreefoldRepetition()) {
        status = "finished";
        result = "1/2-1/2";
        reason = "threefold_repetition";
      } else if (chess.isInsufficientMaterial()) {
        status = "finished";
        result = "1/2-1/2";
        reason = "insufficient_material";
      } else if (chess.isDraw()) {
        status = "finished";
        result = "1/2-1/2";
        reason = "draw";
      }
      const nextTurnStarted = status === "playing" ? now : 0;
      this.ctx.storage.sql.exec(
        "UPDATE game_state SET pgn = ?, fen = ?, turn = ?, white_ms = ?, black_ms = ?, status = ?, result = ?, result_reason = ?, turn_started_at = ?, draw_offer_by = '', last_from = ?, last_to = ?, updated_at = ? WHERE game_id = ?",
        chess.pgn(), chess.fen(), chess.turn(), whiteMs, blackMs, status, result, reason,
        nextTurnStarted, from, to, now, gameId
      );
      if (status === "finished") {
        const terminalRow = this._rows("SELECT * FROM game_state WHERE game_id = ?", gameId)[0];
        await this._settleFinishedRow(terminalRow, now);
      } else {
        const nextRemaining = chess.turn() === "w" ? whiteMs : blackMs;
        await this.ctx.storage.setAlarm(now + Math.max(1, Number(nextRemaining)));
      }
      await this._broadcast(gameId);
      return;
    }

    if (payload.type === "resign") {
      const result = colorResult(color === "w" ? "b" : "w");
      await this._finish(row, "finished", result, "resignation");
      await this._broadcast(gameId);
      return;
    }

    if (payload.type === "draw_offer") {
      if (row.status !== "playing") return;
      this.ctx.storage.sql.exec(
        "UPDATE game_state SET draw_offer_by = ?, updated_at = ? WHERE game_id = ?",
        attachment.userId, Date.now(), gameId
      );
      await this._broadcast(gameId);
      return;
    }

    if (payload.type === "draw_accept") {
      if (row.draw_offer_by && row.draw_offer_by !== attachment.userId) {
        await this._finish(row, "finished", "1/2-1/2", "agreement");
        await this._broadcast(gameId);
      } else {
        await this._sendError(ws, "Não existe uma oferta do adversário.");
      }
      return;
    }

    if (payload.type === "draw_decline") {
      if (row.draw_offer_by && row.draw_offer_by !== attachment.userId) {
        this.ctx.storage.sql.exec(
          "UPDATE game_state SET draw_offer_by = '', updated_at = ? WHERE game_id = ?",
          Date.now(), gameId
        );
        await this._broadcast(gameId);
      }
      return;
    }

    await this._sendError(ws, "Ação desconhecida.");
  }

  async webSocketClose(ws, code, reason, wasClean) {
    const attachment = this._player(ws);
    try {
      if (code !== 1006) ws.close(code >= 1000 && code <= 4999 ? code : 1000, String(reason || "").slice(0, 100));
    } catch (_) {}
    if (attachment.gameId) {
      try { await this._broadcast(attachment.gameId); }
      catch (error) { console.error("game presence broadcast failed", String(error)); }
    }
  }

  async webSocketError(ws, error) {
    console.error("game websocket error", String(error));
    try { ws.close(1011, "Internal error"); } catch (_) {}
  }

  async alarm() {
    await this.ready;
    const now = Date.now();
    const pending = this._rows(
      "SELECT * FROM game_state WHERE status = 'finished' AND settlement_state = 'pending' LIMIT 1"
    )[0];
    if (pending) {
      const settled = await this._settleFinishedRow(pending, now);
      if (settled?.settlement_state === "settled") {
        await this._broadcast(settled.game_id);
      }
      const stillPending = this._rows(
        "SELECT game_id FROM game_state WHERE status = 'finished' AND settlement_state = 'pending' LIMIT 1"
      )[0];
      if (stillPending) {
        await this.ctx.storage.setAlarm(Date.now() + 5000);
        return;
      }
    }

    const row = this._rows("SELECT * FROM game_state WHERE status = 'playing' LIMIT 1")[0];
    if (!row) {
      const waiting = this._rows("SELECT * FROM game_state WHERE status = 'waiting_players' LIMIT 1")[0];
      if (!waiting) {
        await this.ctx.storage.deleteAlarm();
        return;
      }
      if (isWaitingGameExpired(waiting.updated_at, now, QUEUE_TTL_MS)) {
        const aborted = await this._finish(waiting, "aborted", "", "opponent_timeout", now);
        await this._broadcast(aborted.game_id);
        return;
      }
      await this.ctx.storage.setAlarm(Number(waiting.updated_at) + QUEUE_TTL_MS);
      return;
    }
    const updated = await this._expire(row, now);
    if (updated.status === "finished") {
      await this._broadcast(updated.game_id);
      return;
    }
    const clocks = this._remaining(updated, Date.now());
    const remaining = updated.turn === "w" ? clocks.white_ms : clocks.black_ms;
    if (remaining <= 0) {
      const finalState = await this._expire(updated, Date.now());
      await this._broadcast(finalState.game_id);
      return;
    }
    await this.ctx.storage.setAlarm(Date.now() + Math.max(1, remaining));
  }

}

async function handleAuthRoute(request, env, path) {
  let body;
  try { body = await request.json(); } catch { return json({ error: "Invalid JSON body." }, 400); }
  const username = typeof body.username === "string" ? body.username.trim() : "";
  const password = body.password;
  if (!validUsername(username)) return json({ error: "Use 3–20 letters, numbers or underscores." }, 400);
  if (!validPassword(password)) return json({ error: "Password must contain 8–64 characters." }, 400);
  const normalized = username.toLowerCase();
  const action = path.endsWith("/register") ? "register" : "login";
  if (!(await rateLimit(request, env, action, normalized))) {
    return json({ error: "Too many attempts. Try again in one minute." }, 429);
  }
  if (action === "register") {
    const saltBytes = new Uint8Array(16);
    crypto.getRandomValues(saltBytes);
    const salt = bytesToHex(saltBytes);
    const passwordHash = await hashPassword(password, salt);
    const user = {
      id: crypto.randomUUID(), username, username_norm: normalized,
      password_salt: salt, password_hash: passwordHash,
      created_at: new Date().toISOString(), dark_points: 0, avatar_id: "knight"
    };
    try {
      await env.DB.prepare(
        "INSERT INTO users (id, username, username_norm, password_salt, password_hash, created_at, dark_points, avatar_id) VALUES (?, ?, ?, ?, ?, ?, 0, 'knight')"
      ).bind(user.id, user.username, normalized, salt, passwordHash, user.created_at).run();
    } catch (error) {
      if (String(error).toLowerCase().includes("unique")) return json({ error: "This username is already taken." }, 409);
      throw error;
    }
    await env.DB.prepare(
      "INSERT OR IGNORE INTO user_ratings (user_id, pool, rating, rated_games, wins, draws, losses, peak_rating, updated_at) VALUES (?, 'rapid', 1200, 0, 0, 0, 0, 1200, ?)"
    ).bind(user.id, user.created_at).run();
    const session = await issueSession(env, user);
    return json({ ok: true, token: session.token, expires_at: session.expires_at, user: cleanUser(user) }, 201);
  }
  const user = await env.DB.prepare(
    "SELECT u.id, u.username, u.username_norm, u.password_salt, u.password_hash, u.created_at, u.dark_points, u.avatar_id, " +
    "r.rating AS rapid_rating, r.rated_games AS rapid_rated_games, r.wins AS rapid_wins, " +
    "r.draws AS rapid_draws, r.losses AS rapid_losses, r.peak_rating AS rapid_peak_rating " +
    "FROM users u LEFT JOIN user_ratings r ON r.user_id = u.id AND r.pool = 'rapid' " +
    "WHERE u.username_norm = ?"
  ).bind(normalized).first();
  if (!user) {
    await hashPassword(password, "00112233445566778899aabbccddeeff");
    return json({ error: "Incorrect username or password." }, 401);
  }
  const supplied = await hashPassword(password, user.password_salt);
  if (supplied !== user.password_hash) return json({ error: "Incorrect username or password." }, 401);
  const session = await issueSession(env, user);
  return json({ ok: true, token: session.token, expires_at: session.expires_at, user: cleanUser(user) });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    if (request.method === "OPTIONS") return new Response(null, {
      status: 204,
      headers: {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Authorization, Content-Type",
        "Cache-Control": "no-store"
      }
    });

    try {
      if (request.method === "GET" && path === "/device") {
        return deviceVerificationPage();
      }

      if (request.method === "POST" && path === "/api/device/start") {
        return await startDeviceAuthorization(request, env);
      }

      if (request.method === "GET" && path === "/api/device/info") {
        return await getDeviceAuthorizationInfo(request, env);
      }

      if (request.method === "POST" && path === "/api/device/poll") {
        return await pollDeviceAuthorization(request, env);
      }

      if (request.method === "POST" && (path === "/api/device/approve" || path === "/api/device/deny")) {
        const auth = await authenticate(request, env);
        if (!auth) return json({ error: "DARK LOGIN session required to approve a device." }, 401);
        return path.endsWith("/approve")
          ? await approveDeviceAuthorization(request, env, auth.user)
          : await denyDeviceAuthorization(request, env, auth.user);
      }

      if (request.method === "GET" && path === "/api/health") {
        return json({ ok: true, service: "DARKZ CHESS API", version: APP_VERSION, database: "connected", multiplayer: true });
      }

      if (request.method === "POST" && (path === "/api/auth/register" || path === "/api/auth/login")) {
        return await handleAuthRoute(request, env, path);
      }

      if (path === "/api/me" && request.method === "GET") {
        const auth = await authenticate(request, env);
        if (!auth) return json({ error: "Session expired. Please sign in again." }, 401);
        return json({ ok: true, user: cleanUser(auth.user) });
      }

      if (path === "/api/auth/logout" && request.method === "POST") {
        const auth = await authenticate(request, env);
        if (auth) await env.DB.prepare("DELETE FROM sessions WHERE id = ?").bind(auth.session_id).run();
        return json({ ok: true });
      }

      if (path.startsWith("/api/matchmaking/")) {
        const auth = await authenticate(request, env);
        if (!auth) return json({ error: "DARK LOGIN session required." }, 401);
        const matchmaker = env.MATCHMAKER.getByName("global");
        if (path === "/api/matchmaking/join" && request.method === "POST") {
          if (!(await rateLimit(request, env, "matchmaking", auth.user.id))) {
            return json({ error: "Many matchmaking requests. Try again shortly." }, 429);
          }
          let body = {};
          try { body = await request.json(); } catch (_) {}
          const mode = body.mode ?? "casual";
          if (!["ranked", "casual"].includes(mode)) return json({ error: "Unsupported matchmaking mode." }, 400);
          let trustedRating = 1200;
          if (mode === "ranked") {
            await env.DB.prepare(
              "INSERT OR IGNORE INTO user_ratings (user_id, pool, rating, rated_games, wins, draws, losses, peak_rating, updated_at) VALUES (?, 'rapid', 1200, 0, 0, 0, 0, 1200, ?)"
            ).bind(auth.user.id, new Date().toISOString()).run();
            const ratingRow = await env.DB.prepare(
              "SELECT rating FROM user_ratings WHERE user_id = ? AND pool = 'rapid'"
            ).bind(auth.user.id).first();
            if (!ratingRow) return json({ error: "Rapid rating is not available for this account." }, 409);
            trustedRating = Number(ratingRow.rating);
          }
          const result = await matchmaker.join(auth.user.id, auth.user.username, {
            base_ms: Number(body.base_ms || DEFAULT_BASE_MS),
            increment_ms: Number(body.increment_ms ?? DEFAULT_INCREMENT_MS),
            mode,
            pool: "rapid",
            rating: trustedRating
          });
          return json(result);
        }
        if (path === "/api/matchmaking/status" && request.method === "GET") {
          return json(await matchmaker.status(auth.user.id));
        }
        if (path === "/api/matchmaking/cancel" && request.method === "POST") {
          return json(await matchmaker.cancel(auth.user.id));
        }
      }

      if (path.startsWith("/ws/game/") && request.method === "GET") {
        const auth = await authenticate(request, env);
        if (!auth) return json({ error: "DARK LOGIN session required." }, 401);
        if ((request.headers.get("Upgrade") || "").toLowerCase() !== "websocket") {
          return json({ error: "WebSocket upgrade required." }, 426);
        }
        const gameId = path.slice("/ws/game/".length);
        if (!/^[0-9a-f-]{36}$/i.test(gameId)) return json({ error: "Invalid game id." }, 400);
        const match = await env.MATCHMAKER.getByName("global").getGame(gameId);
        if (!match || (match.white_id !== auth.user.id && match.black_id !== auth.user.id)) {
          return json({ error: "Game not found for this account." }, 404);
        }
        const stub = env.GAMES.getByName(gameId);
        const headers = new Headers(request.headers);
        headers.set("X-DARKZ-USER-ID", auth.user.id);
        headers.set("X-DARKZ-USERNAME", auth.user.username);
        headers.set("X-DARKZ-GAME-ID", gameId);
        const forwarded = new Request(request, { headers });
        return await stub.fetch(forwarded);
      }

      return json({ error: "Route not found." }, 404);
    } catch (error) {
      console.error("DARKZ CHESS API error:", error);
      return json({ error: "The DARKZ CHESS server encountered an internal error." }, 500);
    }
  }
};