from __future__ import annotations

import atexit
import io
import os
import shutil
import threading
from pathlib import Path

from darkz_game_feedback import classify_move

APP_DIR = Path(__file__).resolve().parent
_POSITION_ENGINE = None
_POSITION_ENGINE_PATH = None
_POSITION_ENGINE_LOCK = threading.RLock()


def shutdown_position_engine():
    """Stop the reusable local analysis process cleanly."""
    global _POSITION_ENGINE, _POSITION_ENGINE_PATH
    with _POSITION_ENGINE_LOCK:
        engine, _POSITION_ENGINE = _POSITION_ENGINE, None
        _POSITION_ENGINE_PATH = None
        if engine is not None:
            try:
                engine.quit()
            except Exception:
                try:
                    engine.close()
                except Exception:
                    pass


atexit.register(shutdown_position_engine)


def find_engine(engine_path=None):
    candidates = []
    if engine_path:
        candidates.append(str(engine_path))
    candidates.append(str(APP_DIR / "engine" / "stockfish"))
    candidates.append("/usr/games/stockfish")
    candidates.append("/usr/bin/stockfish")
    found = shutil.which("stockfish")
    if found:
        candidates.append(found)
    for item in candidates:
        if item and os.path.isfile(item) and os.access(item, os.X_OK):
            return item
    return None


def _empty_summary(reason):
    return {
        "available": False,
        "reason": str(reason),
        "moves": [],
        "counts": {},
        "plies": 0,
        "result": "*",
        "summary": "Análise local indisponível: " + str(reason)
    }


def analyze_pgn(pgn, engine_path=None, limit_ms=250, max_plies=120):
    """Analyze a PGN offline with local UCI Stockfish; never transmits game data."""
    if not isinstance(pgn, str) or not pgn.strip():
        return _empty_summary("O PGN está vazio.")
    executable = find_engine(engine_path)
    if not executable:
        return _empty_summary("Instale um Stockfish ARM64 compatível para análise.")
    try:
        import chess
        import chess.engine
        import chess.pgn
    except Exception:
        return _empty_summary("A biblioteca python-chess não está instalada.")

    try:
        game = chess.pgn.read_game(io.StringIO(pgn))
        if game is None:
            return _empty_summary("O PGN não contém uma partida válida.")
    except Exception as exc:
        return _empty_summary("PGN inválido: " + str(exc))

    try:
        thinking_ms = max(80, min(900, int(limit_ms)))
        maximum = max(1, min(240, int(max_plies)))
    except (TypeError, ValueError):
        thinking_ms, maximum = 250, 120

    engine = None
    moves = []
    counts = {}
    previous_score = None
    board = game.board()
    try:
        engine = chess.engine.SimpleEngine.popen_uci(executable, timeout=8.0)
        options = getattr(engine, "options", {})
        configuration = {}
        if "Threads" in options:
            configuration["Threads"] = 1
        if "Hash" in options:
            configuration["Hash"] = 8
        if configuration:
            engine.configure(configuration)

        for ply, move in enumerate(game.mainline_moves()):
            if ply >= maximum:
                break
            mover = "w" if board.turn == chess.WHITE else "b"
            san = board.san(move)
            is_capture = board.is_capture(move)
            board.push(move)
            try:
                info = engine.analyse(board, chess.engine.Limit(time=thinking_ms / 1000.0))
                score_obj = info["score"].white()
                current_score = score_obj.score(mate_score=100000)
                is_mate = score_obj.is_mate()
                if previous_score is None:
                    label = {"key": "book", "label": "ABERTURA", "symbol": "◇", "loss_cp": 0, "swing_cp": 0}
                else:
                    label = classify_move(previous_score, current_score, mover, is_capture, is_mate)
                previous_score = current_score
            except Exception:
                label = {"key": "unrated", "label": "NÃO AVALIADO", "symbol": "—", "loss_cp": 0, "swing_cp": 0}
            label.update({
                "ply": ply + 1,
                "san": san,
                "from": chess.square_name(move.from_square),
                "to": chess.square_name(move.to_square),
                "mover": mover,
                "is_capture": bool(is_capture),
                "is_check": bool(board.is_check()),
                "is_checkmate": bool(board.is_checkmate())
            })
            moves.append(label)
            counts[label["key"]] = counts.get(label["key"], 0) + 1
    except Exception as exc:
        if not moves:
            return _empty_summary("Falha no Stockfish local: " + str(exc))
    finally:
        if engine is not None:
            try:
                engine.quit()
            except Exception:
                pass

    important = [item for item in moves if item["key"] in ("brilliant", "blunder", "mistake")]
    if important:
        focus = "Destaques: " + ", ".join(
            item["san"] + " (" + item["label"] + ")" for item in important[:4]
        )
    else:
        focus = "Partida sem erros graves detectados nesta análise."
    return {
        "available": True,
        "moves": moves,
        "counts": counts,
        "plies": len(moves),
        "result": str(game.headers.get("Result") or "*"),
        "summary": "%d lances analisados. %s" % (len(moves), focus),
        "engine": Path(executable).name,
        "local_only": True
    }


def analyze_position(fen, engine_path=None, limit_ms=300):
    """Analyze one FEN locally, reusing a small Stockfish process between requests."""
    global _POSITION_ENGINE, _POSITION_ENGINE_PATH
    executable = find_engine(engine_path)
    if not executable:
        return {"available": False, "reason": "Stockfish local nao encontrado.", "local_only": True}
    try:
        import chess
        import chess.engine
        board = chess.Board(str(fen))
        think_ms = max(80, min(800, int(limit_ms)))
        with _POSITION_ENGINE_LOCK:
            if _POSITION_ENGINE is not None and _POSITION_ENGINE_PATH != executable:
                shutdown_position_engine()
            if _POSITION_ENGINE is None:
                engine = chess.engine.SimpleEngine.popen_uci(executable, timeout=8.0)
                _POSITION_ENGINE = engine
                _POSITION_ENGINE_PATH = executable
                options = getattr(engine, "options", {})
                config = {}
                if "Threads" in options:
                    config["Threads"] = 1
                if "Hash" in options:
                    config["Hash"] = 8
                if config:
                    engine.configure(config)
            info = _POSITION_ENGINE.analyse(
                board, chess.engine.Limit(time=think_ms / 1000.0)
            )
            score = info["score"].pov(board.turn)
            best = info.get("pv") or []
            move = board.san(best[0]) if best else "--"
            return {"available": True, "score": score.score(mate_score=100000),
                    "mate": score.mate(), "best_move": move, "depth": info.get("depth", 0),
                    "local_only": True, "engine": Path(executable).name,
                    "engine_reused": True, "think_ms": think_ms}
    except Exception as exc:
        shutdown_position_engine()
        return {"available": False, "reason": str(exc), "local_only": True}
