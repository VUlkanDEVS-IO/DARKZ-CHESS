export const INITIAL_RATING = 1200;
export const PROVISIONAL_GAMES = 30;
export const PROVISIONAL_K = 40;
export const ESTABLISHED_K = 20;
export const RATING_POOL_RAPID = "rapid";

function safeInteger(value, name, minimum = 0) {
  if (!Number.isSafeInteger(value) || value < minimum) {
    throw new TypeError(name + " must be a safe integer >= " + minimum + ".");
  }
  return value;
}

export function kFactorForGames(ratedGames) {
  const games = safeInteger(ratedGames, "ratedGames");
  return games < PROVISIONAL_GAMES ? PROVISIONAL_K : ESTABLISHED_K;
}

export function expectedScore(playerRating, opponentRating) {
  const player = safeInteger(playerRating, "playerRating");
  const opponent = safeInteger(opponentRating, "opponentRating");
  return 1 / (1 + (10 ** ((opponent - player) / 400)));
}

export function roundHalfAwayFromZero(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new TypeError("value must be a finite number.");
  }
  const magnitude = Math.floor(Math.abs(value) + 0.5);
  return Math.sign(value) * magnitude;
}

export function scoreForResult(result, side) {
  if (side !== "white" && side !== "black") {
    throw new TypeError('side must be "white" or "black".');
  }
  if (result === "1-0") return side === "white" ? 1 : 0;
  if (result === "0-1") return side === "white" ? 0 : 1;
  if (result === "1/2-1/2") return 0.5;
  throw new TypeError("result must be 1-0, 0-1 or 1/2-1/2.");
}

export function calculateRatingChange({ rating, opponentRating, ratedGames, score } = {}) {
  const before = safeInteger(rating, "rating");
  const opponent = safeInteger(opponentRating, "opponentRating");
  const gamesBefore = safeInteger(ratedGames, "ratedGames");
  if (![0, 0.5, 1].includes(score)) {
    throw new TypeError("score must be 0, 0.5 or 1.");
  }

  const expected = expectedScore(before, opponent);
  const k = kFactorForGames(gamesBefore);
  const roundedDelta = roundHalfAwayFromZero(k * (score - expected));
  const after = Math.max(0, before + roundedDelta);

  return {
    before,
    opponent_rating: opponent,
    rated_games_before: gamesBefore,
    rated_games_after: gamesBefore + 1,
    expected_score: expected,
    actual_score: score,
    k_factor: k,
    delta: after - before,
    after
  };
}

export function calculateRatingPair({
  whiteRating,
  blackRating,
  whiteRatedGames,
  blackRatedGames,
  result
} = {}) {
  const whiteScore = scoreForResult(result, "white");
  const blackScore = scoreForResult(result, "black");

  return {
    pool: RATING_POOL_RAPID,
    result,
    white: calculateRatingChange({
      rating: whiteRating,
      opponentRating: blackRating,
      ratedGames: whiteRatedGames,
      score: whiteScore
    }),
    black: calculateRatingChange({
      rating: blackRating,
      opponentRating: whiteRating,
      ratedGames: blackRatedGames,
      score: blackScore
    })
  };
}
