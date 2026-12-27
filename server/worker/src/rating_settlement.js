import { calculateRatingPair, RATING_POOL_RAPID } from "./rating_logic.js";

const VALID_RESULTS = new Set(["1-0", "0-1", "1/2-1/2"]);
const VALID_MODES = new Set(["ranked", "casual", "friend_challenge"]);

function requiredText(value, name, maxLength = 2048) {
  if (typeof value !== "string" || !value.trim() || value.length > maxLength) {
    throw new TypeError(name + " must be a non-empty string (max " + maxLength + ").");
  }
  return value.trim();
}

function timestamp(value, name) {
  const parsed = new Date(value);
  if (!Number.isFinite(parsed.getTime())) throw new TypeError(name + " must be a valid timestamp.");
  return parsed.toISOString();
}

function validateGame(game = {}) {
  const gameId = requiredText(game.game_id, "game_id", 64);
  const whiteId = requiredText(game.white_id, "white_id", 128);
  const blackId = requiredText(game.black_id, "black_id", 128);
  if (whiteId === blackId) throw new TypeError("A game must have two different players.");

  const whiteName = requiredText(game.white_name, "white_name", 64);
  const blackName = requiredText(game.black_name, "black_name", 64);
  const result = requiredText(game.result, "result", 16);
  if (!VALID_RESULTS.has(result)) throw new TypeError("Invalid terminal chess result.");

  const mode = requiredText(game.mode || "casual", "mode", 32);
  if (!VALID_MODES.has(mode)) throw new TypeError("Invalid game mode.");
  const rated = mode === "ranked";
  const pool = rated ? (game.pool || RATING_POOL_RAPID) : null;
  if (rated && pool !== RATING_POOL_RAPID) throw new TypeError("Unsupported rating pool.");

  const baseMs = Number(game.base_ms);
  const incrementMs = Number(game.increment_ms);
  if (!Number.isSafeInteger(baseMs) || baseMs <= 0) throw new TypeError("Invalid base clock.");
  if (!Number.isSafeInteger(incrementMs) || incrementMs < 0) throw new TypeError("Invalid increment.");

  return {
    game_id: gameId,
    white_id: whiteId,
    black_id: blackId,
    white_name: whiteName,
    black_name: blackName,
    result,
    result_reason: requiredText(game.result_reason, "result_reason", 64),
    mode,
    pool,
    base_ms: baseMs,
    increment_ms: incrementMs,
    final_pgn: typeof game.final_pgn === "string" ? game.final_pgn.slice(0, 20000) : "",
    final_fen: requiredText(game.final_fen, "final_fen", 256),
    started_at: timestamp(game.started_at, "started_at"),
    finished_at: timestamp(game.finished_at, "finished_at"),
    rated
  };
}

async function findExistingGame(db, game) {
  return await db.prepare(
    "SELECT game_id, white_id, black_id, result, mode, pool FROM finished_games WHERE game_id = ?"
  ).bind(game.game_id).first();
}

function assertSameGame(existing, game) {
  if (
    existing.white_id !== game.white_id ||
    existing.black_id !== game.black_id ||
    existing.result !== game.result ||
    existing.mode !== game.mode ||
    (existing.pool || null) !== (game.pool || null)
  ) {
    throw new Error("A finished game ID cannot be reused with different participants or result.");
  }
}

async function getRatingEvents(db, gameId) {
  const response = await db.prepare(
    "SELECT event_id, game_id, player_id, opponent_id, pool, rating_before, " +
    "opponent_rating_before, rating_after, delta, k_factor, score, created_at " +
    "FROM rating_events WHERE game_id = ? ORDER BY player_id"
  ).bind(gameId).all();
  return response?.results || [];
}

async function getRatingSummary(db, userId) {
  return await db.prepare(
    "SELECT user_id, pool, rating, rated_games, wins, draws, losses, peak_rating, updated_at " +
    "FROM user_ratings WHERE user_id = ? AND pool = ?"
  ).bind(userId, RATING_POOL_RAPID).first();
}

async function ensureRatingRows(db, game, createdAt) {
  await db.prepare(
    "INSERT OR IGNORE INTO user_ratings " +
    "(user_id, pool, rating, rated_games, wins, draws, losses, peak_rating, updated_at) " +
    "SELECT id, ?, 1200, 0, 0, 0, 0, 1200, ? FROM users WHERE id IN (?, ?)"
  ).bind(RATING_POOL_RAPID, createdAt, game.white_id, game.black_id).run();

  const white = await getRatingSummary(db, game.white_id);
  const black = await getRatingSummary(db, game.black_id);
  if (!white || !black) throw new Error("Cannot settle a rating for an unknown account.");
  return { white, black };
}

function insertFinishedGameStatement(db, game, ratingPair) {
  return db.prepare(
    "INSERT OR IGNORE INTO finished_games " +
    "(game_id, white_id, black_id, white_name, black_name, result, result_reason, " +
    "mode, pool, base_ms, increment_ms, final_pgn, final_fen, started_at, finished_at, " +
    "rated, white_rating_before, white_rating_after, black_rating_before, black_rating_after) " +
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
  ).bind(
    game.game_id, game.white_id, game.black_id, game.white_name, game.black_name,
    game.result, game.result_reason, game.mode, game.pool, game.base_ms,
    game.increment_ms, game.final_pgn, game.final_fen, game.started_at,
    game.finished_at, game.rated ? 1 : 0,
    ratingPair?.white.before ?? null, ratingPair?.white.after ?? null,
    ratingPair?.black.before ?? null, ratingPair?.black.after ?? null
  );
}

function updateRatingStatement(db, playerId, eventId, rating, now) {
  const score = rating.actual_score;
  return db.prepare(
    "UPDATE user_ratings SET rating = ?, rated_games = rated_games + 1, " +
    "wins = wins + ?, draws = draws + ?, losses = losses + ?, " +
    "peak_rating = MAX(peak_rating, ?), updated_at = ? " +
    "WHERE user_id = ? AND pool = ? AND NOT EXISTS " +
    "(SELECT 1 FROM rating_events WHERE event_id = ?)"
  ).bind(
    rating.after,
    score === 1 ? 1 : 0,
    score === 0.5 ? 1 : 0,
    score === 0 ? 1 : 0,
    rating.after,
    now,
    playerId,
    RATING_POOL_RAPID,
    eventId
  );
}

function insertRatingEventStatement(db, game, playerId, opponentId, rating, now) {
  const eventId = game.game_id + ":" + playerId;
  return db.prepare(
    "INSERT OR IGNORE INTO rating_events " +
    "(event_id, game_id, player_id, opponent_id, pool, rating_before, " +
    "opponent_rating_before, rating_after, delta, k_factor, score, created_at) " +
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
  ).bind(
    eventId, game.game_id, playerId, opponentId, RATING_POOL_RAPID,
    rating.before, rating.opponent_rating, rating.after, rating.delta,
    rating.k_factor, rating.actual_score, now
  );
}

/**
 * Persist a terminal game result. Ranked rating updates and both ledger rows are
 * written in one D1 batch. The unique game/player event key makes retries safe.
 * Casual and friend-challenge games are recorded but never change Elo.
 */
export async function settleFinishedGame(db, rawGame) {
  const game = validateGame(rawGame);
  const existing = await findExistingGame(db, game);
  if (existing) {
    assertSameGame(existing, game);
    const events = game.rated ? await getRatingEvents(db, game.game_id) : [];
    if (game.rated && events.length !== 2) {
      throw new Error("Existing ranked game has an incomplete rating ledger.");
    }
    const summaries = game.rated
      ? await Promise.all([
          getRatingSummary(db, game.white_id),
          getRatingSummary(db, game.black_id)
        ])
      : [null, null];
    if (game.rated && (!summaries[0] || !summaries[1])) {
      throw new Error("Rating summary missing for an already-settled game.");
    }
    return {
      ok: true,
      duplicate: true,
      rated: game.rated,
      game_id: game.game_id,
      rating_events: events,
      white: summaries[0],
      black: summaries[1]
    };
  }

  if (!game.rated) {
    await db.batch([insertFinishedGameStatement(db, game, null)]);
    const persisted = await findExistingGame(db, game);
    if (!persisted) throw new Error("Finished casual game was not persisted.");
    return { ok: true, duplicate: false, rated: false, game_id: game.game_id, rating_events: [] };
  }

  const current = await ensureRatingRows(db, game, game.finished_at);
  const ratingPair = calculateRatingPair({
    whiteRating: Number(current.white.rating),
    blackRating: Number(current.black.rating),
    whiteRatedGames: Number(current.white.rated_games),
    blackRatedGames: Number(current.black.rated_games),
    result: game.result
  });

  const whiteEventId = game.game_id + ":" + game.white_id;
  const blackEventId = game.game_id + ":" + game.black_id;
  const statements = [
    insertFinishedGameStatement(db, game, ratingPair),
    updateRatingStatement(db, game.white_id, whiteEventId, ratingPair.white, game.finished_at),
    insertRatingEventStatement(db, game, game.white_id, game.black_id, ratingPair.white, game.finished_at),
    updateRatingStatement(db, game.black_id, blackEventId, ratingPair.black, game.finished_at),
    insertRatingEventStatement(db, game, game.black_id, game.white_id, ratingPair.black, game.finished_at)
  ];

  await db.batch(statements);

  const events = await getRatingEvents(db, game.game_id);
  if (events.length !== 2) throw new Error("Ranked game rating ledger did not settle both players.");
  const summaries = await Promise.all([
    getRatingSummary(db, game.white_id),
    getRatingSummary(db, game.black_id)
  ]);
  if (!summaries[0] || !summaries[1]) throw new Error("Rating summary missing after settlement.");

  return {
    ok: true,
    duplicate: false,
    rated: true,
    game_id: game.game_id,
    rating_events: events,
    white: summaries[0],
    black: summaries[1]
  };
}
