"""Portable release helpers. Never download/install dependencies or inspect local disks."""
from __future__ import annotations
import argparse
import hashlib
import importlib
import importlib.metadata as metadata
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import unquote

SKILL = Path(__file__).resolve().parents[1]
ENGINE = SKILL / "scripts" / "paper_review.py"
DEPENDENCIES = {
    "PyMuPDF": ("pymupdf", "1.28.2"), "markdown-it-py": ("markdown_it", "4.0.0"),
    "latex2mathml": ("latex2mathml", "3.81.1"), "Pillow": ("PIL", None),
}
SDK = {"svg","g","defs","title","desc","rect","circle","ellipse","line","polygon","polyline","path","text","tspan",
       "marker","use","clipPath","mask","pattern","linearGradient","radialGradient","stop","symbol","textPath"}
REF = re.compile(r"#[A-Za-z_][\w.:-]*\Z")
URL = re.compile(r"url\s*\(\s*(['\"]?)(#[A-Za-z_][\w.:-]*)\1\s*\)", re.I)

def versions():
    found={}
    for package,(module,wanted) in DEPENDENCIES.items():
        try:
            n=metadata.version(package)
            importlib.import_module(module)
            major=int(n.split(".",1)[0])
            ok=(n==wanted) if wanted else 10<=major<13
            found[package]={"found":n,"want":wanted or ">=10,<13","ready":ok}
        except (ImportError, OSError, ValueError) as exc:
            found[package]={"ready":False,"error":type(exc).__name__}
    import teaching_density
    density = {"version":teaching_density.VERSION,"min_independent_teaching_figures":teaching_density.BANDS[1][0]}
    return {"python":platform.python_version(),"platform":platform.system(),
            "architecture":platform.machine(),"dependencies":found,
            "teaching_density":density,
            "reading_delivery":{"layout":"per_paper_html_md_assets_v1","command":"deliver"},
            "ready":sys.version_info>=(3,11) and all(x["ready"] for x in found.values())}

def output(obj):
    print(json.dumps(obj,ensure_ascii=False,indent=2))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def under(root, value):
    p=(root/value).resolve()
    if not p.is_relative_to(root) or p==root:
        raise ValueError("Input/output must be strictly inside the declared session workspace.")
    return p

def svg_bytes(source):
    if len(source)>4_000_000 or re.search(rb"<\s*!(?:DOCTYPE|ENTITY)|<\?",source,re.I):
        raise ValueError("SVG must be declarative; no DOCTYPE, entities or processing instructions.")
    root=ET.fromstring(source)
    ns="{http://www.w3.org/2000/svg}"
    if root.tag!=ns+"svg":
        raise ValueError("Expected an SVG document.")
    for el in root.iter():
        if not el.tag.startswith(ns) or el.tag.removeprefix(ns) not in SDK:
            raise ValueError("Unsupported SVG element: "+el.tag)
        for key,value in el.attrib.items():
            prop=key.split("}")[-1].lower()
            if prop.startswith("on") or prop in {"style","src","base"}:
                raise ValueError("Executable, styled or externally bound SVG attribute.")
            if prop=="href" and not REF.fullmatch(value):
                raise ValueError("SVG links must be local fragment references.")
            if re.search(r"url\s*\(",value,re.I) and re.search(r"url\s*\(",URL.sub("",value),re.I):
                raise ValueError("SVG resource must be a local fragment reference.")
    return source

def raster(src,dst,width):
    import pymupdf
    from PIL import Image
    if not 700<=width<=2400 or dst.suffix.lower()!=".png" or src.suffix.lower()!=".svg" or dst.exists():
        raise ValueError("Select a new PNG path and a target width between 700 and 2400 pixels.")
    with pymupdf.open(stream=svg_bytes(src.read_bytes()),filetype="svg") as doc:
        if len(doc)!=1: raise ValueError("Expected one SVG frame.")
        page=doc[0]
        if not 1<=page.rect.width<=10000 or not 0.12<=page.rect.height/page.rect.width<=3.0:
            raise ValueError("Unexpected SVG page size/aspect.")
        pix=page.get_pixmap(matrix=pymupdf.Matrix(width/page.rect.width,width/page.rect.width),alpha=False)
        dst.parent.mkdir(parents=True,exist_ok=True)
        with dst.open("xb") as f:
            f.write(pix.tobytes("png"))
    with Image.open(dst) as img:
        img.load()
        return {"pixel_size":list(img.size),"png_sha256":digest(dst),"svg_sha256":digest(src),
                "font_legibility":"must be checked visually; pure Python does not certify CJK font coverage"}

def probe(work):
    import pymupdf
    from PIL import Image
    sys.path.insert(0,str(ENGINE.parent))
    import paper_review as e
    import teaching_density
    receipts={}
    def cli(*args):
        proc=subprocess.run([sys.executable,"-B",str(ENGINE),*map(str,args)],cwd=work,
                            encoding="utf-8",capture_output=True,check=True)
        return proc.stdout
    src=work/"两页-合成试题.pdf"
    out=work/"会话输出"
    with pymupdf.open() as doc:
        for n in (1,2):
            p=doc.new_page()
            p.insert_text((48,56),f"Synthetic test: unique sentinel page {n} of 2.")
            p.draw_rect(pymupdf.Rect(95,110,220,225),color=(0.19,0.4,0.6),width=4)
        doc.save(src)
    # Actual CLI extraction; deterministic cache reuse with a second run.
    job=json.loads(cli("prepare","--input",src,"--output",out,"--mode","read"))
    manifest_path=out/".paper-review"/"batch_manifest.json"
    row=next(iter(json.loads(manifest_path.read_text(encoding="utf-8"))["papers"].values()))
    doc_cache=out/row["cache_path"]
    raw=(doc_cache/"fulltext.md").read_text(encoding="utf-8")
    assert all(f"unique sentinel page {i} of 2" in raw for i in (1,2))
    assert row["required_teaching_density"] == teaching_density.VERSION
    before=digest(doc_cache/"fulltext.md")
    cli("prepare","--input",src,"--output",out,"--mode","read")
    again=json.loads(manifest_path.read_text(encoding="utf-8"))["papers"]
    assert len(again)==1 and digest(doc_cache/"fulltext.md")==before
    receipts["extract_and_resume"]={"pages":2,"unchanged_cache_sha256":before,"jobs":len(again)}
    cropped=json.loads(cli("crop","--output",out,"--paper",row["paper_id"],"--job",row["job_id"],
                           "--page",2,"--bbox",85,100,235,240,"--dpi",144,"--label","rect","--source-label","Synthetic rectangle"))
    figure=out/cropped["asset_path"]
    with Image.open(figure) as im:
        im.load()
        assert im.size==(300,280)
        assert any(r<100 and g<150 and b>80 for r,g,b in im.convert("RGB").getdata())
    receipts["crop"]={"pdf_page":cropped["pdf_page"],"bbox":cropped["bbox"],"sha256":digest(figure)}
    svg=work/"图源.svg"; png=out/"assets/state.png"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="200"><rect width="640" height="200" fill="white"/><circle cx="130" cy="100" r="50" fill="steelblue"/><circle cx="480" cy="100" r="50" fill="coral"/></svg>',encoding="utf-8")
    receipts["svg_raster"]=raster(svg,png,1500)
    markdown="## 02 前置知识\n\n合成材料示例，不作科学结论。\n\n![教学图](assets/state.png)\n\n![证据图]("+cropped["asset_path"]+")\n\n合成 PDF 物理页 2；公式示例 $2+3=5$。"
    negative=teaching_density.report(markdown,{"assets/state.png":{"family":"teaching","sha256":digest(png)}})
    assert len(negative["errors"])>=10
    assert "全文教学图不足：1 < 13" in negative["errors"]
    for invalid in (
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><use href="https://example.org/a.svg#x"/></svg>',
        b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg"/>'):
        try: svg_bytes(invalid)
        except ValueError: continue
        raise AssertionError("Unsafe SVG was accepted")
    receipts["negative_checks"]={"short_draft_blocks":len(negative["errors"]),"unsafe_svg_cases_rejected":3,
                                 "min_independent_teaching_figures":teaching_density.BANDS[1][0]}
    html=e.render(markdown,"合成离线检查页",profile=4)
    assert "<math" in html and "<script" not in html and "<svg" not in html
    for path in re.findall(r'<img[^>]+src="([^"]+)"',html):
        assert (out/unquote(path)).is_file() and path.startswith("assets/")
    (out/"preview.html").write_text(html,encoding="utf-8")
    (out/"preview.md").write_text(markdown,encoding="utf-8")
    review_zip=work/"probe-preview.zip"
    zentries=["preview.md","preview.html","assets/state.png",cropped["asset_path"]]
    with zipfile.ZipFile(review_zip,"x",zipfile.ZIP_DEFLATED) as z:
        for rel in zentries: z.write(out/rel,rel)
    with zipfile.ZipFile(review_zip) as z: assert sorted(z.namelist())==sorted(zentries) and z.testzip() is None
    receipts["offline_preview"]={"zip_files":zentries,"mathml":True,"status":"preview_only_not_scientific_acceptance",
                                 "browser_visual_review":"not performed by this script"}
    receipts["runtime"]=versions()
    (work/"probe-result.json").write_text(json.dumps(receipts,ensure_ascii=False,indent=2),encoding="utf-8")
    return receipts

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("doctor")
    p=sub.add_parser("probe",help="Run a synthetic probe. Create a new folder inside the given existing session workspace.")
    p.add_argument("--workspace",required=True)
    p.add_argument("--output",required=True)
    p=sub.add_parser("svg",help="Rasterize a newly drawn declarative SVG to PNG; not a browser legibility pass.")
    p.add_argument("--workspace",required=True)
    p.add_argument("--input",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--width",type=int,default=1500)
    args=ap.parse_args()
    report=versions()
    if not report["ready"] or args.cmd=="doctor":
        output(report); return 0 if report["ready"] else 2
    root=Path(args.workspace).resolve(strict=True)
    if not root.is_dir(): raise ValueError("The session workspace must be a directory.")
    target=under(root,args.output)
    if args.cmd=="svg":
        output(raster(under(root,args.input),target,args.width))
    else:
        target.mkdir(parents=False,exist_ok=False)
        output(probe(target))
    return 0

if __name__=="__main__":
    raise SystemExit(main())

