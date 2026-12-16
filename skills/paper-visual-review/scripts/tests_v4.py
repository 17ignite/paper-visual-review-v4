"""T01–T20 deterministic V4 contract tests; no semantic-review claims."""
import argparse
import copy
import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

import paper_review as e
import tests_engine as legacy_tests
import tests_v3
import v3
import v4
import teaching_density


class V4Tests(unittest.TestCase):
    def setUp(self):
        legacy_tests.EngineTests.setUp(self)
        for target in ("v3.print", "v4.print"):
            quiet = patch(target, create=True)
            quiet.start()
            self.addCleanup(quiet.stop)

    makepdf = legacy_tests.EngineTests.makepdf
    legacy_prep = legacy_tests.EngineTests.prep
    draft = legacy_tests.EngineTests.draft

    def prep(self, mode=None, **kw):
        return self.legacy_prep(profile=4, mode=mode, **kw)

    def args(self, **kw):
        return argparse.Namespace(**kw)

    def fixture(self, reviewer_mode="same_agent_self_check"):
        row = self.prep()
        row.pop("required_teaching_contract")  # legacy fixture predating the strict contract
        row.pop("required_teaching_density")
        visual_plan = dict(
            schema_version=3, paper_id=row["paper_id"], mode=row["mode"], status="planned",
            concepts=[dict(id="C1", term="state", level="L4", depends_on=[], location="02 前置知识", visual_required=True, status="verified", visual_ids=["V1"])],
            mechanisms=[dict(id="M1", name="transition", location="06 核心机制｜具体合成过程", visual_required=True, status="verified", visual_ids=["V1"])],
            source_inventory=[dict(id="S1", source_document="main", pdf_page=1, source_label="Figure 1", kind="figure", required=True, status="verified", visual_ids=["V2"])],
            formula_inventory=[], exceptions=[dict(scope="formula_inventory", reason="Synthetic fixture has no formulas")],
            visuals=[
                dict(id="V1", subtype="mechanism", required=True, goal="Track a state", source_ids=["C1", "M1"], location="06 核心机制｜具体合成过程", tool="programmatic", status="planned", visual_role="state_transition", question_answered="How does the state change?", observable_content="three numbered states with changed values"),
                dict(id="V2", subtype="original_figure", required=True, goal="See source evidence", source_ids=["S1"], location="07 实验设计与结果｜合成材料", tool="pdf_crop", status="planned", visual_role="annotated_source", question_answered="What did the source show?", observable_content="source axes and labels"),
            ],
        )
        visual_file = self.root / "visual-plan.json"
        e.writejson(visual_file, visual_plan)
        v3.save_plan(e, self.args(plan=str(visual_file)), self.out, self.m, row)
        records = []
        for index, visual in enumerate(visual_plan["visuals"]):
            image = Image.new("RGB", (420, 220), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((20, 40, 100, 120), outline="blue", width=4)
            draw.rectangle((160, 40, 240, 120), outline="green", width=4)
            draw.line((100, 80, 160, 80), fill="black", width=4)
            draw.text((25, 150), f"STATE {index}: 8 -> 13", fill="black")
            image_file = self.root / f"{visual['id']}.png"
            image.save(image_file)
            metadata = dict(
                kind="explanatory" if index == 0 else "cropped", subtype=visual["subtype"], basis="Synthetic fixture",
                generator="programmatic" if index == 0 else "pdf_crop", source_label="Figure 1", bbox=None if index == 0 else [20, 20, 300, 200],
                pdf_page=1, source_document="main", visual_role=visual["visual_role"],
            )
            metadata_file = self.root / f"{visual['id']}.json"
            e.writejson(metadata_file, metadata)
            v3.register(e, self.args(metadata=str(metadata_file), file=str(image_file), plan_id=visual["id"]), self.out, self.m, row)
            records.append(row["assets"][-1])
        visual_plan = e.readjson(self.out / row["visual_plan_path"])
        for visual in visual_plan["visuals"]:
            visual["status"] = "verified"
        e.writejson(visual_file, visual_plan)
        v3.save_plan(e, self.args(plan=str(visual_file)), self.out, self.m, row)

        titles = ["论文概览与核心发现", "前置知识", "研究背景与价值", "已有方法与研究缺口", "整体方法与研究路线", "核心机制｜具体合成过程", "实验设计与结果｜合成材料", "创新点与贡献", "全文总结"]
        sections = []
        for number, title in enumerate(titles, 1):
            text = "这是合成材料的解释正文，不是实际科学结果。"
            if number == 2:
                text += " 02 前置知识在此定义 state。"
            if number == 6:
                text += " 状态从输入逐步变成输出，中间状态可追踪。改变输入后仍可按步骤计算：$8+5=13$。"
                text += f"\n\n![状态变化教学图]({records[0]['asset_path']})\n\n教学示意：实际数值和状态变化。"
            if number == 7:
                text += f"\n\n![原始合成材料]({records[1]['asset_path']})\n\n原始合成材料，保留轴和标签。"
            sections.append(f"## {number:02d} {title}\n\n{text}")
        source = "# 合成 V4 报告\n\n" + "\n\n".join(sections)
        draft = self.root / "draft-v4.md"
        draft.write_text(source, encoding="utf-8")

        teaching_plan = dict(
            schema_version=4, paper_id=row["paper_id"], job_id=row["job_id"], mode=row["mode"], source_sha256=row["full_sha256"],
            concepts=[dict(id="TC1", term="state", level="L4", depends_on=[], definition_location="02 前置知识", source_locator="PDF p.1", required=True)],
            units=[dict(id="U1", location="06 核心机制｜具体合成过程", required=True, source_locator="PDF p.1", reference_ids=["05"], reference_practice="show an actual array before and after the operation", concept_ids=["TC1"], reader_question="How does the state change?", initial_state="value 8", operations=["add 5"], intermediate_states=["8 + 5"], output="value 13", why="the operation adds five", visual_ids=["V1"], required_question_types=["process", "why"], status="planned")],
            visual_extensions=[dict(id="V1", visual_role="state_transition", question_answered="How does the state change?", observable_content="three numbered states with changed values", basis="synthetic teaching calculation", status="planned")],
            exceptions=[],
        )
        teaching_file = self.root / "teaching-plan.json"
        e.writejson(teaching_file, teaching_plan)
        v4.save_teaching_plan(e, self.args(plan=str(teaching_file)), self.out, self.m, row)

        teaching_path = self.out / row["teaching_plan_path"]
        visual_path = self.out / row["visual_plan_path"]
        quote = "状态从输入逐步变成输出，中间状态可追踪。"
        evidence = [dict(report_location="06 核心机制｜具体合成过程", quote=quote, image_path=records[0]["asset_path"], image_sha256=records[0]["sha256"])]
        review = dict(
            schema_version=4, paper_id=row["paper_id"], job_id=row["job_id"], draft_sha256=e.digest(source.encode("utf-8")),
            teaching_plan_sha256=e.filehash(teaching_path), visual_plan_sha256=e.filehash(visual_path), asset_sha256={records[0]["asset_path"]: records[0]["sha256"]},
            reviewer_mode=reviewer_mode, review_provenance=dict(reviewer_id="synthetic-independent-reader", reviewed_at="2026-12-02T00:00:00Z") if reviewer_mode == "independent_agent" else {},
            independent_review_passed=reviewer_mode == "independent_agent", teaching_reviewed=True,
            unit_reviews=[dict(unit_id="U1", selected_reference_ids=["05"], reference_practice="show an actual array before and after the operation", questions=[
                dict(question_id="Q1", question_type="process", prompt="If the input is 10, apply the operation.", prerequisite_ids=["TC1"], reader_answer="15", evidence=evidence, result="passed", reason="The draft states that the operation adds five."),
                dict(question_id="Q2", question_type="why", prompt="Why is the result larger?", prerequisite_ids=["TC1"], reader_answer="Because five is added.", evidence=evidence, result="passed", reason="The operation and state transition are explicit."),
            ], status="passed")],
            visual_reviews=[dict(visual_id="V1", asset_path=records[0]["asset_path"], asset_sha256=records[0]["sha256"], actual_observation="The image shows two boxes labelled by values 8 and 13 with an arrow.", visual_role="state_transition", scientific_check="The displayed addition 8+5=13 is correct.", status="passed")],
            blocking_issues=[], revision_history=[], scientific_review=dict(status="passed", source_evidence=[dict(pdf_page=1, source_label="synthetic source", finding="Fixture only")]),
            structural_pass=True, human_review_status="pending", human_feedback=None,
            limitations=["Synthetic contract fixture; no semantic understanding is claimed."] if reviewer_mode != "independent_agent" else [],
        )
        review_file = self.root / "teaching-review.json"
        e.writejson(review_file, review)
        v4.save_teaching_review(e, self.args(review=str(review_file), markdown=str(draft)), self.out, self.m, row)
        evidence_file = self.root / "evidence.json"
        e.writejson(evidence_file, dict(full_text_reviewed=True, pages_reviewed=[1, 2], claims=[dict(claim="synthetic", pdf_page=1, source_label="section 1", source_type="author_statement", checked=True)]))
        commit_args = argparse.Namespace(markdown=str(draft), evidence=str(evidence_file), qa=str(review_file), title="Synthetic V4", year="2026", paper_type="test", finding="contract", relevance=None)
        return row, commit_args, teaching_plan, review, source, teaching_file, review_file

    def bound_errors(self, row, review, source):
        plan_path = self.out / row["teaching_plan_path"]
        visual_path = self.out / row["visual_plan_path"]
        return v4.review_errors(e, review, row, source, e.readjson(plan_path), e.filehash(plan_path), e.readjson(visual_path), e.filehash(visual_path), self.out)

    def v3_fixture(self):
        original = self.prep
        self.prep = lambda mode=None, **kw: self.legacy_prep(profile=3, mode=mode, **kw)
        try:
            return tests_v3.V3Tests.fixture(self)
        finally:
            self.prep = original

    def test_t01_schema3_qa_rejected_only_for_v4(self):
        row, args, _, _, _, _, _ = self.fixture()
        schema3 = dict(schema_version=3, checks={}, content_review={}, limitations=[])
        bad = self.root / "schema3.json"; e.writejson(bad, schema3); args.qa = str(bad)
        with self.assertRaisesRegex(ValueError, "V4|saved V4"):
            e.commit(args, self.out, self.m, row)
        self.assertFalse(any("schema required" in error for error in v3.qa_errors(schema3, "read")))

    def test_t02_missing_plan_and_definition_binding_rejected(self):
        row = self.prep()
        with self.assertRaisesRegex(ValueError, "teaching plan"):
            v4._read_bound(e, self.out, row, "# draft")
        plan = dict(schema_version=4, paper_id=row["paper_id"], job_id=row["job_id"], mode=row["mode"], source_sha256=row["full_sha256"], concepts=[], units=[], visual_extensions=[], exceptions=[])
        self.assertTrue(v4.teaching_plan_errors(plan, row))

    def test_t03_concept_dependency_cycle_rejected(self):
        row, _, plan, _, _, _, _ = self.fixture()
        plan["concepts"] += [dict(id="TC2", term="a", level="L2", depends_on=["TC3"], definition_location="02 前置知识", source_locator="p1", required=True), dict(id="TC3", term="b", level="L2", depends_on=["TC2"], definition_location="02 前置知识", source_locator="p1", required=True)]
        self.assertTrue(any("cycle" in error for error in v4.teaching_plan_errors(plan, row)))

    def test_t04_missing_exact_evidence_quote_rejected(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["unit_reviews"][0]["questions"][0]["evidence"][0]["quote"] = "not in draft"
        self.assertTrue(any("evidence_quote" in error for error in self.bound_errors(row, review, source)))

    def test_t05_fact_only_questions_rejected(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["unit_reviews"][0]["questions"] = [dict(question_id="QF", question_type="fact", prompt="Name it", reader_answer="state", reason="memory", result="passed", evidence=review["unit_reviews"][0]["questions"][0]["evidence"])]
        self.assertTrue(any("applied questions" in error for error in self.bound_errors(row, review, source)))

    def test_new_and_persisted_legacy_job_contracts(self):
        row, _, plan, _, _, _, _ = self.fixture()
        self.assertEqual(v4.teaching_plan_errors(plan, row), [])
        row = self.prep()
        self.assertNotIn("required_teaching_contract", row)  # existing row retained
        self.prep(mode="derive")
        fresh = next(r for r in self.m["papers"].values() if r["mode"] == "derive")
        self.assertEqual(fresh["required_teaching_contract"], v4.STRICT_TEACHING)
        self.assertEqual(fresh["required_teaching_density"], teaching_density.VERSION)
        self.assertTrue(any("contract required" in error for error in v4.teaching_plan_errors(plan, fresh)))
        plan["teaching_contract"] = "unknown"
        self.assertTrue(any("Unknown teaching contract" in error for error in v4.teaching_plan_errors(plan, row)))
        self.prep(mode="review")
        strict_review = next(r for r in self.m["papers"].values() if r["mode"] == "review")
        self.assertNotIn("required_teaching_contract", strict_review)
        self.assertNotIn("required_teaching_density", strict_review)

    def test_golden_density_blocks_short_author_review(self):
        row, _, _, review, source, _, _ = self.fixture()
        self.assertEqual(self.bound_errors(row, review, source), [])
        row["required_teaching_density"] = teaching_density.VERSION
        audit = self.bound_errors(row, review, source)
        self.assertIn("mechanism 教学图不足：1 < 3", audit)
        self.assertIn("experiment 原始证据图不足：1 < 2", audit)
        self.assertTrue(any("全文汉字不足" in x for x in audit))
        review["source_shortfall"] = {"independent_audit": True, "reason": "声称没有原始证据", "evidence": []}
        self.assertTrue(any("independently verified" in x for x in self.bound_errors(row, review, source)))

    def test_density_ignores_titles_code_alt_remote_and_duplicate_hash(self):
        raw = """## 02 前置知识标题
### 标题文字不计

中文

![不计替代文字](assets/a.png)

![另一别名](assets/b.png)

![远程](https://example.org/image.png)

```
代码一段不能计入正文
```

## 06 核心机制｜角色
中文
"""
        files = {p: dict(family="teaching", sha256="same") for p in ("assets/a.png","assets/b.png","https://example.org/image.png")}
        self.assertEqual(teaching_density.metrics(raw.replace("前置知识标题","前置知识"), files), {"前置知识":[2,1,0], "mechanism":[2,0,0]})

    def test_density_v2_at_least_13_preserves_legacy_11(self):
        section_titles = (
            "论文概览与核心发现", "前置知识", "研究背景与价值",
            "已有方法与研究缺口", "整体方法与研究路线",
            "核心机制｜算例", "实验设计与结果｜原始证据", "创新点与贡献", "全文总结",
        )
        sections, assets = {}, {}
        for pos, (title, (_, text_band, fig_band, evidence_band)) in enumerate(zip(section_titles, teaching_density.RULES)):
            sections[pos] = [f"## {title}", "析" * (text_band[0] + 100)]
            for family, n in (("teaching", fig_band[0]), ("source", evidence_band[0])):
                for k in range(n):
                    path = f"assets/{family}{pos}{k}.png"
                    assets[path] = dict(family=family, sha256=path)
                    sections[pos].append(f"![]({path})")
        def add(family, n, digest=None, raster=None):
            path = f"assets/{family}-extra-{n}.png"
            assets[path] = dict(family=family, sha256=digest or path, raster_content_sha256=raster)
            sections[6].append(f"![]({path})")
        def source():
            return "\n\n".join("\n\n".join(x) for x in sections.values())
        for k in range(2):
            add("source", k)
        self.assertEqual(teaching_density.report(source(), assets)["totals"][1], 11)
        self.assertEqual(teaching_density.report(source(), assets, version=teaching_density.LEGACY_VERSION)["errors"], [])
        self.assertIn("全文教学图不足：11 < 13", teaching_density.report(source(), assets)["errors"])
        add("teaching", 1, raster="one")
        add("teaching", 2, raster="one")  # different files displaying the same pixels
        self.assertIn("全文教学图不足：12 < 13", teaching_density.report(source(), assets)["errors"])
        add("teaching", 3, raster="two")
        self.assertEqual(teaching_density.report(source(), assets)["totals"][1], 13)
        self.assertEqual(teaching_density.report(source(), assets)["errors"], [])

    def test_density_v2_pixel_digest_ignores_png_reencoding(self):
        first, second = self.root / "first.png", self.root / "second.png"
        im = Image.new("RGB", (50, 60), "blue")
        im.save(first, compress_level=0)
        im.save(second, compress_level=9)
        self.assertNotEqual(e.filehash(first), e.filehash(second))
        self.assertEqual(teaching_density.raster_content_digest(first), teaching_density.raster_content_digest(second))
        im.putpixel((0, 0), (0, 255, 0))
        im.save(second)
        self.assertNotEqual(teaching_density.raster_content_digest(first), teaching_density.raster_content_digest(second))

    def test_density_unknown_gate_fails_closed(self):
        row, _, _, review, source, _, _ = self.fixture()
        row["required_teaching_density"] = "unknown"
        self.assertIn("Unsupported teaching density gate: unknown", self.bound_errors(row, review, source))

    def test_failed_answer_cannot_be_hidden_by_unit_pass(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["unit_reviews"][0]["questions"][0]["result"] = "failed"
        self.assertTrue(any("Reader answer has not passed" in error for error in self.bound_errors(row, review, source)))

    def test_independent_reviewer_must_actually_pass(self):
        review = {"reviewer_mode": "independent_agent", "independent_review_passed": False}
        self.assertEqual(v4.publication_status(review, []), "candidate_ready")
        review["independent_review_passed"] = True
        self.assertEqual(v4.publication_status(review, []), "completed")

    def test_obstacle_picture_must_be_near_its_answer(self):
        path = "assets/diagram.png"
        image = f"![Diagram]({path})"
        self.assertTrue(v4.obstacle_visual_adjacent("### Prerequisite\n\nThe anchor.\n\n" + image, "The anchor.", path))
        self.assertFalse(v4.obstacle_visual_adjacent("### Prerequisite\n\nThe anchor.\n\n### Results\n\n" + image, "The anchor.", path))
        self.assertFalse(v4.obstacle_visual_adjacent("The anchor.\n\n" + "x" * 900 + "\n\n" + image, "The anchor.", path))
        self.assertFalse(v4.obstacle_visual_adjacent(f"The anchor.\n\nMention: {path}", "The anchor.", path))

    def test_strict_teaching_crosslinks_and_blind_provenance(self):
        row, _, plan, review, source, _, _ = self.fixture("independent_agent")
        visual_plan = e.readjson(self.out / row["visual_plan_path"])
        plan["teaching_contract"] = v4.STRICT_TEACHING
        unit = plan["units"][0]
        self.assertTrue(any("understanding obstacles" in error for error in v4.teaching_plan_errors(plan, row)))
        teaching, original = (a["plan_id"] for a in row["assets"][:2])
        anchor = review["unit_reviews"][0]["questions"][0]["evidence"][0]["quote"]
        limit = unit["location"]
        unit.update(obstacles=[dict(question="What changes?", resolution_anchor=anchor, visual_ids=[teaching])],
                    evidence_panels=[dict(panel="A", source_locator="PDF p1", evidence_visual_id=original, read_anchor=anchor, limit_anchor=limit)])
        review["review_provenance"].update(author_id=review["review_provenance"]["reviewer_id"], blind_to_author_assessment=True)
        review["teaching_plan_sha256"] = "plan"
        def errors():
            return v4.review_errors(e, review, row, source, plan, "plan", visual_plan, review["visual_plan_sha256"], self.out)
        self.assertTrue(any("distinct author/reviewer" in error for error in errors()))
        review["review_provenance"]["author_id"] = "separate-author"
        asset = row["assets"][1]
        review["asset_sha256"][asset["asset_path"]] = asset["sha256"]
        review["visual_reviews"].append(dict(visual_id=original, asset_path=asset["asset_path"], asset_sha256=asset["sha256"], actual_observation="Original", scientific_check="Source-like test fixture", status="passed"))
        row["required_teaching_contract"] = v4.STRICT_TEACHING
        self.assertEqual(errors(), [])
        result_source = source
        rel = row["assets"][0]["asset_path"]
        match = next(line for line in source.splitlines() if line.startswith("![") and rel in line)
        source = result_source.replace(match, "", 1) + "\n\n### Following result section\n\n" + match
        review["draft_sha256"] = v4.text_sha(e, source)
        self.assertTrue(any("verified and adjacent" in error for error in errors()))
        source = result_source
        review["draft_sha256"] = v4.text_sha(e, source)
        unit["evidence_panels"][0]["evidence_visual_id"] = teaching
        self.assertTrue(any("original local raster" in error for error in errors()))

    def test_t06_navigation_only_core_visual_rejected(self):
        row, _, plan, _, _, _, _ = self.fixture()
        plan["visual_extensions"][0]["visual_role"] = "navigation"
        self.assertTrue(any("effective teaching visual" in error for error in v4.teaching_plan_errors(plan, row)))

    def test_t07_missing_or_changed_visual_rejected(self):
        row, _, _, review, source, _, _ = self.fixture()
        asset = row["assets"][0]
        (self.out / asset["asset_path"]).unlink()
        self.assertTrue(any("file/hash" in error for error in self.bound_errors(row, review, source)))

    def test_t08_missing_actual_visual_review_rejected(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["visual_reviews"] = []
        self.assertTrue(any("visual review" in error for error in self.bound_errors(row, review, source)))

    def test_t09_unresolved_core_issue_blocks_commit(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["blocking_issues"] = [dict(issue_id="I1", severity="core", evidence="quote", reason="missing step", resolution_status="unresolved", review_result="failed")]
        review["limitations"] = ["core issue still open"]
        self.assertTrue(any("Unresolved core" in error for error in self.bound_errors(row, review, source)))

    def test_t10_text_change_makes_review_stale(self):
        row, _, _, review, source, _, _ = self.fixture()
        self.assertTrue(any("draft_sha256" in error for error in self.bound_errors(row, review, source + " changed")))

    def test_t11_plan_or_visual_change_makes_review_stale(self):
        row, _, _, review, source, _, _ = self.fixture()
        visual_path = self.out / row["visual_plan_path"]
        visual = e.readjson(visual_path); visual["status"] = "changed"; e.writejson(visual_path, visual)
        self.assertTrue(any("visual_plan_sha256" in error for error in self.bound_errors(row, review, source)))

    def test_t12_required_items_and_failure_history_cannot_disappear(self):
        row, commit_args, plan, review, _, teaching_file, review_file = self.fixture()
        plan["concepts"].append(dict(id="TC2", term="extra", level="L1", depends_on=[], definition_location="02 前置知识", source_locator="p1", required=True))
        e.writejson(teaching_file, plan); v4.save_teaching_plan(e, self.args(plan=str(teaching_file)), self.out, self.m, row)
        plan["concepts"] = [item for item in plan["concepts"] if item["id"] != "TC2"]
        e.writejson(teaching_file, plan)
        with self.assertRaisesRegex(ValueError, "silently remove"):
            v4.save_teaching_plan(e, self.args(plan=str(teaching_file)), self.out, self.m, row)
        # A saved resolved failure remains historical evidence and cannot be deleted later.
        review["teaching_plan_sha256"] = e.filehash(self.out / row["teaching_plan_path"])
        review["blocking_issues"] = [dict(issue_id="I-old", severity="core", evidence="old quote", reason="old gap", resolution_status="resolved", review_result="revised_passed")]
        review["revision_history"] = [dict(revision_id="R-old", before="missing step", after="step added")]
        e.writejson(review_file, review)
        v4.save_teaching_review(e, self.args(review=str(review_file), markdown=commit_args.markdown), self.out, self.m, row)
        review["blocking_issues"] = []; review["revision_history"] = []
        e.writejson(review_file, review)
        with self.assertRaisesRegex(ValueError, "silently remove"):
            v4.save_teaching_review(e, self.args(review=str(review_file), markdown=commit_args.markdown), self.out, self.m, row)

    def test_t13_false_independent_identity_rejected(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["independent_review_passed"] = True
        self.assertTrue(any("Contradictory" in error for error in self.bound_errors(row, review, source)))

    def test_t14_human_acceptance_needs_real_feedback(self):
        row, _, _, review, source, _, _ = self.fixture()
        review["human_review_status"] = "accepted"; review["human_feedback"] = None
        self.assertTrue(any("real user feedback" in error for error in self.bound_errors(row, review, source)))

    def test_t15_profiles_and_modes_coexist_with_shared_parser_cache(self):
        self.legacy_prep(profile=3, mode="read")
        self.prep(mode="read"); self.prep(mode="derive"); self.prep(mode="review")
        rows = list(self.m["papers"].values())
        self.assertEqual({row["report_profile_version"] for row in rows}, {3, 4})
        self.assertEqual({row["mode"] for row in rows}, {"read", "derive", "review"})
        self.assertEqual(len({row["cache_path"] for row in rows}), 1)

    def test_t16_completed_v3_output_only_resume_is_unchanged(self):
        row, args, _, _ = self.v3_fixture(); e.commit(args, self.out, self.m, row)
        before = (row["md_path"], e.filehash(self.out / row["md_path"]), row["config_fingerprint"])
        self.prep(input=None)
        self.assertEqual((row["md_path"], e.filehash(self.out / row["md_path"]), row["config_fingerprint"]), before)
        self.assertEqual(row["report_profile_version"], 3)

    def test_t17_reference_change_changes_content_not_parser_cache(self):
        isolated = self.root / "skill-copy"
        for name in ("assets", "references", "agents"):
            shutil.copytree(e.ROOT / name, isolated / name)
        shutil.copy2(e.ROOT / "SKILL.md", isolated / "SKILL.md")
        with patch.object(e, "ROOT", isolated):
            self.prep(); first = list(self.m["papers"].values())[-1]
            ref = isolated / "references/v4/examples/05_bff_program_mechanism.md"
            ref.write_text(ref.read_text(encoding="utf-8") + "\nchanged", encoding="utf-8")
            self.prep(); second = list(self.m["papers"].values())[-1]
        self.assertNotEqual(first["job_id"], second["job_id"])
        self.assertEqual(first["cache_path"], second["cache_path"])

    def test_t18_missing_image_and_offline_math_checks_are_real(self):
        row, args, _, _, _, _, _ = self.fixture(); e.commit(args, self.out, self.m, row)
        html = (self.out / row["html_path"]).read_text(encoding="utf-8")
        self.assertNotIn('src="http', html); self.assertNotIn('href="http', html); self.assertIn("<math", html)
        (self.out / row["asset_paths"][0]).unlink()
        self.assertTrue(any("Missing asset" in error or "image" in error.lower() for error in e.check_report(self.out, row)))

    def test_t19_manual_markdown_render_preserves_text_and_stales_review(self):
        row, args, _, _, _, _, _ = self.fixture(); e.commit(args, self.out, self.m, row)
        markdown = self.out / row["md_path"]
        markdown.write_text(markdown.read_text(encoding="utf-8") + "\n人工修改。\n", encoding="utf-8")
        before = e.filehash(markdown); e.render_row(self.out, self.m, row)
        self.assertEqual(e.filehash(markdown), before)
        self.assertTrue(any("draft_sha256" in error for error in e.check_report(self.out, row)))

    def test_t20_valid_contract_is_candidate_not_human_understanding(self):
        row, args, _, review, _, _, _ = self.fixture(); e.commit(args, self.out, self.m, row)
        self.assertEqual(e.check_report(self.out, row), [])
        self.assertEqual(row["status"], "candidate_ready")
        self.assertEqual(review["human_review_status"], "pending")


if __name__ == "__main__":
    unittest.main()
