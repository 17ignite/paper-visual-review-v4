from __future__ import annotations

import json
import re
import shutil
import stat
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile, ZIP_DEFLATED

SCRATCH_ID = re.compile(r"review-[a-z0-9_]{8}\Z")
TEMP_FILE = re.compile(r"(?:preview(?:-?(?:390|1440))?|contact(?:-sheet)?|visual[-_]contact|montage|draft[-_]preview)\.(?:png|jpe?g|html)\Z", re.I)
ASSET = re.compile(r"assets/[^/\\:#?*\"<>|\x00-\x1f]+\.(?:png|jpe?g)\Z", re.I)


def _raw(path):
    """Reject symbolic links/junctions and special files in artifact trees."""
    if path.is_symlink():
        raise ValueError("Symbolic link not allowed: " + path.name)
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError("Reparse point not allowed: " + path.name)
    return info.st_mode


def _file(path):
    if not stat.S_ISREG(_raw(path)):
        raise ValueError("Not a regular file: " + path.name)
    return path


def _dir(path):
    if not stat.S_ISDIR(_raw(path)):
        raise ValueError("Not a real directory: " + path.name)
    return path


def _inside(engine, root, rel):
    p = root / rel
    checked = engine.inside(root, rel)
    if checked != p:
        raise ValueError("Symlinked artifact: " + rel)
    return _file(p)


class _ImageReferences(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            attributes = dict(attrs)
            if "srcset" in attributes:
                raise ValueError("Reading HTML cannot depend on srcset")
            self.images.append(unquote(attributes.get("src") or ""))


def _items(engine, out, row):
    issues = engine.check_report(out, row)
    if issues:
        raise ValueError(f"Cannot deliver invalid report {row['paper_id']}: {issues}")
    if not row.get("md_path") or not row.get("html_path"):
        raise ValueError("Delivery requires both Markdown and offline HTML")
    md = _inside(engine, out, row["md_path"])
    html = _inside(engine, out, row["html_path"])
    if not row.get("generated_md_sha256") or engine.filehash(md) != row["generated_md_sha256"]:
        raise ValueError("Markdown differs from committed version; revalidate and recommit it")
    parsed = _ImageReferences()
    page = html.read_text(encoding="utf-8-sig")
    source = md.read_text(encoding="utf-8-sig")
    if page != engine.render(source, row["title"], row.get("report_profile_version", 1)):
        raise ValueError("HTML differs from committed Markdown; correct the engine rendering before delivery")
    parsed.feed(page)
    md_images = set(engine.image_paths(source))
    if md_images != set(parsed.images):
        raise ValueError("Markdown and offline HTML reference different images")
    selected = {}
    casefold = set()
    for rel in sorted(md_images):
        if not ASSET.fullmatch(rel):
            raise ValueError("Delivery accepts only relative PNG/JPG files under assets/: " + rel)
        leaf = rel.split("/", 1)[1]
        if engine.safe_name(leaf, limit=255) != leaf or leaf.casefold() in casefold:
            raise ValueError("Nonportable or duplicate asset name: " + leaf)
        casefold.add(leaf.casefold())
        selected[rel] = _inside(engine, out, rel)
    return md, html, selected


def _match(engine, target, expected):
    _dir(target)
    top = {p.name for p in target.iterdir()}
    required = {p for p in expected if "/" not in p} | {"assets"}
    if top != required:
        raise ValueError("Existing reading directory has unexpected or missing files: " + target.name)
    assets = _dir(target / "assets")
    if {p.name for p in assets.iterdir()} != {p.split("/", 1)[1] for p in expected if p.startswith("assets/")}:
        raise ValueError("Existing reading directory has unexpected or missing assets: " + target.name)
    for rel, source in expected.items():
        item = _inside(engine, target, rel)
        if engine.filehash(item) != engine.filehash(source):
            raise ValueError("Protecting existing reading file: " + target.name + "/" + rel)


def _copy(source, path):
    with source.open("rb") as fin, path.open("xb") as fout:
        shutil.copyfileobj(fin, fout)


def _install(engine, target, expected):
    if target.exists() or target.is_symlink():
        _match(engine, target, expected)
        return
    target.mkdir()
    assets = target / "assets"
    written = []
    try:
        assets.mkdir()
        for rel, source in expected.items():
            dest = target / rel
            with source.open("rb") as fin, dest.open("xb") as fout:
                written.append(dest)
                shutil.copyfileobj(fin, fout)
        _match(engine, target, expected)
    except BaseException:
        # Only undo files created by this call, never recursive-delete a user folder.
        for path in reversed(written):
            path.unlink(missing_ok=True)
        for path in (assets, target):
            try:
                path.rmdir()
            except OSError:
                pass
        raise


def _scratch(engine, out):
    d = out / engine.META / "delivery-scratch"
    d.mkdir(parents=False, exist_ok=True)
    if d.resolve() != d:
        raise ValueError("Refusing a redirected scratch base")
    return _dir(d)


def make_scratch(engine, out):
    scratch = Path(tempfile.mkdtemp(prefix="review-", dir=_scratch(engine, out)))
    (scratch / ".papertutor-scratch").write_text(scratch.name, encoding="ascii")
    return scratch


def clean_scratch(engine, out, ident):
    if not SCRATCH_ID.fullmatch(ident):
        raise ValueError("Use the scratch_id returned by delivery-scratch")
    scratch = _scratch(engine, out) / ident
    if not scratch.exists() and not scratch.is_symlink():
        return "already_absent"
    _dir(scratch)
    if scratch.resolve() != scratch:
        raise ValueError("Refusing a redirected scratch directory")
    marker = _file(scratch / ".papertutor-scratch")
    if marker.read_text(encoding="ascii") != ident:
        raise ValueError("Scratch owner marker does not match")
    # Unknown entries are retained even inside a marked scratch directory.
    removable, kept = [], []
    for p in scratch.iterdir():
        if p == marker:
            continue
        if not TEMP_FILE.fullmatch(p.name):
            kept.append(p.name)
            continue
        try:
            _file(p)
        except (OSError, ValueError):
            kept.append(p.name)
            continue
        removable.append(p)
    for p in removable:
        p.unlink()
    if kept:
        return {"known_temporaries_removed": len(removable), "unknown_entries_retained": sorted(kept)}
    marker.unlink()
    scratch.rmdir()
    return {"known_temporaries_removed": len(removable), "scratch_removed": True}


def deliver(engine, out, rows, destination, zip_path=None, scratch_id=None):
    if not rows:
        raise ValueError("No selected reports")
    dest = Path(destination).expanduser().absolute()
    if dest.resolve() != dest or dest.is_relative_to(out) or out.is_relative_to(dest):
        raise ValueError("Reading delivery and engine workspace must be separate, non-nested real directories")
    archive = Path(zip_path).expanduser().absolute() if zip_path else None
    if archive is not None and (archive.resolve() != archive or archive.is_relative_to(out) or archive.suffix.lower() != ".zip"):
        raise ValueError("Choose a new .zip outside the engine workspace")
    expected = []
    names = set()
    for row in rows:
        if row["status"] not in engine.COMPLETE:
            raise ValueError("Select only completed reports; not ready: " + row["paper_id"])
        md, html, images = _items(engine, out, row)
        stem = engine.safe_name(f'{row.get("year", "unknown")}__{row["title"]}', 42) + "__" + row["paper_id"]
        if engine.safe_name(stem, limit=100) != stem:
            raise ValueError("Invalid report identifier for a portable delivery name")
        if stem.casefold() in names:
            raise ValueError("Duplicate delivery name; select one reviewed job per paper")
        names.add(stem.casefold())
        entries = {stem + ".md": md, stem + ".html": html, **images}
        target = dest / stem
        if target.exists() or target.is_symlink():
            _match(engine, target, entries)
        expected.append((target, entries))
    if archive is not None:
        if archive.exists() or archive.is_symlink() or any(archive.is_relative_to(x[0]) for x in expected):
            raise ValueError("Existing or conflicting ZIP path")
        _dir(archive.parent)
    if scratch_id is not None and not SCRATCH_ID.fullmatch(scratch_id):
        raise ValueError("Invalid scratch_id")
    dest.mkdir(parents=True, exist_ok=True)
    _dir(dest)
    for target, entries in expected:
        _install(engine, target, entries)
    if archive is not None:
        # Only the anonymous buffer is disposable. Existing user files are never overwritten.
        with tempfile.TemporaryFile() as buffer:
            with ZipFile(buffer, "w", ZIP_DEFLATED) as z:
                for target, entries in expected:
                    z.writestr(target.name + "/assets/", b"")
                    for rel in sorted(entries):
                        z.write(target / rel, target.name + "/" + rel)
            with ZipFile(buffer) as z:
                if z.testzip() is not None:
                    raise ValueError("Generated ZIP failed integrity check")
            buffer.seek(0)
            with archive.open("xb") as f:
                try:
                    shutil.copyfileobj(buffer, f)
                except BaseException:
                    f.close()
                    archive.unlink(missing_ok=True)
                    raise
    result = {"papers": len(expected), "directory": str(dest), "zip": str(archive) if archive else None}
    if scratch_id is not None:
        result["scratch"] = clean_scratch(engine, out, scratch_id)
    print(json.dumps(result, ensure_ascii=False))

