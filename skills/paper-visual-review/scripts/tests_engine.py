"""Offline deterministic regressions. Run: python -m unittest discover -s scripts -p tests_engine.py -v"""
import argparse
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import pymupdf as fitz
import paper_review as e


class EngineTests(unittest.TestCase):
    def setUp(self):
        quiet = patch("paper_review.print", create=True)
        quiet.start()
        self.addCleanup(quiet.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.inputs = self.root / "中文 input"
        self.inputs.mkdir()
        self.out = self.root / "中文 output"
        self.pdf = self.inputs / "same name.pdf"
        self.makepdf(self.pdf)
        self.m = dict(schema=1, papers={}, managed={})

    def makepdf(self, path, text="A scientifically meaningful full page with test evidence. " * 4):
        with fitz.open() as d:
            for i in range(2):
                p = d.new_page()
                p.insert_text((60, 60), text[:170])
                p.draw_rect(fitz.Rect(60, 120, 300, 300), color=(1, 0, 0))
            d.save(path)

    def prep(self, **kwargs):
        # Existing lifecycle fixtures deliberately exercise backwards compatibility.
        profile = kwargs.pop("profile", 1)
        args = argparse.Namespace(input=[str(self.inputs)], config=None, mode=None, recursive=None,
            resume=None, retry_failed=None, force=None, html=None, zip=None, research_context=None,
            dpi=72, concurrency=None, paper=None)
        for k, v in kwargs.items():
            setattr(args, k, v)
        with patch("paper_review.REPORT_PROFILE_VERSION", profile), patch.dict(e.DEFAULTS, {"mode":"standard"}), e.lock(self.out):
            e.prepare(args, self.out, self.m)
        return next(iter(self.m["papers"].values()))

    def draft(self, row):
        args = argparse.Namespace(page=1, bbox=[50, 100, 320, 320], dpi=100,
                                  label="fig01", source_label="Figure 1")
        e.crop(args, self.out, self.m, row)
        rel = row["assets"][0]["asset_path"]
        draft = self.root / "draft.md"
        draft.write_text("# Test report\n\n## Problem\n\nFull paper read.\n\n## Method\n\n![Test](" + rel + ")\n\n*PDF p1, Figure 1.*\n\n## Evidence\n\nA formula $x^2$ and:\n\n$$E=mc^2$$\n", encoding="utf-8")
        ep, qp = self.root / "e.json", self.root / "q.json"
        e.writejson(ep, dict(full_text_reviewed=True, pages_reviewed=[1, 2], claims=[dict(claim="test", pdf_page=1, source_label="section 1", source_type="paper_statement", checked=True)]))
        e.writejson(qp, dict(checks={k: True for k in ["scientific", "figures", "visual_desktop", "visual_narrow"]}, limitations=[]))
        return argparse.Namespace(markdown=str(draft), evidence=str(ep), qa=str(qp), title="Test / title", year="2024", paper_type="theory", finding="A test", relevance=None)

    def published(self):
        row = self.prep()
        args = self.draft(row)
        e.commit(args, self.out, self.m, row)
        return row, args

    def test_batch_dedup_failures_and_recursive_exclusion(self):
        (self.inputs / "alias.pdf").write_bytes(self.pdf.read_bytes())
        (self.inputs / "broken.pdf").write_bytes(b"invalid")
        sub = self.inputs / "sub"
        sub.mkdir()
        self.makepdf(sub / "same name.pdf", "Different paper" * 10)
        row = self.prep()
        self.assertEqual(len(self.m["papers"]), 2)
        self.assertTrue(any(len(r["source_paths"]) == 2 for r in self.m["papers"].values()))
        self.assertEqual(sum(r["status"] == "failed" for r in self.m["papers"].values()), 1)
        self.prep(recursive=True)
        self.assertEqual(len(self.m["papers"]), 3)
        self.assertTrue(all(r["status"] not in e.COMPLETE for r in self.m["papers"].values()))

    def test_full_pipeline_offline_math_and_zip(self):
        row, args = self.published()
        self.assertEqual(e.check_report(self.out, row), [])
        body = (self.out / row["html_path"]).read_text(encoding="utf-8")
        self.assertIn("<math", body)
        self.assertNotIn("cdn", body.lower())
        self.assertIn('href="#section-', body)
        e.package(self.out, self.m, self.out / "delivery.zip")
        with zipfile.ZipFile(self.out / "delivery.zip") as z:
            self.assertFalse(any("cache" in p for p in z.namelist()))
            self.assertFalse(any(p.endswith(".pdf") for p in z.namelist()))
            self.assertNotIn(str(self.inputs), z.read(e.META + "/portable_manifest.json").decode())
            self.assertEqual(len([p for p in z.namelist() if p.startswith("assets/")]), 1)

    def test_manual_markdown_and_missing_html_recovery(self):
        row, args = self.published()
        md = self.out / row["md_path"]
        md.write_text(md.read_text(encoding="utf-8") + "\nManual text.\n", encoding="utf-8")
        manual = e.filehash(md)
        (self.out / row["html_path"]).unlink()
        self.prep()
        self.assertEqual(e.filehash(md), manual)
        self.assertIn("Manual text", (self.out / row["html_path"]).read_text(encoding="utf-8"))
        self.assertEqual(self.m["last_run"]["skipped"], 1)

    def test_missing_crop_recovery_and_hash_mismatch_requeue(self):
        row, args = self.published()
        asset = self.out / row["asset_paths"][0]
        expected = e.filehash(asset)
        asset.unlink()
        self.prep()
        self.assertEqual(e.filehash(asset), expected)
        asset.write_bytes(b"corrupt")
        self.prep()
        self.assertEqual(row["status"], "pending")

    def test_changed_mode_preserves_previous_report(self):
        row, args = self.published()
        previous = row["md_path"]
        previous_hash = e.filehash(self.out / previous)
        self.prep(mode="deep")
        self.assertEqual(row["status"], "pending")
        e.commit(args, self.out, self.m, row)
        self.assertNotEqual(previous, row["md_path"])
        self.assertEqual(e.filehash(self.out / previous), previous_hash)

    def test_cannot_overwrite_unrelated_html(self):
        row, args = self.published()
        path = self.out / row["html_path"]
        path.write_text("manual html", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Protecting"):
            e.render_row(self.out, self.m, row)
        self.assertEqual(path.read_text(), "manual html")

    def test_qa_gating_and_limitations_can_clear(self):
        row = self.prep()
        args = self.draft(row)
        e.writejson(args.qa, dict(checks={}, limitations=[]))
        with self.assertRaisesRegex(ValueError, "Unchecked QA"):
            e.commit(args, self.out, self.m, row)
        e.writejson(args.qa, dict(checks={}, limitations=["Browser unavailable"]))
        e.commit(args, self.out, self.m, row)
        self.assertEqual(row["status"], "completed_with_limitations")
        e.writejson(args.qa, dict(checks={k: True for k in ["scientific", "figures", "visual_desktop", "visual_narrow"]}, limitations=[]))
        e.commit(args, self.out, self.m, row)
        self.assertEqual(row["status"], "completed")

    def test_lock_live_and_interrupted_manifest(self):
        with e.lock(self.out):
            with self.assertRaisesRegex(RuntimeError, "locked"):
                with e.lock(self.out):
                    pass
        self.assertFalse((self.out / e.META / "output.lock").exists())
        row = self.prep()
        row["status"] = "running"
        e.save(self.out, self.m)
        restored = e.manifest(self.out)
        self.assertEqual(restored["papers"][row["paper_id"]]["status"], "interrupted")

    def test_interrupted_publication_journal(self):
        self.prep()
        e.atomic(self.out / "partial.md", "planned")
        self.m["pending_writes"] = {"partial.md": e.digest(b"planned"), "unrelated.md": e.digest(b"different")}
        e.atomic(self.out / "unrelated.md", "manual")
        e.save(self.out, self.m)
        restored = e.manifest(self.out)
        self.assertEqual(restored["managed"]["partial.md"], e.digest(b"planned"))
        self.assertNotIn("unrelated.md", restored["managed"])

    def test_provenance_and_full_page_crop_rejection(self):
        row = self.prep()
        with self.assertRaisesRegex(ValueError, "Full-page"):
            e.crop_bytes(row, 1, [0, 0, 595, 842], 100)
        args = self.draft(row)
        src = Path(args.markdown).read_text(encoding="utf-8").replace(row["assets"][0]["asset_path"], "https://example.com/x.png")
        Path(args.markdown).write_text(src, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "shared assets"):
            e.commit(args, self.out, self.m, row)

    def test_config_boolean_and_targeted_force(self):
        config = self.root / "config.json"
        e.writejson(config, dict(resume="false"))
        with self.assertRaisesRegex(ValueError, "boolean"):
            self.prep(config=str(config))
        with self.assertRaisesRegex(ValueError, "requires --paper"):
            self.prep(force=True)
        row = self.prep()
        self.prep(force=True, paper=row["paper_id"])

    def test_html_escaped_and_math_preserves_code(self):
        rendered = e.render("# Title\n\n<script>alert(1)</script>\n\n`$x$` and $y^2$\n")
        self.assertNotIn("<script>", rendered)
        self.assertIn("<code>$x$</code>", rendered)
        self.assertIn("<math", rendered)

    def test_context_and_parser_cache_fingerprints(self):
        context = self.root / "context.txt"
        context.write_text("First research direction", encoding="utf-8")
        row = self.prep(research_context=str(context))
        first_report, first_parser = row["config_fingerprint"], row["parser_fingerprint"]
        self.prep(research_context=str(context))
        self.assertTrue(row["cache_hit"])
        context.write_text("Changed research direction", encoding="utf-8")
        self.prep(research_context=str(context))
        self.assertNotEqual(first_report, row["config_fingerprint"])
        self.assertEqual(first_parser, row["parser_fingerprint"])
        self.prep(research_context=str(context), dpi=90)
        self.assertNotEqual(first_parser, row["parser_fingerprint"])
        self.assertFalse(row["cache_hit"])

    def test_encrypted_and_scanned_inputs(self):
        encrypted = self.inputs / "encrypted.pdf"
        with fitz.open(self.pdf) as d:
            d.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
        scanned = self.inputs / "scan.pdf"
        self.makepdf(scanned, "")
        self.prep()
        failed = [r for r in self.m["papers"].values() if r["status"] == "failed"]
        self.assertEqual(len(failed), 1)
        self.assertIn("Encrypted", failed[0]["error"])
        self.assertTrue(any(r.get("extraction_limitations") for r in self.m["papers"].values()))

    def test_same_name_different_content_and_output_exclusion(self):
        folder = self.inputs / "different"
        folder.mkdir()
        self.makepdf(folder / self.pdf.name, "Different content with the same basename " * 5)
        self.out = self.inputs / "results"
        self.out.mkdir()
        self.makepdf(self.out / "should-not-read.pdf", "Excluded output")
        self.prep(recursive=True)
        self.assertEqual(len(self.m["papers"]), 2)
        self.assertEqual(len({r["paper_id"] for r in self.m["papers"].values()}), 2)

    def test_all_pages_must_be_reviewed(self):
        row = self.prep()
        args = self.draft(row)
        evidence = e.readjson(args.evidence)
        evidence["pages_reviewed"] = [1]
        e.writejson(args.evidence, evidence)
        with self.assertRaisesRegex(ValueError, "all physical pages"):
            e.commit(args, self.out, self.m, row)

    def test_split_layout_groups_source_with_image(self):
        for heading, kind in [("05 核心机制", "mechanism"), ("03 方法对比", "comparison")]:
            body = e.render(f"# Test\n\n## {heading}\n\n**核心结论：** 解释摘要。\n\n![图](assets/a.png)\n\n*来源：PDF 第 1 页 Figure 1。*\n\n### 如何工作\n\n详细机制解释。\n")
            self.assertIn(f'class="layout-{kind} layout-split"', body)
            visual = body.split('<div class="visual">', 1)[1].split('</div>', 1)[0]
            explanation = body.split('<div class="explanation">', 1)[1].split('</div>', 1)[0]
            self.assertIn('<img ', visual)
            self.assertIn('来源：PDF', visual)
            self.assertNotIn('详细机制解释', visual)
            self.assertLess(body.index('class="core-conclusion"'), body.index('<div class="visual">'))
            self.assertIn('详细机制解释', explanation)
            self.assertNotIn('<img ', explanation)
        plain = e.render("# Test\n\n## 核心机制\n\n没有图时保持正文单列。\n")
        self.assertIn('class="layout-mechanism"', plain)
        self.assertNotIn('class="visual"', plain)

    def test_output_only_resume_preserves_mixed_paper_configs(self):
        context = self.root / "private background.txt"
        context.write_text("Private research direction", encoding="utf-8")
        self.makepdf(self.inputs / "another.pdf", "A different second paper with sufficient source text. " * 4)
        first = self.prep(mode="quick", research_context=str(context), dpi=90)
        second = next(r for r in self.m["papers"].values() if r is not first)
        e.commit(self.draft(first), self.out, self.m, first)
        config = self.root / "second.json"
        e.writejson(config, dict(mode="standard", research_context=None, html=False, dpi=72))
        self.prep(config=str(config), paper=second["paper_id"], dpi=None)
        e.commit(self.draft(second), self.out, self.m, second)
        before = {pid: r["config_fingerprint"] for pid, r in self.m["papers"].items()}
        self.prep(input=None, dpi=None)
        self.assertEqual(self.m["last_run"]["skipped"], 2)
        self.assertEqual(before, {pid: r["config_fingerprint"] for pid, r in self.m["papers"].items()})
        self.assertEqual(first["mode"], "quick")
        self.assertEqual(first["prepare_config"]["dpi"], 90)
        self.assertEqual(second["mode"], "standard")
        self.assertFalse(second["html_enabled"])
        self.assertIsNone(second["html_path"])
        e.package(self.out, self.m, self.out / "portable.zip")
        with zipfile.ZipFile(self.out / "portable.zip") as archive:
            portable = archive.read(e.META + "/portable_manifest.json").decode("utf-8")
            self.assertNotIn("private background", portable)
            self.assertNotIn("prepare_config", portable)
        # Legacy manifests had only the context hash, not the local config path.
        first.pop("prepare_config")
        self.prep(input=None, dpi=None)
        self.assertEqual(self.m["last_run"]["skipped"], 2)
        self.assertEqual(first["config_fingerprint"], before[first["paper_id"]])

    def test_unreadable_source_does_not_abort_other_inputs(self):
        blocked = self.inputs / "unreadable.pdf"
        self.makepdf(blocked, "An unreadable file test fixture. " * 5)
        original = e.filehash
        def guarded(path):
            if Path(path) == blocked.resolve():
                raise PermissionError("simulated source read denied")
            return original(path)
        with patch("paper_review.filehash", side_effect=guarded):
            self.prep()
        self.assertEqual(len(self.m["papers"]), 1)
        self.assertEqual(self.m["last_run"]["prepared"], 1)
        self.assertEqual(self.m["last_run"]["failed"], 1)
        error = self.m["last_run"]["discovery_errors"][0]
        self.assertEqual(error["stage"], "fingerprint")
        self.assertEqual(error["path"], str(blocked.resolve()))

    def test_corrupted_cache_metadata_regenerates_from_source(self):
        row = self.prep()
        cache = self.out / row["cache_path"]
        for corrupted in ["{broken json", '{"files":null}', '{"files":{}}']:
            (cache / "complete.json").write_text(corrupted, encoding="utf-8")
            self.prep()
            self.assertEqual(row["status"], "pending")
            self.assertFalse(row["cache_hit"])
            self.assertIn("pages.json", e.readjson(cache / "complete.json")["files"])
            self.assertEqual(e.readjson(cache / "pages.json")["page_count"], 2)

    def test_fail_cli_preserves_reports_and_retry_policy(self):
        row, _ = self.published()
        pid, mdrel = row["paper_id"], row["md_path"]
        previous_hash = e.filehash(self.out / mdrel)
        with patch("sys.argv", ["paper_review.py", "fail", "--output", str(self.out), "--paper", pid,
                                "--stage", "review", "--message", "Supplementary evidence unavailable"]):
            self.assertEqual(e.cli(), 0)
        self.m = e.manifest(self.out)
        row = self.m["papers"][pid]
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["stage"], "review")
        self.assertIn("Supplementary", row["error"])
        self.assertEqual(e.filehash(self.out / mdrel), previous_hash)
        self.prep(retry_failed=False)
        self.assertEqual(row["status"], "failed")
        self.assertEqual(self.m["last_run"]["skipped"], 1)
        self.prep(retry_failed=True)
        self.assertEqual(row["status"], "pending")
        self.assertEqual(e.filehash(self.out / mdrel), previous_hash)

    def v2_source(self, mode="standard", mechanisms=1):
        if mode == "quick":
            titles = ["问题与价值"] + [f"核心方法与原理｜主题{i+1}解释" for i in range(mechanisms)] + ["实验设计与结果", "创新点与已有工作的关系", "不足与科研启发"]
        else:
            titles = ["论文概览与核心发现", "研究问题与价值", "已有方法与研究缺口", "整体方法架构"] + [f"核心机制｜主题{i+1}解释" for i in range(mechanisms)] + ["实验设计", "实验结果与证据", "创新点与不足", "科研启发"]
        paragraph = "该段是内容结构单元测试的人工合成说明，用于检查解释段落是否存在足够展开的文字，不代表真实科研结论或论文证据。"
        units = []
        for i, title in enumerate(titles, 1):
            units.append(f"## {i:02d} {title}\n\n**核心结论：** 这是合成结构测试。\n\n- 信息要点一\n- 信息要点二\n\n### 直觉与研究问题\n\n{paragraph}\n\n### 机制与证据边界\n\n{paragraph}\n")
        return "# V2 synthetic report\n\n" + "\n".join(units)

    def test_v2_variable_mechanism_units_and_theory_aliases(self):
        for mode in ["standard", "deep", "quick"]:
            for count in [1, 3]:
                source = self.v2_source(mode, count)
                self.assertEqual(e.profile_content(source, mode)[0], [])
                self.assertTrue(e.profile_content(source, mode)[1])  # Soft length is advisory.
        for topic in ["核心论证", "模型假设", "分类框架"]:
            self.assertEqual(e.profile_content(self.v2_source().replace("核心机制｜", topic + "｜"), "standard")[0], [])

    def test_v2_rejects_missing_roles_numbering_and_thin_explanations(self):
        source = self.v2_source()
        missing = source.replace("## 04 整体方法架构", "## 04 不支持的章节")
        self.assertTrue(any("ordered roles" in x for x in e.profile_content(missing, "standard")[0]))
        self.assertTrue(any("sequential" in x for x in e.profile_content(source.replace("## 03", "## 08"), "standard")[0]))
        thin = source.replace("### 机制与证据边界", "**机制与证据边界**")
        self.assertTrue(any("expanded" in x for x in e.profile_content(thin, "standard")[0]))
        thin = "# thin\n" + "\n".join(f"## {i:02d} {h}\n\n**核心结论：** 结论\n\n- 一\n- 二\n\n### 直觉\n\n短文。\n\n### 机制\n\n短文。" for i, h in enumerate(["论文概览与核心发现", "研究问题与价值", "已有方法与研究缺口", "整体方法架构", "核心机制｜主题解释", "实验设计", "实验结果与证据", "创新点与不足", "科研启发"], 1))
        self.assertTrue(any("too thin" in x for x in e.profile_content(thin, "standard")[0]))

    def test_v2_commit_requires_content_review_and_stores_warnings(self):
        row = self.prep(profile=2)
        self.assertEqual(row["report_profile_version"], 2)
        args = self.draft(row)
        Path(args.markdown).write_text(self.v2_source(mechanisms=3), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "content_review"):
            e.commit(args, self.out, self.m, row)
        qa = e.readjson(args.qa)
        qa["content_review"] = dict.fromkeys(e.CONTENT_CHECKS, True)
        e.writejson(args.qa, qa)
        e.commit(args, self.out, self.m, row)
        self.assertEqual(row["status"], "completed")
        self.assertTrue(row["content_warnings"])
        self.assertEqual(e.check_report(self.out, row), [])

    def test_parser_cache_reused_across_profile_and_mode_changes(self):
        row = self.prep(profile=2)
        original = row["cache_path"]
        self.prep(profile=2, mode="deep")
        self.assertTrue(row["cache_hit"])
        self.assertEqual(row["cache_path"], original)
        self.assertNotIn("engine", row["parser_config"])
        self.assertEqual(row["parser_config"]["parser_schema"], e.PARSER_VERSION)

    def test_legacy_parser_cache_migrates_without_page_render(self):
        row = self.prep()
        legacy = e.fingerprint(dict(backend="pymupdf", version=fitz.VersionBind, dpi=72, sort=True, engine="1.0.0"))
        old_rel = f"{e.META}/cache/{row['full_sha256']}/{legacy[:16]}"
        (self.out / row["cache_path"]).rename(self.out / old_rel)
        row["cache_path"] = old_rel
        with patch.object(fitz.Page, "get_pixmap", side_effect=AssertionError("Unexpected PDF reparse")):
            self.prep(profile=2, force=True, paper=row["paper_id"])
        self.assertTrue(row["cache_hit"])
        self.assertEqual(row["cache_path"], old_rel)
        self.assertEqual(row["report_profile_version"], 2)

    def test_canonical_layout_and_offline_image_zoom(self):
        body = e.render("# T\n\n## 05 核心论证｜定理的适用条件\n\n**核心结论：** 解释。\n\n![图](assets/sample.png)\n\n*来源：PDF 第 1 页。*\n\n### 推导\n\n展开解释。\n")
        self.assertIn('class="layout-mechanism layout-split"', body)
        self.assertIn('class="core-conclusion"', body)
        self.assertIn('class="explanation-title"', body)
        self.assertIn('class="figure-zoom" href="assets/sample.png" target="_blank" rel="noopener"', body)
        self.assertNotIn("<script", body)

    def test_navigation_contains_only_units_with_unique_heading_ids(self):
        source = "# Report title\n\n" + "\n".join(
            f"## {unit:02d} Unit {unit}\n\n" + "\n".join(f"### Explanation {unit}.{sub}\n\nParagraph.\n" for sub in range(1, 5))
            for unit in range(1, 10))
        rendered = e.render(source)
        navigation = rendered.split('<nav aria-label="目录">', 1)[1].split('</nav>', 1)[0]
        heading_ids = re.findall(r'<h[1-6]\b[^>]*\bid="([^"]+)"', rendered)
        links = re.findall(r'href="#([^"]+)"', navigation)
        self.assertEqual(len(heading_ids), 46)
        self.assertEqual(len(set(heading_ids)), len(heading_ids))
        self.assertEqual(len(links), 9)
        self.assertNotIn("Report title", navigation)
        self.assertNotIn("Explanation", navigation)
        self.assertTrue(all(anchor in heading_ids for anchor in links))
        self.assertEqual(links, re.findall(r'<h2\b[^>]*\bid="([^"]+)"', rendered))

    def test_supplement_page_hash_provenance_and_missing_asset_requeue(self):
        row = self.prep()
        args = self.draft(row)
        supplement = self.root / "private supplement.pdf"
        with fitz.open() as document:
            for number in range(16):
                page = document.new_page()
                page.insert_text((50, 50), f"Supplement physical page {number+1}")
                page.draw_rect(fitz.Rect(50, 100, 300, 300), color=(0, 0, 1))
            document.save(supplement)
        sha = e.filehash(supplement)
        with fitz.open(supplement) as document:
            crop = document[12].get_pixmap(clip=fitz.Rect(40, 90, 320, 320), dpi=100).tobytes("png")
        rel = f"assets/{row['paper_id']}__supp-S6__p013.png"
        e.atomic(self.out / rel, crop)
        source = Path(args.markdown)
        source.write_text(source.read_text(encoding="utf-8") + f"\n![Supplement Figure S6]({rel})\n\n*来源：补充材料物理第13页，Figure S6。*\n", encoding="utf-8")
        evidence = e.readjson(args.evidence)
        evidence["supplementary_documents"] = [dict(document_id="supplement", sha256=sha, page_count=16, path=str(supplement))]
        evidence["assets"] = [dict(paper_id=row["paper_id"], asset_path=rel, kind="cropped", source_document="supplement", source_sha256="0"*64,
                                   pdf_page=13, source_label="Figure S6", bbox=[40,90,320,320], sha256=e.digest(crop))]
        e.writejson(args.evidence, evidence)
        with self.assertRaisesRegex(ValueError, "document hash mismatch"):
            e.commit(args, self.out, self.m, row)
        evidence["assets"][0]["source_sha256"] = sha
        evidence["assets"][0]["pdf_page"] = 17
        e.writejson(args.evidence, evidence)
        with self.assertRaisesRegex(ValueError, "physical PDF page"):
            e.commit(args, self.out, self.m, row)
        evidence["assets"][0]["pdf_page"] = 13
        evidence["claims"].append(dict(claim="Synthetic supplement S6 fixture", pdf_page=13, source_document="supplement", source_sha256=sha,
                                       source_label="Figure S6", source_type="paper_statement", checked=True))
        e.writejson(args.evidence, evidence)
        e.commit(args, self.out, self.m, row)
        self.assertEqual(e.check_report(self.out, row), [])
        saved = e.readjson(self.out / row["evidence_path"])
        self.assertEqual(saved["supplementary_documents"], [dict(document_id="supplement", sha256=sha, page_count=16)])
        e.package(self.out, self.m, self.out / "supplement-portable.zip")
        with zipfile.ZipFile(self.out / "supplement-portable.zip") as archive:
            portable_evidence = archive.read(row["evidence_path"]).decode("utf-8")
            self.assertNotIn("private supplement", portable_evidence)
            self.assertIn(sha, portable_evidence)
        (self.out / rel).unlink()
        with patch("paper_review.crop_bytes", side_effect=AssertionError("Cannot crop a supplement from main PDF")):
            e.recover_assets(self.out, row)
            self.prep()
        self.assertFalse((self.out / rel).exists())
        self.assertEqual(row["status"], "pending")


if __name__ == "__main__":
    unittest.main()
