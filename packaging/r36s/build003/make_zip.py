from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib
import stat
import sys

source = Path(sys.argv[1])
out = Path(sys.argv[2])
files = []
for path in sorted(source.rglob("*")):
    if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".pyo"):
        files.append((path, (Path("DARKZ-CHESS") / path.relative_to(source)).as_posix()))

launcher = """#!/bin/sh
HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export PYTHONPATH="$HERE/vendor${PYTHONPATH:+:$PYTHONPATH}"
export SDL_VIDEO_CENTERED=1
cd "$HERE"
PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "DARKZ CHESS: Python 3 não encontrado no ArkOS."
  exit 127
fi
exec "$PYTHON_BIN" "$HERE/darkz_chess.py" "$@"
"""

root_launcher = """#!/bin/sh
HERE="/roms/ports/DARKZ-CHESS"
if [ ! -f "$HERE/darkz_chess.py" ]; then
  echo "DARKZ CHESS BUILD003.1 não encontrado em $HERE"
  exit 2
fi
export PYTHONPATH="$HERE/vendor${PYTHONPATH:+:$PYTHONPATH}"
export SDL_VIDEO_CENTERED=1
cd "$HERE"
PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "DARKZ CHESS: Python 3 não encontrado no ArkOS."
  exit 127
fi
exec "$PYTHON_BIN" "$HERE/darkz_chess.py" "$@"
"""

install = """DARKZ CHESS — BUILD003.1 / PACOTE INSTALÁVEL
Alvo: R36S / ArkOS / RK3326 / ARM64 / SDL2 / 640x480

INSTALAÇÃO
1. Extraia o conteúdo deste ZIP diretamente em /roms/ports/
2. Confirme que /roms/ports/DARKZ-CHESS/ e /roms/ports/DARKZ-CHESS.sh existem.
3. Execute: chmod +x /roms/ports/DARKZ-CHESS.sh
4. Atualize a lista de Ports no EmulationStation e inicie DARKZ CHESS.

ATUALIZAÇÃO
- Faça backup da pasta DARKZ-CHESS existente antes de extrair sobre uma instalação anterior.
- O perfil e a sessão DARK LOGIN ficam em ~/.config/darkz-chess/, fora da pasta do jogo.

DARK LOGIN E SERVIDOR
- Worker de produção: https://darkz-chess-api.enzolas140.workers.dev
- Login do R36S por QR; a autenticação é aprovada no celular ou computador.
- O banco D1 darkz-chess-db mantém as contas e sessões existentes.
- O esquema aditivo da migration 0003 (device_authorizations e índices) está presente em produção.

REQUISITOS
- Python 3 no ArkOS
- SDL2, SDL2_image e SDL2_ttf
- Backend de vídeo KMSDRM ou fbcon
- Rede para DARK LOGIN e partidas online

VALIDAÇÃO
- Build e testes automatizados passaram no GitHub Actions.
- O pacote contém Stockfish ARM64 compatível com GLIBC até 2.30 e sete SFX originais.
- A validação física completa no R36S (controles, áudio, animações e análise) deve ser concluída no aparelho.
- BUILD002 permanece separado e inalterado.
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
    assert "DARKZ-CHESS/DARKZ-CHESS.sh" in names
    assert "DARKZ-CHESS.sh" in names
    assert "DARKZ-CHESS/INSTALL-PT-BR.txt" in names
    assert "DARKZ-CHESS/darkz_chess.py" in names
    assert not any("__pycache__" in name or name.endswith((".pyc", ".pyo")) for name in names)
    assert ((archive.getinfo("DARKZ-CHESS/DARKZ-CHESS.sh").external_attr >> 16) & stat.S_IXUSR)
    assert ((archive.getinfo("DARKZ-CHESS.sh").external_attr >> 16) & stat.S_IXUSR)

print("ZIP_OK files=", len(names), "bytes=", out.stat().st_size, "sha256=", hashlib.sha256(out.read_bytes()).hexdigest())
