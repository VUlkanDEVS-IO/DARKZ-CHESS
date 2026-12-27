import assert from "node:assert/strict";
import {
  INITIAL_RATING,
  PROVISIONAL_GAMES,
  PROVISIONAL_K,
  ESTABLISHED_K,
  kFactorForGames,
  expectedScore,
  roundHalfAwayFromZero,
  scoreForResult,
  calculateRatingChange,
  calculateRatingPair
} from "../server/worker/src/rating_logic.js";

assert.equal(INITIAL_RATING, 1200);
assert.equal(PROVISIONAL_GAMES, 30);
assert.equal(kFactorForGames(0), PROVISIONAL_K);
assert.equal(kFactorForGames(29), PROVISIONAL_K);
assert.equal(kFactorForGames(30), ESTABLISHED_K);
assert.equal(kFactorForGames(300), ESTABLISHED_K);

assert.equal(expectedScore(1200, 1200), 0.5);
assert.ok(Math.abs(expectedScore(1200, 1400) - 0.2402530733520421) < 1e-12);
assert.ok(Math.abs(expectedScore(1400, 1200) - 0.7597469266479578) < 1e-12);

assert.equal(roundHalfAwayFromZero(2.5), 3);
assert.equal(roundHalfAwayFromZero(-2.5), -3);
assert.equal(roundHalfAwayFromZero(2.49), 2);
assert.equal(roundHalfAwayFromZero(-2.49), -2);
assert.equal(roundHalfAwayFromZero(0), 0);

assert.equal(scoreForResult("1-0", "white"), 1);
assert.equal(scoreForResult("1-0", "black"), 0);
assert.equal(scoreForResult("0-1", "white"), 0);
assert.equal(scoreForResult("0-1", "black"), 1);
assert.equal(scoreForResult("1/2-1/2", "white"), 0.5);
assert.equal(scoreForResult("1/2-1/2", "black"), 0.5);

const equalNewWin = calculateRatingPair({
  whiteRating: 1200, blackRating: 1200,
  whiteRatedGames: 0, blackRatedGames: 0, result: "1-0"
});
assert.equal(equalNewWin.white.delta, 20);
assert.equal(equalNewWin.black.delta, -20);
assert.equal(equalNewWin.white.after, 1220);
assert.equal(equalNewWin.black.after, 1180);
assert.equal(equalNewWin.white.rated_games_after, 1);

const establishedWin = calculateRatingPair({
  whiteRating: 1200, blackRating: 1200,
  whiteRatedGames: 30, blackRatedGames: 30, result: "1-0"
});
assert.equal(establishedWin.white.delta, 10);
assert.equal(establishedWin.black.delta, -10);

const mixedProvisionalAndEstablished = calculateRatingPair({
  whiteRating: 1200, blackRating: 1200,
  whiteRatedGames: 0, blackRatedGames: 30, result: "1-0"
});
assert.equal(mixedProvisionalAndEstablished.white.delta, 20);
assert.equal(mixedProvisionalAndEstablished.black.delta, -10,
  "each player's K is based on that player's own rated game count");

const upset = calculateRatingChange({
  rating: 1200, opponentRating: 1400, ratedGames: 0, score: 1
});
assert.equal(upset.delta, 30);

const expectedLoss = calculateRatingChange({
  rating: 1200, opponentRating: 1400, ratedGames: 0, score: 0
});
assert.equal(expectedLoss.delta, -10);

const draw = calculateRatingPair({
  whiteRating: 1200, blackRating: 1200,
  whiteRatedGames: 0, blackRatedGames: 0, result: "1/2-1/2"
});
assert.equal(draw.white.delta, 0);
assert.equal(draw.black.delta, 0);

const floor = calculateRatingChange({
  rating: 0, opponentRating: 2000, ratedGames: 0, score: 0
});
assert.equal(floor.after, 0);
assert.equal(floor.delta, 0, "ratings are floored at zero");

assert.throws(() => kFactorForGames(-1), /safe integer/i);
assert.throws(() => expectedScore(-1, 1200), /safe integer/i);
assert.throws(() => expectedScore(1200.5, 1200), /safe integer/i);
assert.throws(() => roundHalfAwayFromZero(Number.NaN), /finite number/i);
assert.throws(() => scoreForResult("void", "white"), /result must be/i);
assert.throws(() => scoreForResult("1-0", "player"), /side must be/i);
assert.throws(() => calculateRatingChange({
  rating: 1200, opponentRating: 1200, ratedGames: 0, score: 0.25
}), /score must be/i);

console.log("DARKZ CHESS RATING LOGIC TESTS: PASS");
