from __future__ import print_function

import os
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
VENDOR_DIR = APP_DIR / "vendor"
if str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

import chess
import chess.engine

ENGINE_PATH = APP_DIR / "engine" / "stockfish"

BOT_LEVELS = (
    {"name": "FÁCIL", "description": "Para aprender sem pressão", "skill": 1, "think": 0.18, "depth": 1},
    {"name": "NORMAL", "description": "Um desafio equilibrado", "skill": 8, "think": 0.35, "depth": 2},
    {"name": "FORTE", "description": "Para testar suas táticas", "skill": 16, "think": 0.55, "depth": 3},
)

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 335,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000,
}


def _parse_square(value):
    name = str(value or "")
    if len(name) != 2 or name[0] not in "abcdefgh" or name[1] not in "12345678":
        raise ValueError("Casa inválida.")
    return chess.square(ord(name[0]) - ord("a"), int(name[1]) - 1)


def _material_score(board):
    if board.is_checkmate():
        return -100000
    if board.is_stalemate() or board.is_insufficient_material() or board.is_seventyfive_moves() or board.is_fivefold_repetition():
        return 0
    score = 0
    for square, piece in board.piece_map().items():
        value = PIECE_VALUES[piece.piece_type]
        file_index = chess.square_file(square)
        rank_index = chess.square_rank(square)
        center = 7 - (abs(file_index * 2 - 7) + abs(rank_index * 2 - 7)) / 2.0
        positional = center * (2 if piece.piece_type in (chess.KNIGHT, chess.BISHOP) else 0.7)
        contribution = value + positional
        score += contribution if piece.color == chess.WHITE else -contribution
    if board.is_check():
        score += -22 if board.turn == chess.WHITE else 22
    return score if board.turn == chess.WHITE else -score


def _move_order_score(board, move):
    value = 0
    if board.is_capture(move):
        victim = board.piece_at(move.to_square)
        attacker = board.piece_at(move.from_square)
        victim_value = PIECE_VALUES[victim.piece_type] if victim else 100
        attacker_value = PIECE_VALUES[attacker.piece_type] if attacker else 100
        value += 1000 + victim_value - attacker_value // 10
    if move.promotion:
        value += 800 + PIECE_VALUES.get(move.promotion, 0)
    if board.gives_check(move):
        value += 150
    return value


class LocalBotGame(object):
    """Offline chess game with Stockfish UCI or a bounded Python fallback."""

    def __init__(self, level=1, engine_factory=None, engine_path=None):
        self.level = max(0, min(len(BOT_LEVELS) - 1, int(level)))
        self.bot = BOT_LEVELS[self.level]
        self.board = chess.Board()
        self.engine = None
        self.engine_kind = "python"
        self.last_move = None
        self.closed = False
        self._fallback_deadline = 0.0
        self._nodes = 0
        self._engine_path = Path(engine_path) if engine_path else ENGINE_PATH
        try:
            if engine_factory is not None:
                self.engine = engine_factory()
                self.engine_kind = "uci"
            elif self._engine_path.is_file() and os.access(str(self._engine_path), os.X_OK):
                self.engine = chess.engine.SimpleEngine.popen_uci(
                    str(self._engine_path), timeout=10.0
                )
                self.engine_kind = "stockfish"
            if self.engine is not None:
                self._configure_engine()
        except Exception:
            self.close()
            self.engine = None
            self.engine_kind = "python"
            # A broken/missing UCI engine must not disable the Python fallback.
            self.closed = False

    def _configure_engine(self):
        available = getattr(self.engine, "options", {})
        options = {}
        if "Threads" in available:
            options["Threads"] = 1
        if "Hash" in available:
            options["Hash"] = 8
        if "Skill Level" in available:
            options["Skill Level"] = int(self.bot["skill"])
        if options:
            self.engine.configure(options)

    def legal_targets(self, from_square):
        try:
            square = _parse_square(from_square)
        except ValueError:
            return []
        return [
            chess.square_name(move.to_square)
            for move in self.board.legal_moves
            if move.from_square == square
        ]

    def _move_record(self, move, san):
        return {
            "uci": move.uci(),
            "san": san,
            "from": chess.square_name(move.from_square),
            "to": chess.square_name(move.to_square),
            "captured": bool(move in self.board.move_stack and False),
            "color": "w" if self.board.turn == chess.BLACK else "b",
            "check": bool(self.board.is_check()),
            "checkmate": bool(self.board.is_checkmate()),
        }

    def _apply_move(self, move):
        san = self.board.san(move)
        record = {
            "uci": move.uci(),
            "san": san,
            "from": chess.square_name(move.from_square),
            "to": chess.square_name(move.to_square),
            "captured": self.board.is_capture(move),
            "color": "w" if self.board.turn == chess.WHITE else "b",
        }
        self.board.push(move)
        record["check"] = bool(self.board.is_check())
        record["checkmate"] = bool(self.board.is_checkmate())
        self.last_move = record
        return record

    def push_player_move(self, from_square, to_square, promotion=chess.QUEEN):
        if self.closed or self.board.is_game_over():
            raise RuntimeError("A partida já terminou.")
        if self.board.turn != chess.WHITE:
            raise RuntimeError("Aguarde a jogada do bot.")
        source = _parse_square(from_square)
        target = _parse_square(to_square)
        piece = self.board.piece_at(source)
        promote = promotion if piece and piece.piece_type == chess.PAWN and chess.square_rank(target) in (0, 7) else None
        move = chess.Move(source, target, promotion=promote)
        if move not in self.board.legal_moves:
            raise RuntimeError("Jogada ilegal.")
        return self._apply_move(move)

    def _fallback_search(self, depth, alpha, beta, deadline):
        self._nodes += 1
        if (self._nodes & 63) == 0 and time.monotonic() >= deadline:
            raise TimeoutError("search deadline")
        if depth <= 0 or self.board.is_game_over():
            return _material_score(self.board), None
        moves = list(self.board.legal_moves)
        moves.sort(key=lambda move: _move_order_score(self.board, move), reverse=True)
        best_move = None
        best_score = -1000000
        for move in moves:
            self.board.push(move)
            try:
                score, _ = self._fallback_search(depth - 1, -beta, -alpha, deadline)
                score = -score
            finally:
                # Always restore the root board when a bounded search aborts.
                self.board.pop()
            if score > best_score:
                best_score = score
                best_move = move
            alpha = max(alpha, score)
            if alpha >= beta:
                break
        return best_score, best_move

    def _choose_fallback_move(self):
        if self.board.is_game_over():
            return None
        deadline = time.monotonic() + float(self.bot["think"])
        self._fallback_deadline = deadline
        best_move = None
        depth_limit = int(self.bot["depth"])
        for depth in range(1, depth_limit + 1):
            self._nodes = 0
            try:
                _, candidate = self._fallback_search(depth, -1000000, 1000000, deadline)
                if candidate is not None:
                    best_move = candidate
            except TimeoutError:
                break
            if time.monotonic() >= deadline:
                break
        if best_move is None:
            moves = list(self.board.legal_moves)
            if moves:
                best_move = moves[0]
        return best_move

    def choose_bot_move(self):
        if self.closed or self.board.is_game_over():
            return None
        if self.board.turn != chess.BLACK:
            raise RuntimeError("A vez do bot ainda não chegou.")
        if self.engine is not None:
            try:
                result = self.engine.play(
                    self.board,
                    chess.engine.Limit(time=float(self.bot["think"]))
                )
                if result.move in self.board.legal_moves:
                    return result.move.uci()
            except Exception:
                try:
                    self.engine.quit()
                except Exception:
                    pass
                self.engine = None
                self.engine_kind = "python"
        move = self._choose_fallback_move()
        return move.uci() if move else None

    def apply_bot_move(self, uci):
        if self.closed or self.board.is_game_over():
            raise RuntimeError("A partida já terminou.")
        if self.board.turn != chess.BLACK:
            raise RuntimeError("A vez do bot ainda não chegou.")
        try:
            move = chess.Move.from_uci(str(uci))
        except Exception:
            raise RuntimeError("O bot retornou um lance inválido.")
        if move not in self.board.legal_moves:
            raise RuntimeError("O bot retornou um lance ilegal.")
        return self._apply_move(move)

    def status(self):
        if self.board.is_checkmate():
            result, reason, status = ("0-1" if self.board.turn == chess.WHITE else "1-0"), "checkmate", "finished"
        elif self.board.is_stalemate():
            result, reason, status = "1/2-1/2", "stalemate", "finished"
        elif self.board.is_insufficient_material():
            result, reason, status = "1/2-1/2", "insufficient_material", "finished"
        elif self.board.is_seventyfive_moves():
            result, reason, status = "1/2-1/2", "seventyfive_moves", "finished"
        elif self.board.is_fivefold_repetition():
            result, reason, status = "1/2-1/2", "fivefold_repetition", "finished"
        else:
            result, reason, status = "", "", "playing"
        return {
            "status": status,
            "result": result,
            "result_reason": reason,
            "turn": "w" if self.board.turn == chess.WHITE else "b",
            "fen": self.board.fen(),
            "pgn": self._pgn(),
            "ply": len(self.board.move_stack),
            "check": bool(self.board.is_check()),
            "last_move": dict(self.last_move or {}),
            "engine": self.engine_kind,
        }

    def _pgn(self):
        import io
        import chess.pgn
        game = chess.pgn.Game.from_board(self.board)
        output = io.StringIO()
        print(game, file=output)
        return output.getvalue()

    def claim_draw(self):
        return bool(self.board.can_claim_draw())

    def close(self):
        self.closed = True
        if self.engine is not None:
            try:
                self.engine.quit()
            except Exception:
                pass
        self.engine = None
