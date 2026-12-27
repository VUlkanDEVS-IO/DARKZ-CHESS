from __future__ import annotations

import io
from pathlib import Path

MAX_PGN_BYTES = 2 * 1024 * 1024
MAX_GAMES = 100


def _board_ply(board):
    return (int(board.fullmove_number) - 1) * 2 + (0 if board.turn else 1)


class PgnError(ValueError):
    pass


def _chess_modules():
    try:
        import chess
        import chess.pgn
    except Exception as exc:
        raise PgnError("Chess library unavailable: %s" % exc)
    return chess, chess.pgn


class PgnStudy:
    """In-memory PGN navigator. All side variations remain attached to parent nodes."""

    def __init__(self, game, source_path=None):
        self.game = game
        self.node = game
        self.source_path = str(source_path) if source_path else ""
        self.dirty = False

    @classmethod
    def from_text(cls, text, source_path=None):
        if not isinstance(text, str) or not text.strip():
            raise PgnError("The PGN file is empty.")
        if len(text.encode("utf-8")) > MAX_PGN_BYTES:
            raise PgnError("The PGN exceeds the 2 MB limit.")
        _, pgn = _chess_modules()
        stream = io.StringIO(text)
        studies = []
        errors = []
        while len(studies) < MAX_GAMES:
            try:
                game = pgn.read_game(stream)
            except Exception as exc:
                errors.append(str(exc))
                break
            if game is None:
                break
            if game.errors:
                errors.extend(str(error) for error in game.errors)
            if _board_ply(game.end().board()) == 0 and all(
                game.headers.get(key) in (None, "?", "????.??.??", "*")
                for key in ("Event", "Site", "Date", "Round", "White", "Black", "Result")
            ):
                errors.append("The file does not contain a valid PGN game.")
                continue
            studies.append(cls(game, source_path=source_path))
        if not studies:
            detail = errors[0] if errors else "No valid game was found."
            raise PgnError(detail)
        return studies, errors

    @classmethod
    def from_file(cls, path):
        target = Path(path)
        if target.suffix.lower() != ".pgn":
            raise PgnError("Select a .pgn file.")
        try:
            if target.stat().st_size > MAX_PGN_BYTES:
                raise PgnError("The PGN exceeds the 2 MB limit.")
            content = target.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            raise PgnError("Could not open PGN: %s" % exc)
        return cls.from_text(content, source_path=target)

    @property
    def headers(self):
        return self.game.headers

    @property
    def board(self):
        return self.node.board()

    @property
    def ply(self):
        return _board_ply(self.node.board())

    @property
    def current_san(self):
        return self.node.san() if self.node.parent else ""

    @property
    def current_comment(self):
        return self.node.comment or ""

    @property
    def children(self):
        return list(self.node.variations)

    def first(self):
        self.node = self.game
        return self.node

    def previous(self):
        if self.node.parent is not None:
            self.node = self.node.parent
        return self.node

    def next(self, variation=0):
        children = self.node.variations
        if children:
            index = max(0, min(len(children) - 1, int(variation)))
            self.node = children[index]
        return self.node

    def select_child(self, index):
        return self.next(index)

    def mainline_end(self):
        while self.node.variations:
            self.node = self.node.variations[0]
        return self.node

    def jump_to_ply(self, ply):
        target = max(0, int(ply))
        node = self.game
        while _board_ply(node.board()) < target and node.variations:
            node = node.variations[0]
        self.node = node
        return node

    def tree_rows(self, limit=180):
        rows = []

        def visit(parent, depth, main_path):
            for index, child in enumerate(parent.variations):
                if len(rows) >= limit:
                    return
                rows.append({
                    "ply": _board_ply(child.board()),
                    "san": child.san(),
                    "depth": depth,
                    "mainline": bool(main_path and index == 0),
                    "selected": child is self.node,
                    "comment": child.comment or "",
                    "node": child,
                })
                visit(child, depth + 1, main_path and index == 0)

        visit(self.game, 0, True)
        return rows

    def sibling_index(self):
        if self.node.parent is None:
            return 0
        try:
            return self.node.parent.variations.index(self.node)
        except ValueError:
            return 0

    def sibling_count(self):
        return len(self.node.parent.variations) if self.node.parent else 0

    def export(self):
        _, pgn = _chess_modules()
        return self.game.accept(pgn.StringExporter(headers=True, variations=True, comments=True))

    def save(self, path=None):
        target = Path(path or self.source_path)
        if not str(target):
            raise PgnError("Choose a destination to save the PGN.")
        if target.suffix.lower() != ".pgn":
            target = target.with_suffix(".pgn")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(self.export() + "\n", encoding="utf-8")
        except OSError as exc:
            raise PgnError("Could not save PGN: %s" % exc)
        self.source_path = str(target)
        self.dirty = False
        return target

    def add_comment(self, comment):
        self.node.comment = str(comment)[:1000]
        self.dirty = True

    def summary(self):
        headers = self.headers
        return {
            "event": headers.get("Event", "Untitled game"),
            "white": headers.get("White", "White"),
            "black": headers.get("Black", "Black"),
            "result": headers.get("Result", "*"),
            "date": headers.get("Date", ""),
            "site": headers.get("Site", ""),
            "plies": _board_ply(self.game.end().board()),
            "source": self.source_path,
        }
