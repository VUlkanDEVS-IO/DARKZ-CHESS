import assert from "node:assert/strict";
import {
  normalizeMatchOptions,
  getQueuePosition,
  assignPlayers,
  calculateRemainingClocks,
  freezeGameClocks,
  isWaitingGameExpired
} from "../server/worker/src/matchmaking_logic.js";

assert.deepEqual(
  normalizeMatchOptions(),
  { base_ms: 600000, increment_ms: 0 },
  "10+0 is the default time control"
);

assert.deepEqual(
  normalizeMatchOptions({ base_ms: 99999999, increment_ms: 999999 }),
  { base_ms: 1800000, increment_ms: 30000 },
  "time control is capped to safe limits"
);

assert.deepEqual(
  normalizeMatchOptions({ base_ms: "NaN", increment_ms: "bad" }),
  { base_ms: 600000, increment_ms: 0 },
  "non-finite time-control values fall back to defaults"
);

const queue = [
  { user_id: "late", joined_at: 300 },
  { user_id: "tie-b", joined_at: 100 },
  { user_id: "first", joined_at: 50 },
  { user_id: "tie-a", joined_at: 100 }
];
assert.equal(getQueuePosition(queue, "first"), 1);
assert.equal(getQueuePosition(queue, "tie-a"), 2);
assert.equal(getQueuePosition(queue, "tie-b"), 3);
assert.equal(getQueuePosition(queue, "missing"), null);

const alice = { user_id: "alice", username: "Alice" };
const bob = { user_id: "bob", username: "Bob" };
assert.deepEqual(assignPlayers(alice, bob, true), { white: alice, black: bob });
assert.deepEqual(assignPlayers(alice, bob, false), { white: bob, black: alice });
assert.throws(() => assignPlayers(alice, alice, true), /different users/i);

assert.deepEqual(
  calculateRemainingClocks({
    white_ms: 600000,
    black_ms: 600000,
    turn: "w",
    turn_started_at: 1000,
    now: 2500,
    status: "playing"
  }),
  { white_ms: 598500, black_ms: 600000 },
  "only the active side clock is decremented"
);

assert.deepEqual(
  calculateRemainingClocks({
    white_ms: 500,
    black_ms: 600000,
    turn: "w",
    turn_started_at: 1000,
    now: 1800,
    status: "playing"
  }),
  { white_ms: 0, black_ms: 600000 },
  "clock values never become negative"
);

assert.deepEqual(
  calculateRemainingClocks({
    white_ms: 12345,
    black_ms: 54321,
    turn: "b",
    turn_started_at: 1000,
    now: 9000,
    status: "finished"
  }),
  { white_ms: 12345, black_ms: 54321 },
  "finished games freeze both clocks"
);

console.log("DARKZ CHESS MATCHMAKING LOGIC TESTS: PASS");

assert.deepEqual(
  freezeGameClocks({
    white_ms: 600000,
    black_ms: 600000,
    turn: "w",
    turn_started_at: 1000,
    status: "playing"
  }, 12500),
  { white_ms: 588500, black_ms: 600000 },
  "finishing a game snapshots the live clock at the exact finish time"
);

assert.equal(isWaitingGameExpired(1000, 120999, 120000), false);
assert.equal(isWaitingGameExpired(1000, 121000, 120000), true);
assert.equal(isWaitingGameExpired(0, 121000, 120000), false);
