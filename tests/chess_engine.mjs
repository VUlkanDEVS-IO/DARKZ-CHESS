import assert from "node:assert/strict";
import { Chess } from "chess.js";
import { buildMoveSpec } from "../server/worker/src/chess_rules.js";

const opening = new Chess();
assert.equal(opening.perft(3), 8902, "starting position perft depth 3");
assert.deepEqual(opening.moves({ square: "e2" }), ["e3", "e4"]);
opening.move({ from: "e2", to: "e4" });
opening.move({ from: "e7", to: "e5" });
assert.equal(opening.turn(), "w");
assert.equal(opening.fen().split(" ")[0], "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR");

const scholar = new Chess();
for (const san of ["e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#"]) scholar.move(san);
assert.equal(scholar.isCheckmate(), true, "checkmate detection");

const castle = new Chess();
for (const san of ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "O-O"]) castle.move(san);
assert.equal(castle.history().at(-1), "O-O", "castling");

const ep = new Chess();
for (const san of ["e4", "a6", "e5", "d5"]) ep.move(san);
const epMove = ep.move({ from: "e5", to: "d6" });
assert.equal(epMove.isEnPassant(), true, "en passant");

const promotion = new Chess("7k/P7/8/8/8/8/8/7K w - - 0 1");
const promoted = promotion.move({ from: "a7", to: "a8", promotion: "q" });
assert.equal(promoted.promotion, "q");
assert.equal(promotion.get("a8").type, "q");

const defaultPromotion = new Chess("7k/P7/8/8/8/8/8/7K w - - 0 1");
const defaultPromoted = defaultPromotion.move(buildMoveSpec(defaultPromotion, "a7", "a8"));
assert.equal(defaultPromoted.promotion, "q", "default promotion is queen");

const underpromotion = new Chess("7k/P7/8/8/8/8/8/7K w - - 0 1");
const underpromoted = underpromotion.move({ from: "a7", to: "a8", promotion: "n" });
assert.equal(underpromoted.promotion, "n", "underpromotion to knight");
assert.equal(underpromotion.get("a8").type, "n");

const castleThroughCheck = new Chess("r3k2r/8/8/8/2b5/8/8/R3K2R w KQkq - 0 1");
assert.equal(castleThroughCheck.isCheck(), false, "king is not initially in check");
assert.equal(castleThroughCheck.moves().includes("O-O"), false, "cannot castle through an attacked f1 square");

const stalemate = new Chess("k7/2Q5/2K5/8/8/8/8/8 b - - 0 1");
assert.equal(stalemate.isStalemate(), true, "stalemate is drawn");
assert.equal(stalemate.isCheck(), false, "stalemated king is not in check");

const threefold = new Chess();
for (const san of ["Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"]) {
  threefold.move(san);
}
assert.equal(threefold.isThreefoldRepetition(), true, "threefold repetition is detected");

const insufficient = new Chess("8/8/8/8/8/8/4k3/6K1 w - - 0 1");
assert.equal(insufficient.isInsufficientMaterial(), true, "king-only ending is drawn");

const kingExposure = new Chess("4r2k/8/8/8/8/8/4R3/4K3 w - - 0 1");
assert.throws(
  () => kingExposure.move({ from: "e2", to: "d2" }),
  "a pinned rook cannot leave the e-file and expose its king"
);

const pgnRoundTrip = new Chess();
for (const san of ["d4", "d5", "c4", "e6", "Nc3", "Nf6"]) pgnRoundTrip.move(san);
const replay = new Chess();
replay.loadPgn(pgnRoundTrip.pgn(), { strict: false });
assert.equal(replay.fen(), pgnRoundTrip.fen(), "PGN restore preserves position");
assert.equal(replay.history().length, 6);

const illegal = new Chess();
assert.throws(() => illegal.move({ from: "e2", to: "e5" }), "illegal move must be rejected");

console.log("DARKZ CHESS ENGINE TESTS: PASS");
console.log("Perft depth 3: 8902 nodes");
console.log("Checkmate, castling, en passant, promotion, underpromotion, castling-through-check, stalemate, threefold, insufficient material, pins, PGN restore and illegal-move rejection: PASS");
