export const DEFAULT_BASE_MS = 600000;
export const DEFAULT_INCREMENT_MS = 0;
export const MIN_BASE_MS = 60000;
export const MAX_BASE_MS = 1800000;
export const MAX_INCREMENT_MS = 30000;

function finiteInteger(value, fallback) {
  const number = Number(value);
  return Number.isFinite(number) ? Math.trunc(number) : fallback;
}

export function normalizeMatchOptions(options = {}) {
  const base = finiteInteger(options?.base_ms ?? DEFAULT_BASE_MS, DEFAULT_BASE_MS);
  const increment = finiteInteger(options?.increment_ms ?? DEFAULT_INCREMENT_MS, DEFAULT_INCREMENT_MS);
  return {
    base_ms: Math.max(MIN_BASE_MS, Math.min(MAX_BASE_MS, base)),
    increment_ms: Math.max(0, Math.min(MAX_INCREMENT_MS, increment))
  };
}

export function getQueuePosition(queueRows, userId) {
  if (!Array.isArray(queueRows) || !userId) return null;
  const ordered = [...queueRows].sort((left, right) => {
    const timeDifference = Number(left.joined_at) - Number(right.joined_at);
    if (Number.isFinite(timeDifference) && timeDifference !== 0) return timeDifference;
    return String(left.user_id).localeCompare(String(right.user_id));
  });
  const index = ordered.findIndex(row => String(row.user_id) === String(userId));
  return index < 0 ? null : index + 1;
}

export function assignPlayers(first, second, firstIsWhite) {
  const firstId = String(first?.user_id || "");
  const secondId = String(second?.user_id || "");
  if (!firstId || !secondId || firstId === secondId) {
    throw new Error("Players must be different users.");
  }
  return firstIsWhite
    ? { white: first, black: second }
    : { white: second, black: first };
}

export function calculateRemainingClocks({
  white_ms = 0,
  black_ms = 0,
  turn = "w",
  turn_started_at = 0,
  now = Date.now(),
  status = "waiting_players"
} = {}) {
  let white = Math.max(0, finiteInteger(white_ms, 0));
  let black = Math.max(0, finiteInteger(black_ms, 0));
  if (status === "playing" && (turn === "w" || turn === "b")) {
    const started = finiteInteger(turn_started_at, 0);
    const current = finiteInteger(now, Date.now());
    const elapsed = Math.max(0, current - started);
    if (started > 0) {
      if (turn === "w") white = Math.max(0, white - elapsed);
      else black = Math.max(0, black - elapsed);
    }
  }
  return { white_ms: white, black_ms: black };
}

export function freezeGameClocks(row, now = Date.now()) {
  return calculateRemainingClocks({
    white_ms: row?.white_ms,
    black_ms: row?.black_ms,
    turn: row?.turn,
    turn_started_at: row?.turn_started_at,
    now,
    status: row?.status
  });
}

export function isWaitingGameExpired(updatedAt, now = Date.now(), ttlMs = 120000) {
  const started = finiteInteger(updatedAt, 0);
  const current = finiteInteger(now, Date.now());
  const ttl = Math.max(1, finiteInteger(ttlMs, 120000));
  return started > 0 && current - started >= ttl;
}
