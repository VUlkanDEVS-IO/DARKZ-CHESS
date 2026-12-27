export function buildMoveSpec(chess, from, to, promotion = "") {
  const spec = { from, to };
  const piece = chess.get(from);
  const isPromotionMove =
    piece?.type === "p" &&
    ((piece.color === "w" && to[1] === "8") || (piece.color === "b" && to[1] === "1"));

  if (promotion) {
    if (!["q", "r", "b", "n"].includes(promotion)) {
      throw new Error("Invalid promotion piece.");
    }
    spec.promotion = promotion;
  } else if (isPromotionMove) {
    spec.promotion = "q";
  }
  return spec;
}
