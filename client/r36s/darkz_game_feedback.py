from __future__ import annotations

import time


def _square_position(square, black=False):
    value = str(square or "")
    if len(value) != 2 or value[0] not in "abcdefgh" or value[1] not in "12345678":
        raise ValueError("Invalid chess square: " + value)
    file_index = ord(value[0]) - ord("a")
    rank = int(value[1])
    if black:
        return (7 - file_index, rank - 1)
    return (file_index, 8 - rank)


class MoveAnimation:
    """Small eased board-space interpolation for one moving chess piece."""

    def __init__(self):
        self.active = False
        self.started_at = 0.0
        self.duration = 0.20
        self.source = (0.0, 0.0)
        self.target = (0.0, 0.0)
        self.piece = None
        self.captured = False
        self.move = None

    def start(self, move, piece, captured=False, now=None, duration=0.20, black=False):
        if not isinstance(move, dict):
            raise ValueError("Move animation needs from/to square names.")
        self.source = _square_position(move.get("from"), black)
        self.target = _square_position(move.get("to"), black)
        self.started_at = time.monotonic() if now is None else float(now)
        self.duration = max(0.08, min(0.45, float(duration)))
        self.piece = piece
        self.captured = bool(captured)
        self.move = dict(move)
        self.active = True

    def position(self, now=None):
        if not self.active:
            return None
        current = time.monotonic() if now is None else float(now)
        raw = max(0.0, min(1.0, (current - self.started_at) / self.duration))
        # Smoothstep avoids an abrupt start/stop while keeping a short move.
        eased = raw * raw * (3.0 - 2.0 * raw)
        x = self.source[0] + (self.target[0] - self.source[0]) * eased
        y = self.source[1] + (self.target[1] - self.source[1]) * eased
        done = raw >= 1.0
        if done:
            self.active = False
        return (x, y, eased, done)


def classify_result(result, reason="", local=False, player_color="w", status="finished"):
    result = str(result or "")
    reason_key = str(reason or "").strip().lower().replace("-", "_").replace(" ", "_")
    player_color = "b" if str(player_color).lower().startswith("b") else "w"

    if status == "aborted" or reason_key in ("aborted", "opponent_timeout", "server_error", "cancelled"):
        return {
            "outcome": "aborted", "title": "PARTIDA CANCELADA",
            "subtitle": "A partida terminou antes de um resultado válido.",
            "reason": reason_key or "aborted", "is_draw": False
        }

    if "stalemate" in reason_key or "afogamento" in reason_key:
        return {
            "outcome": "stalemate", "title": "AFOGAMENTO",
            "subtitle": "O rei não está em xeque e não existe lance legal. É empate.",
            "reason": "stalemate", "is_draw": True
        }

    if result in ("1/2-1/2", "draw", "½-½"):
        subtitle = "Empate por acordo."
        if "repetition" in reason_key:
            subtitle = "Empate por repetição."
        elif "insufficient" in reason_key:
            subtitle = "Material insuficiente para dar xeque-mate."
        elif "timeout" in reason_key or "time" in reason_key:
            subtitle = "Empate por tempo: o adversário não tinha material para vencer."
        elif "fifty" in reason_key or "50" in reason_key:
            subtitle = "Empate pela regra dos cinquenta lances."
        return {
            "outcome": "draw", "title": "EMPATE",
            "subtitle": subtitle, "reason": reason_key or "draw", "is_draw": True
        }

    if result not in ("1-0", "0-1"):
        return {
            "outcome": "unknown", "title": "PARTIDA FINALIZADA",
            "subtitle": "O servidor encerrou a partida.",
            "reason": reason_key or "unknown", "is_draw": False
        }

    winner = "w" if result == "1-0" else "b"
    won = winner == player_color
    outcome = "win" if won else "loss"
    if "checkmate" in reason_key or "mate" in reason_key:
        title = "XEQUE-MATE — VOCÊ GANHOU" if won else "XEQUE-MATE — VOCÊ PERDEU"
        subtitle = "Vitória por xeque-mate." if won else "Derrota por xeque-mate."
    elif "timeout" in reason_key or "time" in reason_key:
        title = "VOCÊ GANHOU" if won else "VOCÊ PERDEU"
        subtitle = "Vitória por tempo." if won else "Seu tempo acabou."
    elif "resign" in reason_key or "abandon" in reason_key:
        title = "VOCÊ GANHOU" if won else "VOCÊ PERDEU"
        subtitle = "O adversário abandonou." if won else "Você abandonou a partida."
    else:
        title = "VOCÊ GANHOU" if won else "VOCÊ PERDEU"
        subtitle = "Parabéns pela vitória!" if won else "Boa partida. Tente novamente."
    return {
        "outcome": outcome, "title": title, "subtitle": subtitle,
        "reason": reason_key or "finished", "is_draw": False
    }


def result_actions(outcome):
    if outcome == "aborted":
        return ("rematch", "menu")
    return ("rematch", "analyze", "menu")


MOVE_LABELS = {
    "brilliant": ("BRILHANTE", "!!"),
    "great": ("ÓTIMO", "★"),
    "best": ("MELHOR", "✓"),
    "good": ("BOM", "•"),
    "inaccuracy": ("IMPRECISÃO", "?!"),
    "mistake": ("ERRO", "?"),
    "blunder": ("BLUNDER", "??"),
}


def classify_move(previous_score_cp, current_score_cp, mover, is_capture=False, is_mate=False):
    """Classify centipawn evaluations, both measured from White's perspective."""
    before_white = float(previous_score_cp)
    after_white = float(current_score_cp)
    mover = "b" if str(mover).lower().startswith("b") else "w"
    direction = 1.0 if mover == "w" else -1.0
    swing = (after_white - before_white) * direction
    loss = max(0.0, -swing)

    if is_mate or (is_capture and swing >= 150):
        key = "brilliant"
    elif swing >= 100:
        key = "great"
    elif loss <= 10:
        key = "best"
    elif loss <= 30:
        key = "great"
    elif loss <= 70:
        key = "good"
    elif loss <= 140:
        key = "inaccuracy"
    elif loss <= 250:
        key = "mistake"
    else:
        key = "blunder"
    label, symbol = MOVE_LABELS[key]
    return {
        "key": key, "label": label, "symbol": symbol,
        "loss_cp": int(round(loss)), "swing_cp": int(round(swing))
    }
