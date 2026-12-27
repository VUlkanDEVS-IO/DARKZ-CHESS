export const INITIAL_RANKED_WINDOW = 150;
export const RANKED_WINDOW_STEP = 50;
export const RANKED_WINDOW_INTERVAL_MS = 10000;
export const MAX_RANKED_WINDOW = 400;
export const CASUAL_QUEUE_TTL_MS = 120000;
export const RANKED_QUEUE_TTL_MS = 600000;

export function ratingWindowForWait(waitedMs) {
  const waited = Number(waitedMs);
  const safeWait = Number.isFinite(waited) ? Math.max(0, waited) : 0;
  const steps = Math.floor(safeWait / RANKED_WINDOW_INTERVAL_MS);
  return Math.min(
    MAX_RANKED_WINDOW,
    INITIAL_RANKED_WINDOW + steps * RANKED_WINDOW_STEP
  );
}

export function queueExpiryMs(mode) {
  return mode === "ranked" ? RANKED_QUEUE_TTL_MS : CASUAL_QUEUE_TTL_MS;
}

/**
 * Pick the best eligible ranked opponent.
 * Candidates widen their own acceptable rating window as they wait. This lets
 * a newly arriving player match an older waiting player without forcing the
 * newly arriving player to wait the same amount of time.
 */
export function selectRankedOpponent(candidates, {
  userId,
  rating,
  now = Date.now()
} = {}) {
  if (typeof userId !== "string" || !userId.trim()) {
    throw new TypeError("userId must be a non-empty string.");
  }
  if (!Number.isSafeInteger(rating) || rating < 0) {
    throw new TypeError("rating must be a safe integer >= 0.");
  }
  if (!Number.isFinite(Number(now))) {
    throw new TypeError("now must be a finite timestamp.");
  }
  if (!Array.isArray(candidates)) {
    throw new TypeError("candidates must be an array.");
  }

  const eligible = [];
  for (const candidate of candidates) {
    const candidateId = String(candidate?.user_id || "");
    if (!candidateId || candidateId === userId) continue;

    const candidateRating = candidate?.rating == null
      ? 1200
      : Number(candidate.rating);
    const joinedAt = Number(candidate?.joined_at);
    if (!Number.isSafeInteger(candidateRating) || candidateRating < 0) continue;
    if (!Number.isFinite(joinedAt) || joinedAt < 0) continue;

    const difference = Math.abs(rating - candidateRating);
    const allowedDifference = ratingWindowForWait(Number(now) - joinedAt);
    if (difference > allowedDifference) continue;

    eligible.push({
      ...candidate,
      difference,
      allowed_difference: allowedDifference
    });
  }

  eligible.sort((left, right) =>
    left.difference - right.difference ||
    Number(left.joined_at) - Number(right.joined_at) ||
    String(left.user_id).localeCompare(String(right.user_id))
  );
  return eligible[0] || null;
}
