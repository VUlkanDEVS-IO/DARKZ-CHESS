"""Build the standalone DARKZ CHESS BUILD004 ArkOS/R36S ZIP.

Usage: python packaging/r36s/build004/make_zip.py client/r36s release-build004/DARKZ-CHESS-R36S-BUILD004.zip
"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib
import stat
import sys

if len(sys.argv) != 3:
    raise SystemExit("usage: make_zip.py <client/r36s source> <output.zip>")

source = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
if not source.is_dir():
    raise SystemExit("source directory does not exist: " + str(source))
engine = source / "engine" / "stockfish"
if not engine.is_file():
    raise SystemExit("missing ARM64 Stockfish binary: " + str(engine))
header = engine.read_bytes()[:20]
if len(header) < 20 or header[:4] != bytes((0x7F, 0x45, 0x4C, 0x46)) or header[4] != 2 or header[5] != 1 or int.from_bytes(header[18:20], "little") != 183:
    raise SystemExit("Stockfish must be a little-endian ELF64 AArch64 binary")
if out == source or source in out.parents:
    raise SystemExit("output ZIP must be outside the source tree")

out.parent.mkdir(parents=True, exist_ok=True)
excluded_dirs = {"__pycache__", ".pytest_cache", ".mypy_cache"}
excluded_suffixes = {".pyc", ".pyo"}
files = []
for path in sorted(source.rglob("*")):
    if not path.is_file():
        continue
    relative = path.relative_to(source)
    if any(part in excluded_dirs for part in relative.parts):
        continue
    if path.suffix.lower() in excluded_suffixes or path.name == ".DS_Store":
        continue
    files.append((path, (Path("DARKZ-CHESS") / relative).as_posix()))

launcher = """#!/bin/sh
HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export PYTHONPATH="$HERE/vendor:$PYTHONPATH"
export SDL_VIDEO_CENTERED=1
cd "$HERE"
PYTHON_BIN=python3
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "DARKZ CHESS: Python 3 não encontrado no ArkOS."
  exit 127
fi
exec "$PYTHON_BIN" "$HERE/darkz_chess.py" "$@"
"""

root_launcher = """#!/bin/sh
HERE="/roms/ports/DARKZ-CHESS"
if [ ! -f "$HERE/darkz_chess.py" ]; then
  echo "DARKZ CHESS BUILD004 não encontrado em $HERE"
  exit 2
fi
export PYTHONPATH="$HERE/vendor:$PYTHONPATH"
export SDL_VIDEO_CENTERED=1
cd "$HERE"
PYTHON_BIN=python3
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "DARKZ CHESS: Python 3 não encontrado no ArkOS."
  exit 127
fi
exec "$PYTHON_BIN" "$HERE/darkz_chess.py" "$@"
"""

install = """DARKZ CHESS — BUILD004 / PACOTE R36S
Alvo: R36S / ArkOS / RK3326 / ARM64 / SDL2 / 640x480

INSTALAÇÃO LIMPA
1. Extraia o conteúdo deste ZIP diretamente em /roms/ports/.
2. Confirme /roms/ports/DARKZ-CHESS/ e /roms/ports/DARKZ-CHESS.sh.
3. Execute: chmod +x /roms/ports/DARKZ-CHESS.sh
4. Atualize a lista Ports no EmulationStation e inicie DARKZ CHESS.

ATUALIZAÇÃO
- Faça backup da pasta DARKZ-CHESS antes de substituir uma instalação anterior.
- O perfil e a sessão DARK LOGIN permanecem em ~/.config/darkz-chess/.
- PGN Studio usa /roms/ports/DARKZ-CHESS/PGN/ como pasta inicial.
- Importe arquivos .pgn; a revisão, comentários, exportação e análise são locais.

BUILD004
- PGN Studio: navegador local, seleção de partidas, árvore de variantes e tabuleiro
  reconstruído da posição selecionada.
- Comentários com teclado virtual; Y salva e L2 cria uma cópia Save As.
- R2 solicita análise da posição pelo Stockfish local, quando disponível.
- Nenhum PGN ou FEN é enviado para o servidor.
- O binário Stockfish incluído é destinado a ARM64/GLIBC <= 2.30; a validação
  final de execução deve ser feita no R36S.
- Build e testes automatizados no PC não substituem a validação física.

REQUISITOS
- Python 3, SDL2, SDL2_image e SDL2_ttf do ArkOS.
- Backend de vídeo KMSDRM ou fbcon.
- Rede apenas para recursos de conta e partidas online; PGN Studio funciona offline.
"""

with ZipFile(out, "w", ZIP_DEFLATED, compresslevel=9) as archive:
    for path, name in files:
        info = ZipInfo(name)
        info.compress_type = ZIP_DEFLATED
        info.external_attr = (0o644 & 0xFFFF) << 16
        archive.writestr(info, path.read_bytes())
    for name, content, mode in [
        ("DARKZ-CHESS/DARKZ-CHESS.sh", launcher, 0o755),
        ("DARKZ-CHESS.sh", root_launcher, 0o755),
        ("DARKZ-CHESS/INSTALL-PT-BR.txt", install, 0o644),
    ]:
        info = ZipInfo(name)
        info.compress_type = ZIP_DEFLATED
        info.external_attr = (mode & 0xFFFF) << 16
        archive.writestr(info, content.encode("utf-8"))

with ZipFile(out) as archive:
    names = archive.namelist()
    assert archive.testzip() is None
    required = {
        "DARKZ-CHESS/darkz_chess.py",
        "DARKZ-CHESS/darkz_pgn.py",
        "DARKZ-CHESS/darkz_analysis.py",
        "DARKZ-CHESS/engine/stockfish",
        "DARKZ-CHESS.sh",
        "DARKZ-CHESS/DARKZ-CHESS.sh",
        "DARKZ-CHESS/INSTALL-PT-BR.txt",
    }
    missing = sorted(required.difference(names))
    if missing:
        raise SystemExit("missing required package files: " + ", ".join(missing))
    assert not any("__pycache__" in name or name.endswith((".pyc", ".pyo")) for name in names)
    assert ((archive.getinfo("DARKZ-CHESS/DARKZ-CHESS.sh").external_attr >> 16) & stat.S_IXUSR)
    assert ((archive.getinfo("DARKZ-CHESS.sh").external_attr >> 16) & stat.S_IXUSR)

print("BUILD004_ZIP_OK files={} bytes={} sha256={}".format(
    len(names), out.stat().st_size, hashlib.sha256(out.read_bytes()).hexdigest()
))
