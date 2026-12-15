# V4 candidate change record

Status: implementation candidate; human reading acceptance pending. This directory was built from `fixtures/V3-skill.zip` and does not replace the installed Skill.

## Content and workflow

- Added `references/v4/` with the mandatory index, four protocols, six full teaching examples, real PNG references, legacy comparison material, and visual contact sheet.
- Rewrote `SKILL.md` so each chapter must load the mapped example text and actually observe the relevant PNG before drafting or reviewing.
- Added recursive concept dependencies, concrete initial/operation/intermediate/output/why fields, chapter-by-chapter author/reviewer passes, and application questions.
- Updated the report/read templates, visual plan example, analysis/domain/quality/batch guides, agent description, and V3 references 03–09. V4 rules take priority while the approved V3 product decisions remain.

## Engine and QA

- Added `scripts/v4.py` for schema-4 teaching plans and reviews, source/job/mode binding, draft/plan/asset hashes, visual-role checks, exact evidence quotes, reader questions, revision history, and human-review state.
- Updated `scripts/v3.py` and `scripts/paper_review.py` for profile isolation, shared parser caches, V4 CLI commands, stale-review handling, and same-agent `candidate_ready` gating.
- Kept profile-3 reports, batch processing, cache reuse, resume, shared assets, Markdown, offline HTML, packaging, source provenance, and legacy rendering compatible.
- Added `scripts/tests_v4.py` with T01–T20 negative and binding tests.
- Updated `examples/minimal_demo.py` to exercise the real V4 plan → asset → teaching plan → bound review → commit path. A same-agent demo deliberately stops at `candidate_ready`.

## Test evidence

- Baseline extracted V3: 53 tests passed.
- Final candidate discovery: 73 tests passed in 50.409 s (29 engine + 24 V3 + 20 V4).
- V4 synthetic demo: first run correctly blocked a visual/teaching-plan mismatch; corrected run passed and stopped at `candidate_ready`.
- Real local Virgo/BFF sample HTML: checked in Chromium at desktop and 390 px narrow widths, with no missing images, remote dependencies, or horizontal overflow.

Logs and real sample outputs are intentionally outside the installable Skill ZIP.
