#!/usr/bin/env python3
"""Deterministic PDF preparation, evidence-preserving crops and reviewed report publishing.

This tool never writes scientific analysis. An agent reads cached full text/pages,
authors Markdown and evidence/QA JSON, then explicitly commits that draft.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import html
import json
import os
import re
import socket
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import pymupdf as fitz
from markdown_it import MarkdownIt

VERSION = "4.0.0"
PARSER_VERSION = "1"
RENDERER_VERSION = "3.0"
REPORT_PROFILE_VERSION = 4
CONTENT_CHECKS = ("structure", "terms", "mechanisms", "evidence_explained", "readability")
ROOT = Path(__file__).resolve().parents[1]
META = ".paper-review"
COMPLETE = {"completed", "completed_with_limitations"}
DEFAULTS = dict(mode="read", recursive=False, resume=True, retry_failed=True,
                force=False, concurrency=1, html=True, zip=False, research_context=None,
                dpi=110)


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def filehash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(obj):
    return digest(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode())


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pvr-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def writejson(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def readjson(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def safe_name(value, limit=64):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(value)).strip(" .")[:limit].rstrip(" .")
    if not value or value.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]}:
        value = "paper-" + value
    return value


def inside(root, rel):
    p = (root / rel).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes output directory: {rel}")
    return p


@contextlib.contextmanager
def lock(out):
    out.mkdir(parents=True, exist_ok=True)
    folder = out / META
    folder.mkdir(exist_ok=True)
    p = folder / "output.lock"
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        owner = readjson(p)
        # Only recover a dead local PID; never infer liveness from lock age.
        alive = True
        if owner.get("host") == socket.gethostname():
            pid = int(owner["pid"])
            if pid == os.getpid():
                alive = True
            elif os.name == "nt":
                # os.kill(pid, 0) is NOT a liveness probe on Windows.
                import ctypes
                from ctypes import wintypes
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.OpenProcess.restype = wintypes.HANDLE
                handle = kernel.OpenProcess(0x1000, False, pid)
                if handle:
                    status = wintypes.DWORD()
                    if kernel.GetExitCodeProcess(wintypes.HANDLE(handle), ctypes.byref(status)):
                        alive = status.value == 259
                    kernel.CloseHandle(wintypes.HANDLE(handle))
                elif ctypes.get_last_error() == 87:
                    alive = False
            else:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    alive = False
                except (PermissionError, OSError):
                    pass
        if alive:
            raise RuntimeError(f"Output locked by {owner}; inspect {p} before manual recovery")
        p.unlink()
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dict(pid=os.getpid(), host=socket.gethostname(), started_at=now()), f)
        yield
    finally:
        p.unlink(missing_ok=True)


def manifest(out):
    p = out / META / "batch_manifest.json"
    m = readjson(p) if p.exists() else dict(schema=1, engine=VERSION, papers={}, managed={})
    # Recover only exact journaled writes after interrupted publication.
    for rel, sha in m.pop("pending_writes", {}).items():
        path = inside(out, rel)
        if path.is_file() and filehash(path) == sha:
            m.setdefault("managed", {})[rel] = sha
    for row in m["papers"].values():
        if row["status"] == "running":
            row.update(status="interrupted", error="Previous process stopped before finishing")
    return m


def save(out, m):
    m["updated_at"] = now()
    writejson(out / META / "batch_manifest.json", m)


def managed_write(out, m, rel, content):
    p = inside(out, rel)
    if p.exists() and filehash(p) != m.get("managed", {}).get(rel):
        raise ValueError(f"Protecting manually edited or unrelated file: {p}")
    m.setdefault("pending_writes", {})[rel] = digest(content.encode() if isinstance(content, str) else content)
    save(out, m)
    atomic(p, content)
    m.setdefault("managed", {})[rel] = filehash(p)
    m["pending_writes"].pop(rel, None)
    save(out, m)


def math_render(source):
    from latex2mathml.converter import convert
    slots = []
    # Preserve code before processing math; source Markdown remains unchanged.
    def code(match):
        slots.append((match.group(0), False))
        return f"PVRPROTECTEDTOKEN{len(slots)-1}END"
    code_blocks = [t.map for t in MarkdownIt().parse(source) if t.type in {"fence", "code_block"} and t.map]
    lines = source.splitlines(keepends=True)
    for start, end in reversed(code_blocks):
        slots.append(("".join(lines[start:end]), False))
        lines[start:end] = [f"PVRPROTECTEDTOKEN{len(slots)-1}END\n"]
    source = "".join(lines)
    source = re.sub(r"`[^`\n]+`", code, source)
    def formula(match):
        display = match.group(1) is not None
        latex = match.group(1) if display else match.group(2)
        rendered = convert(latex.strip(), display="block" if display else "inline")
        slots.append((rendered, True))
        return f"PVRPROTECTEDTOKEN{len(slots)-1}END"
    source = re.sub(r"\$\$([\s\S]+?)\$\$|(?<![\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\$)", formula, source)
    # Restore Markdown code before parsing; MathML is inserted after parsing.
    for i, (value, ismath) in enumerate(slots):
        if not ismath:
            source = source.replace(f"PVRPROTECTEDTOKEN{i}END", value)
    return source, slots


def render(source, title="论文精读", profile=2):
    source, slots = math_render(source)
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(source)
    toc = []
    heading_count = 0
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            label = tokens[i + 1].content
            heading_count += 1
            anchor = f"section-{heading_count}"
            tok.attrSet("id", anchor)
            if tok.tag == "h3":
                tok.attrSet("class", "explanation-title")
            if tok.tag == "h2":
                toc.append(f'<a href="#{anchor}">{html.escape(label)}</a>')
    body = md.renderer.render(tokens, md.options, {})
    for i, (value, ismath) in enumerate(slots):
        if ismath:
            body = body.replace(f"PVRPROTECTEDTOKEN{i}END", value)
    body = re.sub(r"<p>(?=<strong>核心结论[：:]?</strong>)", '<p class="core-conclusion">', body)
    def zoom(match):
        image_tag, src = match[0], match[1]
        if not src.startswith("assets/"):
            return image_tag
        return f'<a class="figure-zoom" href="{src}" target="_blank" rel="noopener" aria-label="打开原尺寸图片" title="打开原尺寸图片，可用浏览器缩放">{image_tag}</a>'
    body = re.sub(r'<img\b[^>]*\bsrc="([^"]+)"[^>]*>', zoom, body)
    # Fixed layout classes follow semantic section names; no model-generated HTML.
    chunks = re.split(r'(?=<h2\b)', body) if profile < 3 else [body]
    for i in range(1, len(chunks)):
        heading = re.sub('<[^>]+>', '', chunks[i].split('</h2>', 1)[0])
        role = heading_role(heading)
        if role:
            kind = {"mechanism": "mechanism", "quick-method": "mechanism", "prior-gap": "comparison", "quick-innovation": "comparison", "limitations": "comparison", "design": "data", "results": "data", "quick-results": "data"}.get(role, "overview")
        else:
            kind = "mechanism" if re.search("机制|mechanism", heading, re.I) else "comparison" if re.search("对比|缺口|比较", heading) else "data" if re.search("结果|实验|证据", heading) else "overview"
        section_body = chunks[i]
        split_class = ""
        if kind in {"mechanism", "comparison"}:
            heading_end = section_body.index("</h2>") + len("</h2>")
            section_heading, content = section_body[:heading_end], section_body[heading_end:]
            conclusion = re.match(r'\s*(<p class="core-conclusion">[\s\S]*?</p>)', content)
            lead = conclusion[0] if conclusion else ""
            if conclusion:
                content = content[conclusion.end():]
            figure = re.search(r"<p>\s*(?:[^<]|<(?!/?p[ >]))*?<img\b[\s\S]*?</p>", content)
            if figure:
                before, visual, after = content[:figure.start()], figure.group(), content[figure.end():]
                caption = re.match(r"\s*(<p>[\s\S]*?</p>)", after)
                if caption:
                    caption_text = re.sub("<[^>]+>", "", caption[1]).strip()
                    if re.match(r"<p>\s*<em>[\s\S]*?</em>\s*</p>", caption[1]) or re.match(r"(?:来源|图源|图片来源|原论文|Source\b|PDF\b)", caption_text, re.I):
                        visual += caption[0]
                        after = after[caption.end():]
                section_body = section_heading + lead + '<div class="visual">' + visual + '</div><div class="explanation">' + before + after + '</div>'
                split_class = " layout-split"
        chunks[i] = f'<section class="layout-{kind}{split_class}">{section_body}</section>'
    template = (ROOT / "assets/template.html").read_text(encoding="utf-8")
    style = (ROOT / "assets/style.css").read_text(encoding="utf-8")
    return template.replace("{{title}}", html.escape(title)).replace("{{style}}", style).replace("{{toc}}", "".join(toc)).replace("{{body}}", "".join(chunks))


def image_paths(text):
    tokens = MarkdownIt().parse(text)
    return [unquote(c.attrGet("src")) for t in tokens for c in (t.children or []) if c.type == "image"]


def heading_role(label):
    """Canonical V2 roles; legacy layout detection remains a separate fallback."""
    label = re.sub(r"^\s*\d+[.、\s]+", "", label).strip()
    fixed = {"论文概览与核心发现": "overview", "研究问题与价值": "problem",
             "已有方法与研究缺口": "prior-gap", "整体方法架构": "architecture",
             "实验设计": "design", "验证设计": "design", "实验结果与证据": "results",
             "验证结果与证据": "results", "创新点与不足": "limitations", "科研启发": "inspiration",
             "问题与价值": "quick-problem", "实验设计与结果": "quick-results",
             "创新点与已有工作的关系": "quick-innovation", "不足与科研启发": "quick-inspiration"}
    if label in fixed:
        return fixed[label]
    if re.fullmatch(r"(?:核心机制|核心论证|模型假设|分类框架)\s*[｜|]\s*\S.+", label):
        return "mechanism"
    if re.fullmatch(r"核心方法与原理(?:\s*[｜|]\s*\S.+)?", label):
        return "quick-method"
    return None


def profile_content(source, mode):
    errors, warnings = [], []
    sections = re.split(r"^## (.+)$", source, flags=re.M)
    roles = []
    for index in range(1, len(sections), 2):
        title, body = sections[index], sections[index + 1]
        unit = (index + 1) // 2
        number = re.match(r"^(\d{2})\s+", title)
        if not number or int(number[1]) != unit:
            errors.append(f"V2 heading must be sequential: expected ## {unit:02d} ..., got {title}")
        role = heading_role(title)
        roles.append(role)
        if not role:
            errors.append(f"V2 unrecognized role/topic heading: {title}")
        if not re.search(r"\*\*核心结论[：:]?\*\*[：:]?\s*\S", body):
            errors.append(f"V2 unit missing bold 核心结论: {title}")
        explanations = re.split(r"^### .+$", body, flags=re.M)[1:]
        needed = 1 if mode == "quick" else 2
        if len(explanations) < needed:
            errors.append(f"V2 unit needs >= {needed} expanded ### explanations: {title}")
        substantial = 0
        for block in explanations:
            # Evaluate prose, excluding image/caption/list/table/formula-only blocks.
            prose = "\n".join(line for line in block.splitlines() if line.strip() and not re.match(r"\s*(?:!\[|[-*+]\s|\d+[.)]\s|\||\$|\*来源)", line))
            han = len(re.findall(r"[\u3400-\u9fff]", prose))
            if han >= 35 or len(re.sub(r"\s", "", prose)) >= 120:
                substantial += 1
        if substantial < needed:
            errors.append(f"V2 unit explanations are too thin; expand >= {needed} prose blocks: {title}")
        if not (image_paths(body) or len(re.findall(r"^\s*[-*+]\s+\S", body, re.M)) >= 2 or len(re.findall(r"^\|.+\|\s*$", body, re.M)) >= 3):
            errors.append(f"V2 unit needs a figure, key-point list or information table: {title}")
    expected = (["quick-problem", "quick-method", "quick-results", "quick-innovation", "quick-inspiration"] if mode == "quick" else
                ["overview", "problem", "prior-gap", "architecture", "mechanism", "design", "results", "limitations", "inspiration"])
    variable = "quick-method" if mode == "quick" else "mechanism"
    collapsed = []
    for role in roles:
        if role == variable and collapsed and collapsed[-1] == variable:
            continue
        collapsed.append(role)
    if collapsed != expected:
        errors.append("V2 ordered roles must be " + " → ".join(expected) + "; mechanism/method units may repeat consecutively")
    count = len(re.findall(r"[\u3400-\u9fff]", source))
    low, high = {"quick": (1800, 3000), "standard": (4500, 7000), "deep": (7500, 11000)}[mode]
    if not low <= count <= high:
        warnings.append(f"Han count {count} outside soft {mode} range {low}–{high}; assess substance rather than padding")
    return errors, warnings


def document_registry(evidence, row):
    documents = {"main": dict(sha256=row["full_sha256"], page_count=row["page_count"])}
    for doc in evidence.get("supplementary_documents", []):
        identifier = doc.get("document_id", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier) or identifier in documents:
            raise ValueError("Supplementary document_id must be unique and cannot be main")
        if not re.fullmatch(r"[a-f0-9]{64}", doc.get("sha256", "")) or type(doc.get("page_count")) is not int or doc["page_count"] < 1:
            raise ValueError("Supplementary document needs full sha256 and positive page_count")
        documents[identifier] = dict(sha256=doc["sha256"], page_count=doc["page_count"])
    return documents


def validate_document_location(record, documents, require_page=True):
    identifier = record.get("source_document", "main")
    if identifier not in documents:
        raise ValueError(f"Unknown source_document: {identifier}")
    document = documents[identifier]
    if (identifier != "main" or record.get("source_sha256") is not None) and record.get("source_sha256") != document["sha256"]:
        raise ValueError(f"Source document hash mismatch: {identifier}")
    if require_page and (type(record.get("pdf_page")) is not int or not 1 <= record["pdf_page"] <= document["page_count"]):
        raise ValueError(f"Invalid physical PDF page for source_document {identifier}")


def check_report(out, row, source=None, evidence=None):
    errors = []
    mdpath = inside(out, row["md_path"]) if row.get("md_path") else None
    if source is None:
        if not mdpath or not mdpath.exists():
            return ["Missing Markdown"]
        source = mdpath.read_text(encoding="utf-8")
    if row.get("report_profile_version", 1) >= 3:
        lines = source.splitlines(keepends=True)
        for token in reversed(MarkdownIt().parse(source)):
            if token.type in {"fence", "code_block"} and token.map:
                lines[token.map[0]:token.map[1]] = ["\n"]
        source = "".join(lines)
    if not re.search(r"^# .+", source, re.M) or len(re.findall(r"^## .+", source, re.M)) < 3:
        errors.append("Report needs a title and at least three content sections")
    if row.get("report_profile_version", 1) >= 2:
        errors.extend(profile_content(source, row["mode"])[0])
    if re.search(r"<script|<iframe|javascript:", source, re.I):
        errors.append("Active HTML/JavaScript is not permitted")
    if re.search(r"<paper_id>|\bTODO\b|\bTBD\b|待填写|占位符", source, re.I):
        errors.append("Unresolved placeholder")
    if evidence is None:
        p = inside(out, row.get("evidence_path", f"{META}/evidence/{row['paper_id']}.json"))
        evidence = readjson(p) if p.exists() else {}
    try:
        documents = document_registry(evidence, row)
    except ValueError as exc:
        errors.append(str(exc))
        documents = {}
    records = {a["asset_path"]: a for a in evidence.get("assets", [])}
    for rel in image_paths(source):
        path = Path(rel)
        if urlsplit(rel).scheme or path.is_absolute() or len(path.parts) != 2 or path.parts[0] != "assets":
            errors.append(f"Image must be directly in shared assets/: {rel}")
            continue
        p = inside(out, rel)
        if not p.is_file():
            errors.append(f"Missing asset: {rel}")
        elif rel not in records:
            errors.append(f"Missing image provenance: {rel}")
        elif records[rel].get("paper_id") != row["paper_id"] or records[rel].get("sha256") != filehash(p):
            errors.append(f"Asset owner/hash mismatch: {rel}")
        else:
            try:
                validate_document_location(records[rel], documents, records[rel].get("kind") != "explanatory")
            except ValueError as exc:
                errors.append(str(exc))
    return errors


def indexes(out, m):
    def cell(x):
        return str(x or "—").replace("|", "\\|").replace("\n", " ")
    lines = ["# 论文索引", "", "| 题目 | 年份 | 类型 | 模式 | Profile | 一句话发现 | 相关性 | 状态 | 成果 |", "|---|---|---|---|---|---|---|---|---|"]
    for row in m["papers"].values():
        links = []
        for field, label in [("md_path", "Markdown"), ("html_path", "HTML")]:
            rel = row.get(field)
            if rel and inside(out, rel).is_file():
                links.append(f"[{label}]({quote(rel)})")
        lines.append("| " + " | ".join(cell(row.get(k)) for k in ["title", "year", "paper_type", "mode", "report_profile_version", "finding", "relevance", "status"]) + " | " + " / ".join(links) + " |")
    text = "\n".join(lines) + "\n"
    managed_write(out, m, "论文索引.md", text)
    managed_write(out, m, "论文索引.html", render(text, "论文索引"))
    counts = {status: sum(r["status"] == status for r in m["papers"].values()) for status in sorted({r["status"] for r in m["papers"].values()})}
    summary = ["# 批量状态", "", f"唯一论文：{len(m['papers'])}", "", json.dumps(counts, ensure_ascii=False), "", "状态仅反映已执行阶段；准备成功不等于精读完成。", ""]
    summary += [f"- {r['paper_id']}：{r.get('error')}" for r in m["papers"].values() if r.get("error")]
    summary += ["", "续跑：再次执行相同 prepare 命令；按 queue.json 阅读、写作、核查后逐篇 commit。", "", "最近运行：", "```json", json.dumps(m.get("last_run", {}), ensure_ascii=False, indent=2), "```"]
    managed_write(out, m, f"{META}/batch_summary.md", "\n".join(summary))
    queue = [dict(paper_id=r["paper_id"], job_id=r.get("job_id",r["paper_id"]), mode=r.get("mode"), status=r["status"], stage=r.get("stage"), cache=r.get("cache_path"), error=r.get("error"), next_action="Read all cached pages and fulltext; author Markdown, evidence and QA; then commit") for r in m["papers"].values() if r["status"] not in COMPLETE]
    writejson(out / META / "queue.json", queue)
    save(out, m)


def discover(paths, recursive, out):
    found = []
    errors = []
    for raw in paths:
        p = Path(raw).expanduser().resolve()
        if not p.exists():
            errors.append(dict(path=str(p), error="Input path does not exist"))
            continue
        candidates = p.rglob("*") if p.is_dir() and recursive else p.iterdir() if p.is_dir() else [p]
        for q in candidates:
            if q.is_file() and q.suffix.lower() == ".pdf" and not q.resolve().is_relative_to(out.resolve()) and not any(part in {META, "cache"} for part in q.parts) and not q.name.startswith(("~", ".")):
                found.append(q.resolve())
    return sorted(set(found), key=lambda p: str(p).casefold()), errors


def recover_assets(out, row):
    for a in row.get("assets", []):
        path = inside(out, a["asset_path"])
        if not path.exists() and a.get("kind") == "cropped" and a.get("source_document", "main") == "main" and a.get("source_sha256", row["full_sha256"]) == row["full_sha256"]:
            data = crop_bytes(row, a["pdf_page"], a["bbox"], a.get("dpi", 160))
            if digest(data) == a["sha256"]:
                atomic(path, data)


def extract(out, row, config):
    cache_rel = f"{META}/cache/{row['full_sha256']}/{row['parser_fingerprint'][:16]}"
    cache = inside(out, cache_rel)
    legacy_key = fingerprint(dict(backend="pymupdf", version=fitz.VersionBind, dpi=config["dpi"], sort=True, engine="1.0.0"))
    legacy_rel = f"{META}/cache/{row['full_sha256']}/{legacy_key[:16]}"
    candidates = [cache_rel, legacy_rel] if config["resume"] else []
    for candidate in dict.fromkeys(candidates):
        candidate_cache = inside(out, candidate)
        try:
            files = readjson(candidate_cache / "complete.json")["files"]
            if not isinstance(files, dict) or not files:
                raise ValueError("Invalid cache completion record")
            if all((candidate_cache / n).is_file() and filehash(candidate_cache / n) == h for n, h in files.items()):
                page_count = readjson(candidate_cache / "pages.json")["page_count"]
                if not isinstance(page_count, int) or page_count < 1:
                    raise ValueError("Invalid cached page count")
                row.update(cache_path=candidate, page_count=page_count, cache_hit=True)
                return
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass  # Corrupt/incomplete cache is disposable; regenerate from source.
    source = row["source_paths"][0]
    if filehash(source) != row["full_sha256"]:
        raise ValueError("Source PDF changed after fingerprinting")
    pages = []
    with fitz.open(source) as doc:
        if doc.needs_pass:
            raise ValueError("Encrypted PDF requires a separately decrypted input")
        if not doc.page_count:
            raise ValueError("PDF has no pages")
        for i, page in enumerate(doc):
            text = page.get_text(sort=True)
            png = f"page-{i+1:04d}.png"
            atomic(cache / png, page.get_pixmap(dpi=config["dpi"]).tobytes("png"))
            pages.append(dict(pdf_page=i+1, printed_page_label=page.get_label() or None,
                              width=page.rect.width, height=page.rect.height, text=text,
                              preview=png, embedded_image_count=len(page.get_images()),
                              possible_captions=[line for line in text.splitlines() if re.match(r"^(?:Fig(?:ure)?\.?|Table|图|表)\s*\d", line, re.I)]))
        row["page_count"] = doc.page_count
    if sum(len(p["text"].strip()) for p in pages) < 80:
        row["extraction_limitations"] = ["Little extractable text; scanned/garbled PDF requires visual reading or OCR. Do not claim full-text reading from extraction alone."]
    writejson(cache / "pages.json", dict(page_count=len(pages), pages=pages, source_sha256=row["full_sha256"]))
    atomic(cache / "fulltext.md", "\n\n".join(f"## PDF physical page {p['pdf_page']} (printed label: {p['printed_page_label'] or 'unknown'})\n\n{p['text']}" for p in pages))
    files = {p.name: filehash(p) for p in cache.iterdir() if p.is_file() and p.name != "complete.json" and not p.name.startswith(".pvr-")}
    writejson(cache / "complete.json", dict(files=files, parser=fitz.VersionBind))
    row.update(cache_path=cache_rel, cache_hit=False)


def prepare(args, out, m):
    start = time.perf_counter()
    supplied = readjson(args.config) if args.config else {}
    unknown = set(supplied) - set(DEFAULTS) - {"input_paths", "output_dir"}
    if unknown:
        raise ValueError(f"Unknown config keys: {sorted(unknown)}")
    config = DEFAULTS | supplied
    explicit = set(supplied)
    for key in DEFAULTS:
        value = getattr(args, key, None)
        if value is not None:
            config[key] = value
            explicit.add(key)
    for key in ["recursive", "resume", "retry_failed", "force", "html", "zip"]:
        if not isinstance(config[key], bool):
            raise ValueError(f"Config {key} must be a JSON boolean")
    if config["force"] and not args.paper:
        raise ValueError("--force requires --paper ID to target one known paper")
    if args.paper and args.paper not in m["papers"]:
        raise ValueError(f"Unknown paper ID: {args.paper}")
    if config["mode"] not in {"quick", "standard", "deep", "read", "derive", "review"} or config["concurrency"] != 1:
        raise ValueError("Modes: quick/standard/deep; concurrency must be 1")
    if not isinstance(config["dpi"], int) or not 36 <= config["dpi"] <= 300:
        raise ValueError("Page preview dpi must be 36..300")
    paths = args.input or supplied.get("input_paths")
    if not paths:
        paths = [s for r in m["papers"].values() for s in r["source_paths"]]
    if not paths:
        raise ValueError("Supply --input or config input_paths")
    pdfs, discovery_errors = discover(paths, config["recursive"], out)
    counts = dict(discovered=len(pdfs), skipped=0, prepared=0, failed=0, discovery_errors=discovery_errors)
    byhash = {r["full_sha256"]: r for r in m["papers"].values()}
    processed = set()
    for pdf in pdfs:
        paper_start = time.perf_counter()
        try:
            sha = filehash(pdf)
        except OSError as exc:
            discovery_errors.append(dict(path=str(pdf), stage="fingerprint", error=f"{type(exc).__name__}: {exc}"))
            counts["failed"] += 1
            continue
        if args.paper and sha != m["papers"][args.paper]["full_sha256"]:
            continue
        row = byhash.get(sha)
        if row is None:
            length = 12
            while sha[:length] in m["papers"]:
                length += 4
            pid = sha[:length]
            row = dict(full_sha256=sha, paper_id=pid, source_paths=[], title=pdf.stem, year="unknown", status="pending", assets=[], limitations=[], report_profile_version=REPORT_PROFILE_VERSION)
            m["papers"][pid] = byhash[sha] = row
        if str(pdf) not in row["source_paths"]:
            row["source_paths"].append(str(pdf))
        if sha in processed:
            save(out, m)
            continue
        processed.add(sha)
        if row["status"] == "failed" and not config["retry_failed"]:
            counts["skipped"] += 1
            continue
        # A mixed-mode output directory resumes each paper's prior semantics.
        # Only values explicitly supplied in this invocation override that paper.
        prior = dict(mode=row.get("mode", row.get("report_config", {}).get("mode", DEFAULTS["mode"])),
                     html=row.get("html_enabled", row.get("report_config", {}).get("html", DEFAULTS["html"])),
                     dpi=row.get("parser_config", {}).get("dpi", DEFAULTS["dpi"]))
        prior.update(row.get("prepare_config", {}))
        effective = config | {k: v for k, v in prior.items() if k not in explicit}
        context = effective["research_context"]
        if context:
            context_hash = filehash(context)
        else:
            context_hash = row.get("report_config", {}).get("context_sha256") if "research_context" not in explicit else None
        if config["force"]:
            row["report_profile_version"] = REPORT_PROFILE_VERSION
        profile = row.get("report_profile_version", 1)
        parser_config = dict(backend="pymupdf", version=fitz.VersionBind, dpi=effective["dpi"], sort=True, parser_schema=PARSER_VERSION)
        report_config = dict(mode=effective["mode"], context_sha256=context_hash, engine=VERSION if profile >= 3 else "2.0.0" if profile == 2 else "1.0.0",
                             html=effective["html"], template_md_sha256=filehash(ROOT / "assets/report_template.md") if (ROOT / "assets/report_template.md").exists() else None)
        if profile >= 2:
            report_config.update(report_profile_version=profile, content_resources={rel: filehash(ROOT / rel) for rel in
                ["references/analysis-guide.md", "references/evidence-rules.md", "references/domain-guide.md", "references/quality-checklist.md", "assets/report_template.md"] if (ROOT / rel).is_file()})
        if profile >= 4:
            report_config['content_resources'] = v4.content_resources(ROOT)
        elif profile >= 3:
            report_config['content_resources'] = v3.content_resources(ROOT)
        row["prepare_config"] = {k: effective[k] for k in ["mode", "research_context", "html", "dpi"]}
        row["parser_config"] = parser_config
        fp = fingerprint(report_config)
        if row["status"] in COMPLETE and row.get("config_fingerprint") == fp and config["resume"] and not config["force"]:
            try:
                recover_assets(out, row)
                errors = check_report(out, row)
                if not errors:
                    if effective["html"] and (not row.get("html_path") or not inside(out, row["html_path"]).exists() or row.get("render_fingerprint") != render_fingerprint()):
                        render_row(out, m, row)
                    counts["skipped"] += 1
                    save(out, m)
                    continue
                row["error"] = "; ".join(errors)
            except Exception as e:
                row["error"] = str(e)
        row.update(status="running", stage="extract", started_at=now(), mode=effective["mode"], config_fingerprint=fp,
                   report_config=report_config, parser_version=fitz.VersionBind, parser_fingerprint=fingerprint(parser_config),
                   html_enabled=effective["html"])
        save(out, m)
        try:
            extract(out, row, effective)
            if context:
                atomic(inside(out, row["cache_path"]) / "research_context.txt", Path(context).read_text(encoding="utf-8-sig"))
            row.update(status="pending", stage="awaiting_agent_review", error=None)
            counts["prepared"] += 1
        except Exception as e:
            row.update(status="failed", error=f"{type(e).__name__}: {e}")
            counts["failed"] += 1
        row["prepare_seconds"] = round(time.perf_counter() - paper_start, 4)
        save(out, m)
    counts["seconds"] = round(time.perf_counter() - start, 4)
    m["last_run"] = counts
    indexes(out, m)
    if config["zip"]:
        package(out, m, None)
    print(json.dumps(dict(summary=counts, queue=str(out / META / "queue.json")), ensure_ascii=False))


def source_path(row):
    for p in row["source_paths"]:
        if Path(p).is_file() and filehash(p) == row["full_sha256"]:
            return p
    raise ValueError("No unchanged source PDF is available")


def crop_bytes(row, page_number, bbox, dpi):
    with fitz.open(source_path(row)) as doc:
        if not 1 <= page_number <= len(doc):
            raise ValueError("PDF page is outside document")
        page = doc[page_number - 1]
        rect = fitz.Rect(bbox)
        if rect.is_empty or rect.is_infinite or not page.rect.contains(rect):
            raise ValueError("bbox must be nonempty and inside page (PDF points, top-left origin)")
        if rect.get_area() / page.rect.get_area() > .94:
            raise ValueError("Full-page crops are not report figures; select the figure region")
        return page.get_pixmap(clip=rect, dpi=dpi).tobytes("png")


def crop(args, out, m, row):
    if not 72 <= args.dpi <= 600:
        raise ValueError("Crop dpi must be 72..600")
    data = crop_bytes(row, args.page, args.bbox, args.dpi)
    sha = digest(data)
    rel = f"assets/{row['paper_id']}__{safe_name(args.label, 24)}__p{args.page:03d}__{sha[:12]}.png"
    p = inside(out, rel)
    if p.exists() and filehash(p) != sha:
        raise ValueError(f"Refusing to overwrite conflicting asset: {p}")
    atomic(p, data)
    record = dict(paper_id=row["paper_id"], asset_path=rel, kind="cropped", pdf_page=args.page,
                  source_label=args.source_label, bbox=args.bbox, dpi=args.dpi, sha256=sha)
    row["assets"] = [a for a in row.get("assets", []) if a["asset_path"] != rel] + [record]
    save(out, m)
    print(json.dumps(record, ensure_ascii=False))


def render_fingerprint():
    import markdown_it
    import latex2mathml
    return fingerprint(dict(engine=VERSION, renderer_schema=RENDERER_VERSION, css=filehash(ROOT / "assets/style.css"), template=filehash(ROOT / "assets/template.html"),
                            markdown_it=markdown_it.__version__, latex2mathml=latex2mathml.__version__))


def render_row(out, m, row):
    if not row.get("md_path"):
        raise ValueError("No committed Markdown")
    source = inside(out, row["md_path"]).read_text(encoding="utf-8")
    rel = str(Path(row["md_path"]).with_suffix(".html"))
    managed_write(out, m, rel, render(source, row["title"], row.get("report_profile_version", 1)))
    row.update(html_path=rel, render_fingerprint=render_fingerprint(), rendered_md_sha256=digest(source.encode()))


def commit(args, out, m, row):
    if not row.get("page_count") or not row.get("config_fingerprint"):
        raise ValueError("Run prepare successfully before commit")
    source = Path(args.markdown).read_text(encoding="utf-8-sig")
    evidence = readjson(args.evidence)
    qa = readjson(args.qa)
    if evidence.get("full_text_reviewed") is not True or set(evidence.get("pages_reviewed", [])) != set(range(1, row["page_count"] + 1)):
        raise ValueError("Evidence must attest full-text review and list all physical pages in pages_reviewed")
    claims = evidence.get("claims", [])
    documents = document_registry(evidence, row)
    if not claims:
        raise ValueError("Evidence needs key claims with physical-page locators")
    for c in claims:
        if not c.get("claim") or not c.get("source_label") or not c.get("source_type"):
            raise ValueError("Each claim needs claim, pdf_page, source_label and source_type")
        validate_document_location(c, documents)
    assets = {a["asset_path"]: a for a in row.get("assets", [])}
    for a in evidence.get("assets", []):
        if a.get("paper_id") != row["paper_id"] or a.get("kind") not in {"original", "cropped", "explanatory"}:
            raise ValueError("Invalid image provenance owner/kind")
        if a["asset_path"] in assets and a != assets[a["asset_path"]]:
            raise ValueError("Cannot alter crop provenance supplied by engine")
        validate_document_location(a, documents, a.get("kind") != "explanatory")
        if "bbox" not in a or not a.get("source_label"):
            raise ValueError("Image provenance needs bbox (null for explanatory) and source_label")
        assets[a["asset_path"]] = a
    if "supplementary_documents" in evidence:
        evidence["supplementary_documents"] = [dict(document_id=key, **value) for key, value in documents.items() if key != "main"]
    evidence.update(paper_id=row["paper_id"], source_sha256=row["full_sha256"], assets=list(assets.values()))
    errors = check_report(out, row, source, evidence)
    if errors:
        raise ValueError("; ".join(errors))
    checks = qa.get("checks", {})
    if row.get("report_profile_version", 1) == 2:
        missing_content = [key for key in CONTENT_CHECKS if qa.get("content_review", {}).get(key) is not True]
        if missing_content:
            raise ValueError("V2 content_review must pass: " + ", ".join(missing_content))
    if row.get("report_profile_version", 1) == 3:
        semantic_errors = v3.qa_errors(qa, row["mode"])
        if semantic_errors:
            raise ValueError("; ".join(semantic_errors))
    if row.get("report_profile_version", 1) >= 4:
        if not row.get("teaching_review_path"):
            raise ValueError("Save the V4 teaching review before commit")
        stored_review = readjson(inside(out, row["teaching_review_path"]))
        if fingerprint(stored_review) != fingerprint(qa):
            raise ValueError("Commit QA must be the saved V4 teaching review")
        missing = []
    else:
        missing = [name for name in (["scientific", "figures", "visual_desktop", "visual_narrow", "offline", "md_html_consistent"] if row.get("report_profile_version", 1) >= 3 else ["scientific", "figures", "visual_desktop", "visual_narrow"]) if checks.get(name) is not True and not (row.get("report_profile_version",1)>=3 and any(n.get("check")==name and n.get("status")=="not_applicable" for n in qa.get("content_review_notes",[])))]
    unchecked = [c["claim"] for c in claims if c.get("checked") is not True]
    limitations = list(dict.fromkeys(row.get("extraction_limitations", []) + qa.get("limitations", [])))
    if row.get("report_profile_version", 1) >= 4 and unchecked:
        raise ValueError("V4 source claims must be checked: " + "; ".join(unchecked))
    if (missing or unchecked) and not limitations:
        raise ValueError(f"Unchecked QA {missing} / claims {unchecked}; provide honest limitations or finish review")
    if missing:
        limitations.append("Unverified model/visual checks: " + ", ".join(missing))
    if unchecked:
        limitations.append("Unverified claims: " + "; ".join(unchecked))
    title = args.title or row["title"]
    year = args.year or row.get("year", "unknown")
    if not re.fullmatch(r"\d{4}|unknown", str(year)):
        raise ValueError("Year must be four digits or unknown")
    stem = f"{year}__{safe_name(title)}__{row['paper_id']}"
    if row.get("report_profile_version",1)>=3:
        stem += "__" + row["mode"] + "__" + row["config_fingerprint"][:12]
    # Every changed draft/config gets a new revision, protecting old/manual files.
    if row.get("md_path"):
        old = inside(out, row["md_path"])
        if old.exists() and filehash(old) == digest(source.encode()) and filehash(old) == row.get("generated_md_sha256") and row.get("committed_config_fingerprint") == row["config_fingerprint"]:
            stem = old.stem
        else:
            stem += "__" + fingerprint(dict(md=digest(source.encode()), config=row["config_fingerprint"]))[:12]
    mdrel = stem + ".md"
    ep = f"{META}/evidence/{stem}.json"
    qp = f"{META}/qa/{stem}.md"
    htmlrel = stem + ".html" if row.get("html_enabled", True) else None
    rendered = render(source, title, row.get("report_profile_version", 1)) if htmlrel else None
    payloads = [(mdrel, source), (ep, json.dumps(evidence, ensure_ascii=False, indent=2)),
                (qp, "# QA\n\nAutomated path/structure/provenance checks: passed.\n\nAgent-supplied checks (not programmatically proven):\n\n```json\n" + json.dumps(qa, ensure_ascii=False, indent=2) + "\n```\n\nLimitations:\n\n" + "\n".join("- " + x for x in limitations))]
    if htmlrel:
        payloads.append((htmlrel, rendered))
    # Preflight every destination before publishing any file.
    for rel, content in payloads:
        p = inside(out, rel)
        if p.exists() and filehash(p) != m.get("managed", {}).get(rel):
            raise ValueError(f"Protecting manual/unrelated file: {p}")
    m["pending_writes"] = {rel: digest(content.encode()) for rel, content in payloads}
    save(out, m)
    for rel, content in payloads:
        managed_write(out, m, rel, content)
    m.pop("pending_writes", None)
    publication_status = v4.publication_status(qa, limitations) if row.get("report_profile_version", 1) >= 4 else "completed_with_limitations" if limitations else "completed"
    row.update(title=title, year=year, paper_type=args.paper_type or row.get("paper_type"), finding=args.finding or row.get("finding"), relevance=args.relevance or row.get("relevance"),
               md_path=mdrel, html_path=htmlrel, evidence_path=ep, qa_path=qp, assets=list(assets.values()), asset_paths=image_paths(source),
               generated_md_sha256=digest(source.encode()), committed_config_fingerprint=row["config_fingerprint"], render_fingerprint=render_fingerprint(),
               status=publication_status, stage="committed" if publication_status in COMPLETE else "candidate_ready", limitations=limitations, finished_at=now(), error=None)
    row["content_warnings"] = profile_content(source, row["mode"])[1] if row.get("report_profile_version", 1) >= 2 else []
    indexes(out, m)
    print(json.dumps(dict(paper_id=row["paper_id"], status=row["status"], markdown=mdrel), ensure_ascii=False))


def package(out, m, destination):
    dest = Path(destination).resolve() if destination else out / "paper-review.zip"
    if dest.exists():
        raise ValueError(f"ZIP already exists; choose a new path: {dest}")
    members = {"论文索引.md", "论文索引.html"}
    for row in m["papers"].values():
        if row["status"] in COMPLETE:
            errors = check_report(out, row)
            if errors:
                raise ValueError(f"Cannot package invalid report {row['paper_id']}: {errors}")
            for k in ["md_path", "html_path", "evidence_path", "qa_path", "visual_plan_path", "teaching_plan_path", "teaching_review_path"]:
                if row.get(k):
                    members.add(row[k])
            members.update(image_paths(inside(out, row["md_path"]).read_text(encoding="utf-8")))
    portable = dict(schema=1, engine=VERSION, papers={pid: {k: v for k, v in r.items() if k not in {"source_paths", "cache_path", "error", "prepare_config", "source_documents"}} for pid, r in m["papers"].items()})
    fd, tmp = tempfile.mkstemp(prefix=".pvr-", suffix=".zip", dir=dest.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for rel in sorted(members):
                if rel in {"论文索引.md", "论文索引.html"}:
                    continue
                if inside(out, rel).is_file():
                    z.write(inside(out, rel), rel)
            portable_index = "# 论文索引\n\n" + "\n".join(f"- [{r['title']} · {r.get('mode')} · {r['status']}]({quote(r['md_path'])})" for r in m['papers'].values() if r.get('md_path') and r['status'] in COMPLETE)
            z.writestr("论文索引.md", portable_index)
            z.writestr("论文索引.html", render(portable_index, "论文索引", 3))
            z.writestr(f"{META}/portable_manifest.json", json.dumps(portable, ensure_ascii=False, indent=2))
        os.replace(tmp, dest)
    finally:
        Path(tmp).unlink(missing_ok=True)
    print(str(dest))


def record_failure(args, out, m, row):
    row.update(status="failed", stage=args.stage, error=args.message, finished_at=now())
    indexes(out, m)
    print(json.dumps(dict(paper_id=row["paper_id"], status=row["status"], stage=row["stage"], error=row["error"]), ensure_ascii=False))


def cli():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ["prepare", "crop", "commit", "fail", "render", "validate", "status", "package", "deliver", "delivery-scratch", "plan", "register-asset", "teaching-plan", "teaching-review"]:
        p = sub.add_parser(name)
        p.add_argument("--output", help="Exact output root; config output_dir accepted for prepare", required=name != "prepare")
        if name in {"crop", "commit", "fail", "plan", "register-asset", "teaching-plan", "teaching-review"}:
            p.add_argument("--paper", required=True, help="SHA-256 prefix paper ID in manifest")
        elif name in {"render", "validate", "status", "package", "deliver"}:
            p.add_argument("--paper", help="Omit for every committed report")
        if name == "prepare":
            p.add_argument("--paper", help="Target one existing paper ID; required with --force")
            p.add_argument("--input", nargs="+", help="Explicit PDF files/directories; omit to resume manifest")
            p.add_argument("--config", help="JSON config, see DEFAULTS and --help options")
            p.add_argument("--mode", choices=["quick", "standard", "deep", "read", "derive", "review"])
            p.add_argument("--research-context")
            p.add_argument("--dpi", type=int, help="Cached page preview DPI (36..300; default 110)")
            p.add_argument("--concurrency", type=int, help="Currently serial only: 1")
            for flag in ["recursive", "resume", "retry-failed", "force", "html", "zip"]:
                p.add_argument("--" + flag, action=argparse.BooleanOptionalAction, default=None)
        if name != "prepare":
            p.add_argument("--mode", help="Select read/derive/review or legacy mode")
            p.add_argument("--job", help="Exact job_id for a config variant")
        if name == "plan":
            p.add_argument("--plan", required=True)
        if name == "teaching-plan":
            p.add_argument("--plan", required=True, help="V4 teaching-plan JSON")
        if name == "teaching-review":
            p.add_argument("--review", required=True, help="V4 reader/scientific review JSON")
            p.add_argument("--markdown", required=True, help="Exact final draft reviewed")
        if name == "register-asset":
            p.add_argument("--file", required=True)
            p.add_argument("--metadata", required=True)
            p.add_argument("--plan-id", required=True)
        if name == "crop":
            p.add_argument("--page", type=int, required=True, help="1-based physical PDF page")
            p.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("X0", "Y0", "X1", "Y1"), help="PDF points; top-left origin, as in pages.json width/height")
            p.add_argument("--label", required=True, help="Stable local name such as fig02a (not an inferred source number)")
            p.add_argument("--source-label", required=True, help="Actual source figure/table/section label")
            p.add_argument("--dpi", type=int, default=160)
        if name == "commit":
            for flag in ["markdown", "evidence", "qa"]:
                p.add_argument("--" + flag, required=True, help="Agent-authored file")
            for flag in ["title", "year", "paper-type", "finding", "relevance"]:
                p.add_argument("--" + flag)
        if name == "package":
            p.add_argument("--zip-path", "--destination", dest="zip_path", help="New ZIP path; existing ZIPs are protected")
        if name == "deliver":
            p.add_argument("--destination", required=True, help="Separate reading directory, outside engine workspace")
            p.add_argument("--zip-path", help="Optional new reading ZIP; only per-paper HTML, MD and referenced assets")
            p.add_argument("--scratch-id", help="Clean recognized disposable previews (not evidence) only after successful export")
        if name == "fail":
            p.add_argument("--stage", choices=["plan", "review", "figures", "commit", "qa"], required=True)
            p.add_argument("--message", required=True, help="Actual failure reason; committed files are preserved")
    args = parser.parse_args()
    if not args.output and args.command == "prepare" and args.config:
        args.output = readjson(args.config).get("output_dir")
    if not args.output:
        parser.error("--output or config output_dir required")
    out = Path(args.output).expanduser().resolve()
    with lock(out):
        m = manifest(out)
        if args.command != "prepare" and args.job:
            if args.job not in m["papers"]:
                raise ValueError("Unknown job ID")
            selected_job = m["papers"][args.job]
            if args.paper and selected_job["paper_id"] != args.paper:
                raise ValueError("Job/paper selector mismatch")
            if args.mode and selected_job["mode"] not in {args.mode, v3.canonical(args.mode)}:
                raise ValueError("Job/mode selector mismatch")
        if args.command == "prepare":
            prepare(args, out, m)
        elif args.command == "delivery-scratch":
            import delivery
            path = delivery.make_scratch(sys.modules[__name__], out)
            print(json.dumps(dict(scratch_id=path.name, path=str(path)), ensure_ascii=False))
        elif args.command == "deliver":
            import delivery
            rows = ([m["papers"][args.job]] if args.job else v3.choose(m, args.paper, args.mode)
                    if args.paper or args.mode else [r for r in m["papers"].values() if r["status"] in COMPLETE])
            delivery.deliver(sys.modules[__name__], out, rows, args.destination, args.zip_path, args.scratch_id)
        elif args.command == "status":
            selected = [m["papers"][args.job]] if args.job else v3.choose(m,args.paper,args.mode) if args.paper or args.mode else list(m["papers"].values())
            print(json.dumps(dict(m, papers={r.get("job_id",r["paper_id"]):r for r in selected}), ensure_ascii=False, indent=2))
        elif args.command == "package":
            subset = dict(m, papers={r.get("job_id",r["paper_id"]):r for r in ([m["papers"][args.job]] if args.job else v3.choose(m,args.paper,args.mode))}) if args.paper or args.mode or args.job else m
            package(out, subset, args.zip_path)
        elif args.command in {"crop", "commit", "fail", "plan", "register-asset", "teaching-plan", "teaching-review"}:
            row = m["papers"].get(args.job) if args.job else v3.one(m,args.paper,args.mode)
            if row is None:
                raise ValueError(f"Unknown paper ID: {args.paper}")
            if args.command in {"plan", "register-asset"}:
                (v3.save_plan if args.command == "plan" else v3.register)(sys.modules[__name__],args,out,m,row)
            elif args.command in {"teaching-plan", "teaching-review"}:
                (v4.save_teaching_plan if args.command == "teaching-plan" else v4.save_teaching_review)(sys.modules[__name__],args,out,m,row)
            else:
                {"crop": crop, "commit": commit, "fail": record_failure}[args.command](args, out, m, row)
        else:
            results = []
            rows = [m["papers"][args.job]] if args.job else v3.choose(m,args.paper,args.mode)
            for row in rows:
                if row.get("md_path"):
                    if args.command == "render":
                        render_row(out, m, row)
                    content_warnings = profile_content(inside(out, row["md_path"]).read_text(encoding="utf-8"), row["mode"])[1] if row.get("report_profile_version", 1) >= 2 and inside(out, row["md_path"]).exists() else []
                    results.append(dict(paper_id=row["paper_id"], errors=check_report(out, row), warnings=content_warnings))
            indexes(out, m)
            print(json.dumps(results, ensure_ascii=False, indent=2))
            if any(r["errors"] for r in results):
                return 1
    return 0


import v3
v3.install(sys.modules[__name__])
import v4
v4.install(sys.modules[__name__])

if __name__ == "__main__":
    try:
        sys.exit(cli())
    except (ValueError, RuntimeError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
