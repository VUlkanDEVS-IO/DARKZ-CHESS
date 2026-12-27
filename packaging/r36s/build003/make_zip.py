from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib, stat, sys
source=Path(sys.argv[1])
out=Path(sys.argv[2])
with ZipFile(out,'w',ZIP_DEFLATED,compresslevel=9) as z:
    for p in sorted(source.rglob('*')):
        if not p.is_file() or '__pycache__' in p.parts or p.suffix in ('.pyc','.pyo'):
            continue
        name=(Path('DARKZ-CHESS')/p.relative_to(source)).as_posix()
        info=ZipInfo(name)
        info.compress_type=ZIP_DEFLATED
        mode=0o755 if p.name.endswith('.sh') else 0o644
        info.external_attr=(mode & 0xffff)<<16
        z.writestr(info,p.read_bytes())
with ZipFile(out) as z:
    assert z.testzip() is None
    assert 'DARKZ-CHESS/DARKZ-CHESS.sh' in z.namelist()
    assert 'DARKZ-CHESS/darkz_chess.py' in z.namelist()
    assert not any('__pycache__' in n or n.endswith(('.pyc','.pyo')) for n in z.namelist())
    assert ((z.getinfo('DARKZ-CHESS/DARKZ-CHESS.sh').external_attr>>16)&stat.S_IXUSR)
print('Created:',out)
print('Files:',len(z.namelist()))
print('Bytes:',out.stat().st_size)
print('SHA256:',hashlib.sha256(out.read_bytes()).hexdigest())
