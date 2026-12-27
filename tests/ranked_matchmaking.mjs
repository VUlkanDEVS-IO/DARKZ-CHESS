import assert from "node:assert/strict";
import {
  ratingWindowForWait,
  selectRankedOpponent,
  queueExpiryMs,
  RANKED_QUEUE_TTL_MS,
  CASUAL_QUEUE_TTL_MS
} from "../server/worker/src/ranked_matchmaking.js";

assert.equal(ratingWindowForWait(0), 150);
assert.equal(ratingWindowForWait(9999), 150);
assert.equal(ratingWindowForWait(10000), 200);
assert.equal(ratingWindowForWait(50000), 400);
assert.equal(ratingWindowForWait(180000), 400);
assert.equal(ratingWindowForWait(-1), 150);
assert.equal(RANKED_QUEUE_TTL_MS, 600000);
assert.equal(queueExpiryMs("ranked"), 600000);
assert.equal(queueExpiryMs("casual"), CASUAL_QUEUE_TTL_MS);

const now = 200000;
const candidates = [
  { user_id: "old-far", username: "OldFar", rating: 1600, joined_at: 100000 },
  { user_id: "near-newer", username: "NearNewer", rating: 1240, joined_at: 190000 },
  { user_id: "near-older", username: "NearOlder", rating: 1240, joined_at: 180000 },
  { user_id: "current", username: "Current", rating: 1200, joined_at: 1000 },
  { user_id: "outside", username: "Outside", rating: 1500, joined_at: 199000 }
];

const selected = selectRankedOpponent(candidates, {
  userId: "current",
  rating: 1200,
  now
});
assert.equal(selected.user_id, "near-older",
  "choose closest rating, then oldest queue entry");
assert.equal(selected.difference, 40);
assert.equal(selected.allowed_difference, 250);

const expanded = selectRankedOpponent([
  { user_id: "expanded", username: "Expanded", rating: 1390, joined_at: 150000 }
], { userId: "current", rating: 1200, now });
assert.equal(expanded.user_id, "expanded");
assert.equal(expanded.allowed_difference, 400);

const noSelf = selectRankedOpponent([
  { user_id: "current", username: "Current", rating: 1200, joined_at: 1 }
], { userId: "current", rating: 1200, now });
assert.equal(noSelf, null, "never pair the same account");

const outsideMax = selectRankedOpponent([
  { user_id: "too-far", username: "TooFar", rating: 1601, joined_at: 1 }
], { userId: "current", rating: 1200, now });
assert.equal(outsideMax, null, "never exceed the maximum 400-point range");

assert.equal(selectRankedOpponent([], { userId: "current", rating: 1200, now }), null);
assert.throws(() => selectRankedOpponent(candidates, {
  userId: "current", rating: -1, now
}), /rating/i);

console.log("DARKZ CHESS RANKED MATCHMAKING LOGIC TESTS: PASS");

