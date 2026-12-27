from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib, stat, sys
source=Path(sys.argv[1])
out=Path(sys.argv[2])
files=[]
for p in sorted(source.rglob('*')):
    if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo'):
        files.append((p, (Path('DARKZ-CHESS')/p.relative_to(source)).as_posix()))
launcher='''#!/bin/sh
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
'''
install='''DARKZ CHESS — BUILD003 / PACOTE DE VALIDAÇÃO
Alvo: R36S / ArkOS / RK3326 / ARM64 / SDL2 / 640x480

INSTALAÇÃO
1. Extraia a pasta DARKZ-CHESS para /roms/ports/
2. Execute chmod +x /roms/ports/DARKZ-CHESS/DARKZ-CHESS.sh
3. Inicie pelo Ports ou terminal.

REQUISITOS
- Python 3 no ArkOS
- SDL2, SDL2_image e SDL2_ttf
- Backend de vídeo KMSDRM ou fbcon
- Rede para DARK LOGIN e multiplayer

ESTADO
Pacote de desenvolvimento/validação, NÃO release final.
Worker BUILD003 ainda não publicado; migration 0002 não aplicada em staging.
Ranked/Elo, Amigos, presença, desafios diretos e perfil/histórico completo não validados ponta a ponta.
BUILD002 permanece separado e inalterado.
'''
with ZipFile(out,'w',ZIP_DEFLATED,compresslevel=9) as z:
    for p,name in files:
        info=ZipInfo(name); info.compress_type=ZIP_DEFLATED
        info.external_attr=(0o644 & 0xffff)<<16
        z.writestr(info,p.read_bytes())
    for name,content,mode in [
        ('DARKZ-CHESS/DARKZ-CHESS.sh',launcher,0o755),
        ('DARKZ-CHESS/INSTALL-PT-BR.txt',install,0o644)]:
        info=ZipInfo(name); info.compress_type=ZIP_DEFLATED
        info.external_attr=(mode & 0xffff)<<16
        z.writestr(info,content.encode('utf-8'))
with ZipFile(out) as z:
    names=z.namelist()
    assert z.testzip() is None
    assert 'DARKZ-CHESS/DARKZ-CHESS.sh' in names
    assert 'DARKZ-CHESS/INSTALL-PT-BR.txt' in names
    assert 'DARKZ-CHESS/darkz_chess.py' in names
    assert not any('__pycache__' in n or n.endswith(('.pyc','.pyo')) for n in names)
    assert ((z.getinfo('DARKZ-CHESS/DARKZ-CHESS.sh').external_attr>>16)&stat.S_IXUSR)
print('ZIP_OK files=',len(names),'bytes=',out.stat().st_size,'sha256=',hashlib.sha256(out.read_bytes()).hexdigest())
