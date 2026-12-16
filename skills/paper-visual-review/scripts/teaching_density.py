"""Measured teaching coverage for complete V4 read/derive reports."""
import hashlib
import re
from collections import defaultdict
from urllib.parse import unquote

LEGACY_VERSION = "golden_density_v1"
VERSION = "golden_density_v2"
SUPPORTED_VERSIONS = frozenset({LEGACY_VERSION, VERSION})
# Minimum/target upper: Han prose, original teaching raster, primary source raster.
RULES = [
 ("论文概览与核心发现", (240,380),(0,1),(0,1)),
 ("前置知识", (700,1100),(3,5),(0,1)),
 ("研究背景与价值", (240,400),(0,1),(0,1)),
 ("已有方法与研究缺口", (260,440),(0,1),(0,1)),
 ("整体方法与研究路线", (400,700),(1,2),(0,2)),
 ("mechanism", (850,1400),(3,5),(0,3)),
 ("experiment", (1850,2900),(4,8),(2,8)),
 ("创新点与贡献", (280,480),(0,1),(0,1)),
 ("全文总结", (550,850),(0,2),(0,1)),
]
LEGACY_BANDS=((5600,8300),(11,20),(4,10))
BANDS=((5600,8300),(13,20),(4,10))
ROLE_PATTERNS={
 "mechanism": r'(?:核心机制|核心论证|模型假设|分类框架)[｜|].+',
 "experiment": r'(?:实验设计与结果|理论验证与结果|研究证据与归纳)[｜|].+',
}
TYPES={"object_structure","state_transition","numerical_plot","spatial_comparison"}

def role(title):
    title=re.sub(r'^\d{2}\s+','',title)
    return next((name for name,p in ROLE_PATTERNS.items() if re.fullmatch(p,title)),title)

def raster_content_digest(path):
    # An otherwise unchanged PNG is still the same figure if metadata or compression differs.
    from PIL import Image, ImageOps
    with Image.open(path) as opened:
        # Match displayed orientation and normalize hidden transparent pixels onto white.
        img = ImageOps.exif_transpose(opened).convert("RGBA")
        rgb = Image.new("RGBA", img.size, "white")
        rgb.alpha_composite(img)
        h = hashlib.sha256(f"{rgb.width}x{rgb.height}:".encode("ascii"))
        h.update(rgb.convert("RGB").tobytes())
        return h.hexdigest()

def metrics(source, assets, *, version=VERSION):
    # Only Markdown-rendered, top-level H2 sections, with actual registered PNG/JPG.
    from markdown_it import MarkdownIt
    parser=MarkdownIt().enable('table')
    tokens=parser.parse(source)
    counts=defaultdict(lambda:[0,0,0])
    seen=set()
    here=None
    for i,t in enumerate(tokens):
        if t.type=='heading_open' and t.tag=='h2' and t.level==0:
            here=role(tokens[i+1].content)
            counts[here]
        if here is None or t.type!='inline' or tokens[i-1].type=='heading_open':
            continue
        for inline in t.children or ():
            if inline.type=='text':
                clean=re.sub(r'\\\(.*?\\\)|\$[^$]*\$','',inline.content)
                counts[here][0]+=len(re.findall(r'[\u3400-\u9fff]',clean))
            if inline.type!='image':
                continue
            path=unquote(inline.attrGet('src') or '')
            record=assets.get(path,{})
            digest=record.get('sha256')
            if digest and version==VERSION and record.get("family")=="teaching":
                digest=record.get("raster_content_sha256") or digest
            family=record.get('family')
            if not digest or digest in seen or family not in ('teaching','source') or not re.fullmatch(r'assets/[^/\\?#]+\.(?:png|jpe?g)',path,re.I):
                continue
            seen.add(digest)
            counts[here][1 if family=='teaching' else 2]+=1
    return dict(counts)

def report(source, assets, lack_of_primary_visuals=False, *, version=VERSION):
    if version not in SUPPORTED_VERSIONS:
        raise ValueError("Unknown teaching density version: "+str(version))
    measured=metrics(source,assets,version=version)
    errors=[]
    fields=('汉字','教学图','原始证据图')
    for section,*bands in RULES:
        for i,(low,_) in enumerate(bands):
            if i==2 and lack_of_primary_visuals: continue
            if measured.get(section,[0,0,0])[i]<low:
                errors.append(f'{section} {fields[i]}不足：{measured.get(section,[0,0,0])[i]} < {low}')
    totals=[sum(measured.get(section,[0,0,0])[i] for section,*_ in RULES) for i in range(3)]
    for i,(low,_) in enumerate(LEGACY_BANDS if version==LEGACY_VERSION else BANDS):
        if i==2 and lack_of_primary_visuals: continue
        if totals[i]<low:
            errors.append(f'全文{fields[i]}不足：{totals[i]} < {low}')
    return dict(sections=measured,totals=totals,errors=errors)
