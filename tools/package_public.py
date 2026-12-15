"""Build the public, skills-only Plugin ZIP from a clean source tree."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED,ZipInfo
import stat
root=Path(__file__).resolve().parents[1]
out=root/'dist/Paper_Visual_Review_V4_ChatGPT_Plugin_public.zip'
paths=[root/'plugin.json',root/'.codex-plugin/plugin.json']
for area in ('assets','skills'):
    paths.extend(p for p in (root/area).rglob('*') if p.is_file() and not any(x.startswith('.') or x=='__pycache__' for x in p.relative_to(root).parts))
out.parent.mkdir(exist_ok=True)
with ZipFile(out,'w',ZIP_DEFLATED,compresslevel=7) as z:
    for p in sorted(paths):
        assert not p.is_symlink()
        assert p.suffix not in {'.pyc','.pdf','.key','.pem','.env','.whl'}
        info=ZipInfo(p.relative_to(root).as_posix(),(2026,12,16,0,0,0))
        info.create_system=3
        info.external_attr=(stat.S_IFREG|0o644)<<16
        info.compress_type=ZIP_DEFLATED
        z.writestr(info,p.read_bytes(),compresslevel=7)
with ZipFile(out) as z: assert z.testzip() is None
print(out)
