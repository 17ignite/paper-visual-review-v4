"""Run the V4 CLI contract on a synthetic PDF without claiming semantic review."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pymupdf as fitz
from PIL import Image, ImageDraw

parser = argparse.ArgumentParser(description="Run a V4 synthetic candidate workflow in a new directory")
parser.add_argument("--output", required=True, help="New demo workspace; must not already exist")
ns = parser.parse_args()
BASE = Path(ns.output).expanduser().resolve()
BASE.mkdir(parents=True, exist_ok=False)
CLI = Path(__file__).resolve().parents[1] / "scripts" / "paper_review.py"
SOURCE, OUT = BASE / "synthetic.pdf", BASE / "output"
COMMANDS = []


def run(*items):
    result = subprocess.run([sys.executable, str(CLI), *map(str, items)], capture_output=True, encoding="utf-8")
    COMMANDS.append(dict(args=list(map(str, items)), returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return result.stdout


def writejson(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


with fitz.open() as document:
    for number in range(2):
        page = document.new_page()
        page.insert_text((50, 50), f"Synthetic V4 fixture, physical page {number + 1}. Not a scientific paper.")
        page.insert_text((50, 75), "Figure 1. Red source rectangle for provenance checks.")
        page.draw_rect(fitz.Rect(55, 120, 330, 300), color=(1, 0, 0), width=3)
    document.save(SOURCE)

run("--help")
run("prepare", "--input", SOURCE, "--output", OUT, "--mode", "read")
manifest_path = OUT / ".paper-review" / "batch_manifest.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
row = next(iter(manifest["papers"].values()))
assert row["report_profile_version"] == 4 and row["stage"] == "awaiting_teaching_plan"
paper_id, job_id = row["paper_id"], row["job_id"]
crop = json.loads(run("crop", "--output", OUT, "--paper", paper_id, "--job", job_id,
                      "--page", 1, "--bbox", 40, 100, 350, 320,
                      "--label", "fig01", "--source-label", "Figure 1"))

visual_plan = dict(
    schema_version=3, paper_id=paper_id, mode="read", status="planned",
    concepts=[dict(id="C1", term="state", level="L4", depends_on=[], location="02 前置知识",
                   visual_required=True, status="verified", visual_ids=["V1"])],
    mechanisms=[dict(id="M1", name="state transition", location="06 核心机制｜具体状态变化",
                     visual_required=True, status="verified", visual_ids=["V1"])],
    source_inventory=[dict(id="S1", source_document="main", pdf_page=1, source_label="Figure 1",
                           kind="figure", required=True, status="verified", visual_ids=["V2"])],
    formula_inventory=[], exceptions=[dict(scope="formula_inventory", reason="Synthetic fixture has no formulas")],
    visuals=[
        dict(id="V1", subtype="mechanism", required=True, goal="Track a numerical state",
             source_ids=["C1", "M1"], location="06 核心机制｜具体状态变化", tool="programmatic",
             status="planned", visual_role="state_transition", question_answered="How does 8 become 13?",
             observable_content="values 8 and 13 joined by an operation arrow"),
        dict(id="V2", subtype="original_figure", required=True, goal="Show source evidence",
             source_ids=["S1"], location="07 实验设计与结果｜合成来源图", tool="pdf_crop",
             status="planned", visual_role="annotated_source", question_answered="What did the source contain?",
             observable_content="labelled red source rectangle"),
    ],
)
visual_file = BASE / "visual-plan.json"
writejson(visual_file, visual_plan)
run("plan", "--output", OUT, "--paper", paper_id, "--job", job_id, "--plan", visual_file)

teaching_image = BASE / "state-transition.png"
image = Image.new("RGB", (700, 260), "white")
draw = ImageDraw.Draw(image)
draw.rectangle((40, 65, 230, 185), outline="#286090", width=5)
draw.text((110, 105), "8", fill="black")
draw.line((240, 125, 450, 125), fill="black", width=5)
draw.polygon([(450, 125), (425, 110), (425, 140)], fill="black")
draw.text((315, 92), "+ 5", fill="black")
draw.rectangle((460, 65, 650, 185), outline="#208060", width=5)
draw.text((525, 105), "13", fill="black")
draw.text((175, 215), "Synthetic state transition; not scientific data", fill="black")
image.save(teaching_image)

registered = {}
for ident, file_path, kind, subtype, role, bbox in [
    ("V1", teaching_image, "explanatory", "mechanism", "state_transition", None),
    ("V2", OUT / crop["asset_path"], "cropped", "original_figure", "annotated_source", crop["bbox"]),
]:
    metadata = dict(kind=kind, subtype=subtype, basis="Synthetic fixture only",
                    generator="programmatic" if ident == "V1" else "pdf_crop", source_label="Figure 1",
                    source_document="main", source_sha256=row["full_sha256"], pdf_page=1,
                    bbox=bbox, dpi=160, visual_role=role)
    if ident == "V1":
        metadata["generation"] = dict(code="Pillow rectangle/arrow example", params=dict(input=8, add=5), random_seed=None)
    metadata_file = BASE / f"{ident}.metadata.json"
    writejson(metadata_file, metadata)
    registered[ident] = json.loads(run("register-asset", "--output", OUT, "--paper", paper_id, "--job", job_id,
                                       "--plan-id", ident, "--file", file_path, "--metadata", metadata_file))

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
row = manifest["papers"][job_id]
saved_visual = json.loads((OUT / row["visual_plan_path"]).read_text(encoding="utf-8"))
for item in saved_visual["visuals"]:
    item["status"] = "verified"
writejson(visual_file, saved_visual)
run("plan", "--output", OUT, "--paper", paper_id, "--job", job_id, "--plan", visual_file)

teaching_plan = dict(
    schema_version=4, paper_id=paper_id, job_id=job_id, mode="read", source_sha256=row["full_sha256"],
    concepts=[dict(id="TC1", term="state", level="L4", depends_on=[], definition_location="02 前置知识",
                   source_locator="PDF p.1", required=True)],
    units=[dict(id="U1", location="06 核心机制｜具体状态变化", required=True, source_locator="PDF p.1",
                reference_ids=["05"], reference_practice="show actual values before and after the operation",
                concept_ids=["TC1"], reader_question="How does the state change?", initial_state="value 8",
                operations=["add 5"], intermediate_states=["8 + 5"], output="value 13",
                why="the operation adds five", visual_ids=["V1"], required_question_types=["process", "why"],
                status="planned")],
    visual_extensions=[dict(id="V1", visual_role="state_transition", question_answered="How does 8 become 13?",
                            observable_content="values 8 and 13 joined by an operation arrow",
                            basis="synthetic calculation", status="planned")], exceptions=[])
teaching_file = BASE / "teaching-plan.json"
writejson(teaching_file, teaching_plan)
run("teaching-plan", "--output", OUT, "--paper", paper_id, "--job", job_id, "--plan", teaching_file)

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
row = manifest["papers"][job_id]
titles = ["论文概览与核心发现", "前置知识", "研究背景与价值", "已有方法与研究缺口", "整体方法与研究路线",
          "核心机制｜具体状态变化", "实验设计与结果｜合成来源图", "创新点与贡献", "全文总结"]
sections = []
for number, title in enumerate(titles, 1):
    body = "**核心结论：** 本节只验证 V4 文件、状态与复核绑定，不产生科研结论。\n\n这是合成材料的解释正文。"
    if number == 2:
        body += " 状态是某一时刻全部可观察值的集合。"
    if number == 6:
        body += " 状态从输入逐步变成输出，中间状态可追踪。输入为 8，执行加 5，得到 13；若输入改为 10，同一操作得到 15。"
        body += f"\n\n![状态变化教学图]({registered['V1']['asset_path']})\n\n教学示意：实际数值和状态变化。"
    if number == 7:
        body += f"\n\n![合成来源图]({registered['V2']['asset_path']})\n\n来源：合成 PDF 物理第 1 页 Figure 1。"
    sections.append(f"## {number:02d} {title}\n\n{body}")
draft_text = "# 合成 V4 候选报告\n\n" + "\n\n".join(sections)
draft = BASE / "draft.md"
draft.write_text(draft_text, encoding="utf-8")

teaching_path, visual_path = OUT / row["teaching_plan_path"], OUT / row["visual_plan_path"]
question_evidence = [dict(report_location="06 核心机制｜具体状态变化",
                          quote="状态从输入逐步变成输出，中间状态可追踪。",
                          image_path=registered["V1"]["asset_path"], image_sha256=registered["V1"]["sha256"])]
review = dict(
    schema_version=4, paper_id=paper_id, job_id=job_id,
    draft_sha256=hashlib.sha256(draft_text.encode("utf-8")).hexdigest(),
    teaching_plan_sha256=sha(teaching_path), visual_plan_sha256=sha(visual_path),
    asset_sha256={registered["V1"]["asset_path"]: registered["V1"]["sha256"]},
    reviewer_mode="same_agent_self_check", review_provenance={}, independent_review_passed=False,
    teaching_reviewed=True,
    unit_reviews=[dict(unit_id="U1", selected_reference_ids=["05"],
                       reference_practice="show actual values before and after the operation", questions=[
        dict(question_id="Q1", question_type="process", prompt="If input is 10, apply the operation.",
             prerequisite_ids=["TC1"], reader_answer="15", evidence=question_evidence, result="passed",
             reason="The report exposes the add-five operation."),
        dict(question_id="Q2", question_type="why", prompt="Why is the output larger?",
             prerequisite_ids=["TC1"], reader_answer="Because five is added.", evidence=question_evidence,
             result="passed", reason="The operation and values are explicit."),
    ], status="passed")],
    visual_reviews=[dict(visual_id="V1", asset_path=registered["V1"]["asset_path"],
                         asset_sha256=registered["V1"]["sha256"],
                         actual_observation="The PNG shows 8, a +5 arrow, and 13.",
                         visual_role="state_transition", scientific_check="8 + 5 = 13 is correct.", status="passed")],
    blocking_issues=[], revision_history=[],
    scientific_review=dict(status="passed", source_evidence=[dict(pdf_page=1, source_label="synthetic Figure 1",
                                                                   finding="fixture only")]),
    structural_pass=True, human_review_status="pending", human_feedback=None,
    limitations=["Synthetic same-agent contract demo; semantic understanding and independent review are not claimed."])
review_file = BASE / "teaching-review.json"
writejson(review_file, review)
run("teaching-review", "--output", OUT, "--paper", paper_id, "--job", job_id,
    "--review", review_file, "--markdown", draft)

evidence_file = BASE / "evidence.json"
writejson(evidence_file, dict(full_text_reviewed=True, pages_reviewed=[1, 2],
                              claims=[dict(claim="The fixture labels itself synthetic.", pdf_page=1,
                                           source_label="page heading", source_type="author_statement", checked=True)]))
run("commit", "--output", OUT, "--paper", paper_id, "--job", job_id, "--markdown", draft,
    "--evidence", evidence_file, "--qa", review_file, "--title", "合成 V4 候选报告",
    "--paper-type", "synthetic fixture", "--finding", "V4 contract demo; no scientific finding")
validation = json.loads(run("validate", "--output", OUT, "--paper", paper_id, "--job", job_id))
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
row = manifest["papers"][job_id]
assert row["status"] == "candidate_ready" and row["stage"] == "candidate_ready"
assert validation[0]["errors"] == []

result = dict(result="PASS", profile=4, status="candidate_ready", same_agent_cannot_publish=True,
              teaching_plan_bound=True, teaching_review_bound=True, actual_png_registered=True,
              human_review_status="pending",
              limitations="Synthetic contract demo only; no semantic or independent-reader claim.")
writejson(BASE / "results.json", result)
writejson(BASE / "commands.json", COMMANDS)
print(json.dumps(result, ensure_ascii=False, indent=2))
