from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
import contextlib
import io
import unittest

import delivery
import paper_review as e

class ReadingDelivery(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.work = self.base / "engine"
        self.work.mkdir()
        (self.work / e.META).mkdir()
        (self.work / "assets").mkdir()
        self.target = self.base / "reading"
        self.archive = self.base / "reading.zip"
        self.source = "# Note\n\n![Teaching](assets/teach.png)\n"
        self.row = dict(title="Synthetic", year="2026", paper_id="abcdef123456",
                        status="completed_with_limitations", md_path="old.md", html_path="old.html",
                        report_profile_version=4, generated_md_sha256=e.digest(self.source.encode()))
        (self.work / "old.md").write_text(self.source, encoding="utf-8", newline="")
        (self.work / "old.html").write_text(e.render(self.source, "Synthetic", 4), encoding="utf-8")
        (self.work / "assets" / "teach.png").write_bytes(b"registered raster")
        (self.work / "assets" / "unused.png").write_bytes(b"unrelated")
        (self.work / e.META / "evidence.json").write_bytes(b"keep")
        matcher = patch.object(e, "check_report", return_value=[])
        self.addCleanup(matcher.stop)
        self.check = matcher.start()

    def export(self, archive=None, scratch=None):
        with contextlib.redirect_stdout(io.StringIO()):
            delivery.deliver(e, self.work, [self.row], self.target, archive, scratch)

    def test_exact_reader_tree_and_archive_omit_intermediates(self):
        scratch = delivery.make_scratch(e, self.work)
        (scratch / "preview390.png").write_bytes(b"temporary")
        (scratch / "private-source.svg").write_bytes(b"manual")
        self.export(self.archive, scratch.name)
        paper, = self.target.iterdir()
        expected = {"assets", paper.name + ".md", paper.name + ".html"}
        self.assertEqual({p.name for p in paper.iterdir()}, expected)
        self.assertEqual({p.name for p in (paper / "assets").iterdir()}, {"teach.png"})
        self.assertEqual((paper / (paper.name + ".md")).read_text(), self.source)
        with ZipFile(self.archive) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {paper.name + "/" + a for a in
                            (paper.name + ".md", paper.name + ".html", "assets/", "assets/teach.png")})
        self.assertEqual((scratch / "private-source.svg").read_bytes(), b"manual")
        self.assertFalse((scratch / "preview390.png").exists())
        self.assertTrue((self.work / e.META / "evidence.json").is_file())

    def test_same_result_idempotent_different_manual_file_rejected(self):
        self.export()
        self.export()
        paper, = self.target.iterdir()
        edited = paper / (paper.name + ".md")
        edited.write_text("manual", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Protecting"):
            self.export()
        self.assertEqual(edited.read_text(), "manual")

    def test_invalid_qa_or_status_leaves_scratch_and_no_publish(self):
        scratch = delivery.make_scratch(e, self.work)
        preview = scratch / "preview1440.png"
        preview.write_bytes(b"temporary")
        self.check.return_value = ["reader verdict missing"]
        with self.assertRaisesRegex(ValueError, "Cannot deliver invalid"):
            self.export(scratch=scratch.name)
        self.assertFalse(self.target.exists())
        self.assertTrue(preview.is_file())
        self.row["status"] = "candidate_ready"
        with self.assertRaisesRegex(ValueError, "not ready"):
            self.export(scratch=scratch.name)
        self.assertTrue(preview.is_file())

    def test_modified_html_or_nested_destination_blocked(self):
        (self.work / "old.html").write_text("manual", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "offline HTML|HTML differs"):
            self.export()
        with self.assertRaisesRegex(ValueError, "separate"):
            delivery.deliver(e, self.work, [self.row], self.work / "reading")
        self.assertFalse(self.target.exists())

if __name__ == "__main__":
    unittest.main()
