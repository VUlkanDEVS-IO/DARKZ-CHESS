#!/bin/sh
# DARKZ CHESS BUILD003 development validation package
HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export PYTHONPATH="$HERE/vendor${PYTHONPATH:+:$PYTHONPATH}"
export SDL_VIDEO_CENTERED=1
cd "$HERE"
PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "DARKZ CHESS: Python 3 n?o encontrado no ArkOS."
  echo "Instale/ative Python 3 no sistema e tente novamente."
  exit 127
fi
exec "$PYTHON_BIN" "$HERE/darkz_chess.py" "$@"
