"""V4 teaching-plan and reader-review bindings. No model or network calls."""
import json
import re
from pathlib import Path

import v3
import teaching_density


EFFECTIVE_ROLES = {"object_structure", "state_transition", "numerical_plot", "spatial_comparison"}
VISUAL_ROLES = EFFECTIVE_ROLES | {"annotated_source", "navigation", "decorative"}
APPLIED_QUESTION_TYPES = {"process", "why", "transfer", "calculation", "prediction", "figure_reasoning"}
STRICT_TEACHING = "obstacle_blind_v1"
SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")


def content_resources(root):
    """Hash every authoring input used by profile 4, including viewed examples."""
    paths = {root / "SKILL.md", root / "assets/report_template.md", root / "agents/openai.yaml"}
    for folder in (root / "references", root / "assets/v3", root / "assets/v4"):
        if folder.is_dir():
            paths.update(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in {".md", ".json", ".png", ".gif", ".yaml"})
    paths = {p for p in paths if p.is_file()}
    return {p.relative_to(root).as_posix(): __import__("hashlib").sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def text_sha(engine, source):
    return engine.digest(source.encode("utf-8"))


def file_sha(engine, path):
    return engine.filehash(path)


def _safe_id(value):
    return isinstance(value, str) and SAFE_ID.fullmatch(value)


def _required(items):
    return [item for item in items if item.get("required", True)]


def teaching_plan_errors(plan, row, source=None):
    errors = []
    required = row.get("required_teaching_contract")
    if required is not None and plan.get("teaching_contract") != required:
        errors.append("Teaching contract required for this job: " + str(required))
    if plan.get("teaching_contract") not in (None, STRICT_TEACHING):
        errors.append("Unknown teaching contract")
    if plan.get("schema_version") != 4 or plan.get("example_only"):
        errors.append("V4 teaching plan schema required; example cannot be submitted")
    for field, expected in (("paper_id", row.get("paper_id")), ("job_id", row.get("job_id")), ("mode", row.get("mode")), ("source_sha256", row.get("full_sha256"))):
        if plan.get(field) != expected:
            errors.append("Teaching plan binding mismatch: " + field)
    concepts, units, visuals = plan.get("concepts"), plan.get("units"), plan.get("visual_extensions")
    if not all(isinstance(value, list) and all(isinstance(item, dict) for item in value) for value in (concepts, units, visuals)):
        return errors + ["Teaching plan requires object lists: concepts, units, visual_extensions"]
    if row.get("mode") in {"read", "derive"} and (not concepts or not units):
        errors.append("V4 read/derive requires concepts and teaching units")
    lookup = {}
    for group, items in (("concept", concepts), ("unit", units), ("visual", visuals)):
        for item in items:
            ident = item.get("id")
            if not _safe_id(ident) or ident in lookup:
                errors.append("Teaching plan IDs must be unique safe identifiers")
            else:
                lookup[ident] = (group, item)
    concept_ids = {item.get("id") for item in concepts}
    visual_ids = {item.get("id") for item in visuals}
    for item in concepts:
        ident = item.get("id", "?")
        if item.get("required", True) and not all(item.get(field) for field in ("term", "level", "definition_location", "source_locator")):
            errors.append("Required concept needs term/level/definition_location/source_locator: " + ident)
        for dep in item.get("depends_on", []):
            if dep not in concept_ids:
                errors.append("Unknown concept dependency: " + str(dep))
    visiting, done = set(), set()
    by_id = {item.get("id"): item for item in concepts}

    def visit(ident):
        if ident in visiting:
            errors.append("Concept dependency cycle: " + str(ident))
            return
        if ident in done or ident not in by_id:
            return
        visiting.add(ident)
        for dep in by_id[ident].get("depends_on", []):
            visit(dep)
        visiting.remove(ident)
        done.add(ident)

    for ident in concept_ids:
        visit(ident)
    for unit in units:
        ident = unit.get("id", "?")
        if unit.get("required", True):
            for field in ("location", "source_locator", "reference_practice", "reader_question", "initial_state", "output", "why"):
                if not unit.get(field):
                    errors.append(f"Required teaching unit needs {field}: {ident}")
            if not unit.get("reference_ids"):
                errors.append("Teaching unit must select a strong-reference example: " + ident)
            if not unit.get("operations") or not unit.get("intermediate_states"):
                errors.append("Teaching unit needs operations and intermediate states: " + ident)
            qtypes = set(unit.get("required_question_types", []))
            if not qtypes or not qtypes <= APPLIED_QUESTION_TYPES:
                errors.append("Teaching unit needs applied question types: " + ident)
        for concept_id in unit.get("concept_ids", []):
            if concept_id not in concept_ids:
                errors.append("Unknown unit concept: " + str(concept_id))
        for visual_id in unit.get("visual_ids", []):
            if visual_id not in visual_ids:
                errors.append("Unknown unit visual: " + str(visual_id))
        linked = [item for item in visuals if item.get("id") in unit.get("visual_ids", [])]
        if unit.get("required", True) and not any(item.get("visual_role") in EFFECTIVE_ROLES for item in linked):
            errors.append("Core teaching unit needs an effective teaching visual: " + ident)
    for visual in visuals:
        ident = visual.get("id", "?")
        if visual.get("visual_role") not in VISUAL_ROLES:
            errors.append("Invalid visual_role: " + ident)
        if not all(visual.get(field) for field in ("question_answered", "observable_content", "basis", "status")):
            errors.append("Teaching visual needs question/observable_content/basis/status: " + ident)
    if plan.get("teaching_contract") == STRICT_TEACHING:
        for unit in _required(units):
            ident = unit.get("id", "?")
            obstacles, panels = unit.get("obstacles"), unit.get("evidence_panels")
            linked = set(unit.get("visual_ids", []))
            if not isinstance(obstacles, list) or not obstacles:
                errors.append("Required unit needs understanding obstacles: " + ident)
                obstacles = []
            if not isinstance(panels, list):
                errors.append("Required unit needs evidence_panels list: " + ident)
                panels = []
            for item in obstacles:
                if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip() for k in ("question", "resolution_anchor")):
                    errors.append("Obstacle needs question and resolution anchor: " + ident)
                    continue
                ids = item.get("visual_ids", [])
                if (not isinstance(ids, list) or any(not _safe_id(i) or i not in linked for i in ids)
                        or (not ids and not str(item.get("text_only_reason") or "").strip())):
                    errors.append("Obstacle needs linked visual or text-only rationale: " + ident)
                if source is not None and item["resolution_anchor"] not in source:
                    errors.append("Obstacle resolution anchor absent: " + ident)
            for item in panels:
                fields = ("panel", "source_locator", "evidence_visual_id", "read_anchor", "limit_anchor")
                if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip() for k in fields):
                    errors.append("Evidence panel needs identity, original visual, reading and limits: " + ident)
                    continue
                if not _safe_id(item["evidence_visual_id"]):
                    errors.append("Invalid evidence panel original visual ID: " + ident)
                if item["read_anchor"] == item["limit_anchor"] or (source is not None and any(item[k] not in source for k in ("read_anchor", "limit_anchor"))):
                    errors.append("Evidence panel needs distinct reading and limits in draft: " + ident)
    if source is not None:
        titles = [title for title, _ in v3.units(source)]
        for concept in _required(concepts):
            if concept.get("definition_location") not in source:
                errors.append("Concept definition_location not found in draft: " + concept.get("id", "?"))
        for unit in _required(units):
            if not any(unit.get("location") in title for title in titles):
                errors.append("Teaching unit location not found in draft: " + unit.get("id", "?"))
    return errors


def _visual_assets(engine, out, row, plan, visual_plan):
    registry = {asset.get("plan_id"): asset for asset in row.get("assets", [])}
    planned = {item.get("id"): item for item in visual_plan.get("visuals", [])}
    result, errors = {}, []
    for visual in _required(plan.get("visual_extensions", [])):
        ident = visual.get("id")
        old = planned.get(ident)
        asset = registry.get(ident)
        if not old or not asset:
            errors.append("Required V4 visual missing from visual plan/registry: " + str(ident))
            continue
        for field in ("visual_role", "question_answered", "observable_content"):
            if old.get(field) != visual.get(field):
                errors.append(f"Visual plan extension mismatch {field}: {ident}")
        rel = old.get("asset_path")
        if old.get("status") != "verified" or rel != asset.get("asset_path"):
            errors.append("Required V4 visual is not verified: " + str(ident))
            continue
        path = engine.inside(out, rel)
        if not path.is_file() or engine.filehash(path) != asset.get("sha256"):
            errors.append("V4 visual file/hash mismatch: " + str(ident))
            continue
        result[ident] = asset
    return result, errors


def obstacle_visual_adjacent(source, anchor, asset_path):
    """Require an actual inline image within two blocks/850 characters, without crossing a heading."""
    if not all(isinstance(v, str) and v for v in (source, anchor, asset_path)):
        return False
    clean = re.sub(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?^ {0,3}\1[ \t]*(?:\n|$)", "\n\n", source)
    sections = re.split(r"(?m)^ {0,3}#{1,6}[ \t]+.*$|^ {0,3}(?:=+|-{2,})[ \t]*$", clean)
    image = re.compile(r'(?<!\\)!\[[^\]\n]*\]\(\s*(?:<'
                       + re.escape(asset_path) + r'>|' + re.escape(asset_path)
                       + r')(?:[ \t]+"[^"\n]*")?\s*\)')
    for section in sections:
        blocks = re.split(r"\n[ \t]*\n", section)
        for i, block in enumerate(blocks):
            if anchor not in block:
                continue
            for j in range(max(0, i - 2), min(len(blocks), i + 3)):
                start, end = sorted((i, j))
                local = "\n\n".join(blocks[start:end + 1])
                for a in re.finditer(re.escape(anchor), local):
                    for m in image.finditer(local):
                        gap = max(0, a.start() - m.end(), m.start() - a.end())
                        if gap <= 850:
                            return True
    return False


def review_errors(engine, review, row, source, plan, plan_sha, visual_plan, visual_plan_sha, out):
    errors = []
    if review.get("schema_version") != 4 or review.get("example_only"):
        errors.append("V4 teaching review schema required; V3/example QA cannot publish V4")
    for field, expected in (("paper_id", row.get("paper_id")), ("job_id", row.get("job_id"))):
        if review.get(field) != expected:
            errors.append("Teaching review binding mismatch: " + field)
    for field, expected in (("draft_sha256", text_sha(engine, source)), ("teaching_plan_sha256", plan_sha), ("visual_plan_sha256", visual_plan_sha)):
        if review.get(field) != expected:
            errors.append("Teaching review is stale: " + field)
    errors += teaching_plan_errors(plan, row, source)
    assets, asset_errors = _visual_assets(engine, out, row, plan, visual_plan)
    errors += asset_errors
    strict = plan.get("teaching_contract") == STRICT_TEACHING
    if strict:
        registry = {a.get("plan_id"): a for a in row.get("assets", [])}
        planned = {v.get("id"): v for v in visual_plan.get("visuals", [])}
        for unit in _required(plan.get("units", [])):
            if row.get("required_teaching_contract") == STRICT_TEACHING:
                obstacles = unit.get("obstacles")
                for obstacle in obstacles if isinstance(obstacles, list) else []:
                    if not isinstance(obstacle, dict) or not isinstance(obstacle.get("visual_ids"), list):
                        continue
                    for visual_id in obstacle["visual_ids"]:
                        asset = assets.get(visual_id, {}) if _safe_id(visual_id) else {}
                        if not obstacle_visual_adjacent(source, obstacle.get("resolution_anchor"), asset.get("asset_path")):
                            errors.append(f"Obstacle visual must be verified and adjacent in the same subsection: {unit.get('id')} / {visual_id}")
            panels = unit.get("evidence_panels")
            for panel in panels if isinstance(panels, list) else []:
                if not isinstance(panel, dict):
                    continue
                ident = panel.get("evidence_visual_id")
                asset = registry.get(ident, {}) if _safe_id(ident) else {}
                planned_asset = planned.get(ident, {}) if _safe_id(ident) else {}
                rel = asset.get("asset_path")
                if (asset.get("kind") not in {"cropped", "original"}
                        or not rel or Path(rel).suffix.lower() not in {".png", ".jpg", ".jpeg"}
                        or rel not in source or planned_asset.get("status") != "verified"
                        or planned_asset.get("asset_path") != rel
                        or not engine.inside(out, rel).is_file()
                        or engine.filehash(engine.inside(out, rel)) != asset.get("sha256")):
                    errors.append("Evidence panel needs original local raster in draft: " + str(panel.get("panel")))
                else:
                    assets[ident] = asset
    density_version = row.get("required_teaching_density")
    if density_version is not None and density_version not in teaching_density.SUPPORTED_VERSIONS:
        errors.append("Unsupported teaching density gate: "+str(density_version))
    if density_version in teaching_density.SUPPORTED_VERSIONS:
        density_assets = {}
        registry = {a.get("plan_id"): a for a in row.get("assets", [])}
        for spec in visual_plan.get("visuals", []):
            ident = spec.get("id")
            asset = registry.get(ident, {})
            path = asset.get("asset_path")
            if (not path or spec.get("asset_path") != path or spec.get("status") != "verified"
                    or not re.fullmatch(r"assets/[^/\\?#]+\.(png|jpe?g)", path, re.I)):
                continue
            local = engine.inside(out, path)
            if not local.is_file() or engine.filehash(local) != asset.get("sha256"):
                continue
            kind = asset.get("kind")
            if kind in {"original", "cropped"} and spec.get("subtype") in {"original_figure", "original_table", "original_formula", "original_algorithm", "source_detail"}:
                density_assets[path] = dict(family="source", sha256=asset["sha256"])
            elif kind == "explanatory" and spec.get("visual_role") in teaching_density.TYPES and ident in assets:
                record = dict(family="teaching", sha256=asset["sha256"])
                if density_version == teaching_density.VERSION:
                    try:
                        record["raster_content_sha256"] = teaching_density.raster_content_digest(local)
                    except (OSError, ValueError, SyntaxError, OverflowError) as exc:
                        errors.append("Teaching raster failed pixel validation: "+path+" ("+type(exc).__name__+")")
                        continue
                density_assets[path] = record
        lack = review.get("source_shortfall")
        approved_shortfall = False
        if lack is not None:
            prov = review.get("review_provenance") or {}
            inventory = lack.get("evidence") if isinstance(lack, dict) else None
            approved_shortfall = bool(
                isinstance(inventory, list) and inventory
                and isinstance(lack.get("reason"), str) and len(lack["reason"].strip()) >= 40
                and lack.get("independent_audit") is True
                and review.get("reviewer_mode") == "independent_agent"
                and review.get("independent_review_passed") is True
                and prov.get("blind_to_author_assessment") is True
                and all(isinstance(e, dict) and type(e.get("page")) is int and e["page"] >= 1
                        and isinstance(e.get("anchor"), str) and len(e["anchor"].strip()) >= 8
                        and source.count(e["anchor"]) == 1 for e in inventory)
            )
            if not approved_shortfall:
                errors.append("Source density exception needs independently verified page-by-page evidence inventory")
        errors += teaching_density.report(source, density_assets, approved_shortfall, version=density_version)["errors"]
    asset_map = review.get("asset_sha256")
    if not isinstance(asset_map, dict):
        errors.append("Teaching review requires asset_sha256 map")
        asset_map = {}
    for asset in assets.values():
        if asset_map.get(asset["asset_path"]) != asset["sha256"]:
            errors.append("Teaching review asset binding mismatch: " + asset["asset_path"])
    mode = review.get("reviewer_mode")
    if mode not in {"independent_agent", "same_agent_self_check", "not_performed"}:
        errors.append("Invalid reviewer_mode")
    if mode == "independent_agent" and not all(review.get("review_provenance", {}).get(k) for k in ("reviewer_id", "reviewed_at")):
        errors.append("Independent review needs reviewer provenance")
    if strict and mode == "independent_agent":
        provenance = review.get("review_provenance") or {}
        author, reviewer = provenance.get("author_id"), provenance.get("reviewer_id")
        if (not isinstance(author, str) or not author.strip() or not isinstance(reviewer, str)
                or author.strip().casefold() == reviewer.strip().casefold()
                or provenance.get("blind_to_author_assessment") is not True):
            errors.append("Independent teaching review needs distinct author/reviewer and blind assessment")
    if mode != "independent_agent" and review.get("independent_review_passed") is True:
        errors.append("Contradictory independent-review metadata")
    if mode == "not_performed" and review.get("teaching_reviewed") is True:
        errors.append("Review not performed cannot be teaching_reviewed")
    if mode == "not_performed" or review.get("teaching_reviewed") is not True:
        errors.append("V4 teaching review was not actually performed")
    unit_reviews = {item.get("unit_id"): item for item in review.get("unit_reviews", []) if isinstance(item, dict)}
    for unit in _required(plan.get("units", [])):
        ident = unit.get("id")
        record = unit_reviews.get(ident)
        if not record:
            errors.append("Missing unit review: " + str(ident))
            continue
        if not set(unit.get("reference_ids", [])) <= set(record.get("selected_reference_ids", [])) or not record.get("reference_practice"):
            errors.append("Unit review lacks actual strong-reference use: " + ident)
        questions = record.get("questions", [])
        qtypes = {question.get("question_type") for question in questions}
        if not set(unit.get("required_question_types", [])) <= qtypes or not qtypes & APPLIED_QUESTION_TYPES:
            errors.append("Unit review lacks required applied questions: " + ident)
        for question in questions:
            if not all(question.get(k) for k in ("question_id", "question_type", "prompt", "reader_answer", "reason", "result")):
                errors.append("Reader question needs prompt/answer/reason/result: " + ident)
            if question.get("result") not in {"passed", "revised_passed"}:
                errors.append("Reader answer has not passed: " + ident)
            evidence = question.get("evidence", [])
            if not evidence:
                errors.append("Reader question needs exact evidence: " + ident)
            for anchor in evidence:
                quote = anchor.get("quote")
                if not quote or quote not in source:
                    errors.append("Reader evidence_quote not found in final draft: " + str(question.get("question_id")))
                image_path = anchor.get("image_path")
                if image_path and asset_map.get(image_path) != anchor.get("image_sha256"):
                    errors.append("Reader evidence image/hash mismatch: " + str(question.get("question_id")))
        if record.get("status") not in {"passed", "revised_passed"}:
            errors.append("Teaching unit review must pass after revision: " + ident)
    visual_reviews = {item.get("visual_id"): item for item in review.get("visual_reviews", []) if isinstance(item, dict)}
    for ident, asset in assets.items():
        record = visual_reviews.get(ident)
        if not record or record.get("asset_path") != asset.get("asset_path") or record.get("asset_sha256") != asset.get("sha256"):
            errors.append("Missing/stale actual visual review: " + ident)
        elif not all(record.get(k) for k in ("actual_observation", "scientific_check")) or record.get("status") not in {"passed", "revised_passed"}:
            errors.append("Visual review needs actual observation and scientific check: " + ident)
    issues = review.get("blocking_issues", [])
    for issue in issues:
        if not all(issue.get(k) for k in ("issue_id", "severity", "evidence", "reason", "resolution_status", "review_result")):
            errors.append("Blocking issue needs traceable resolution fields")
        if issue.get("severity") in {"core", "blocking", "error"} and issue.get("resolution_status") != "resolved":
            errors.append("Unresolved core blocking issue: " + str(issue.get("issue_id")))
    history = review.get("revision_history", [])
    if any(not entry.get("revision_id") or not entry.get("before") or not entry.get("after") for entry in history):
        errors.append("Revision history needs stable id and before/after evidence")
    fact = review.get("scientific_review", {})
    if fact.get("status") != "passed" or not fact.get("source_evidence"):
        errors.append("Separate scientific review with source evidence must pass")
    if review.get("structural_pass") is not True:
        errors.append("structural_pass must reflect successful deterministic checks")
    human = review.get("human_review_status")
    if human not in {"pending", "accepted", "changes_requested"}:
        errors.append("Invalid human_review_status")
    if human == "accepted":
        feedback = review.get("human_feedback") or {}
        if feedback.get("source") != "user" or not feedback.get("quote") or not feedback.get("received_at"):
            errors.append("human_accepted requires real user feedback provenance")
    return errors


def _read_bound(engine, out, row, source):
    if not row.get("teaching_plan_path") or not row.get("visual_plan_path"):
        raise ValueError("V4 teaching plan and visual plan are required")
    plan_path = engine.inside(out, row["teaching_plan_path"])
    visual_path = engine.inside(out, row["visual_plan_path"])
    return (engine.readjson(plan_path), engine.filehash(plan_path), engine.readjson(visual_path), engine.filehash(visual_path))


def save_teaching_plan(engine, args, out, manifest, row):
    plan = engine.readjson(args.plan)
    errors = teaching_plan_errors(plan, row)
    if errors:
        raise ValueError("; ".join(errors))
    if row.get("teaching_plan_path"):
        prior = engine.readjson(engine.inside(out, row["teaching_plan_path"]))
        old_ids = {item.get("id") for group in ("concepts", "units", "visual_extensions") for item in _required(prior.get(group, []))}
        new_ids = {item.get("id") for group in ("concepts", "units", "visual_extensions") for item in plan.get(group, [])}
        if not old_ids <= new_ids:
            raise ValueError("Cannot silently remove required V4 teaching-plan items")
    revision = engine.fingerprint(plan)[:16]
    rel = f'{engine.META}/teaching_plans/{row.get("job_id", row["paper_id"])}__{revision}.json'
    engine.managed_write(out, manifest, rel, json.dumps(plan, ensure_ascii=False, indent=2))
    row.update(teaching_plan_path=rel, stage="drafting_units", status="pending", teaching_review_stale=True)
    engine.save(out, manifest)
    print(json.dumps({"teaching_plan_path": rel, "job_id": row.get("job_id")}, ensure_ascii=False))


def save_teaching_review(engine, args, out, manifest, row):
    source = Path(args.markdown).read_text(encoding="utf-8-sig")
    review = engine.readjson(args.review)
    plan, plan_sha, visual_plan, visual_sha = _read_bound(engine, out, row, source)
    errors = review_errors(engine, review, row, source, plan, plan_sha, visual_plan, visual_sha, out)
    if errors:
        raise ValueError("; ".join(errors))
    if row.get("teaching_review_path"):
        prior = engine.readjson(engine.inside(out, row["teaching_review_path"]))
        old_issues = {item.get("issue_id") for item in prior.get("blocking_issues", [])}
        new_issues = {item.get("issue_id") for item in review.get("blocking_issues", [])}
        old_revisions = {item.get("revision_id") for item in prior.get("revision_history", [])}
        new_revisions = {item.get("revision_id") for item in review.get("revision_history", [])}
        if not old_issues <= new_issues or not old_revisions <= new_revisions:
            raise ValueError("Cannot silently remove prior V4 issues or revision history")
    revision = engine.fingerprint(review)[:16]
    rel = f'{engine.META}/teaching_reviews/{row.get("job_id", row["paper_id"])}__{revision}.json'
    engine.managed_write(out, manifest, rel, json.dumps(review, ensure_ascii=False, indent=2))
    row.update(teaching_review_path=rel, stage="candidate_ready", status="pending", teaching_review_stale=False)
    engine.save(out, manifest)
    print(json.dumps({"teaching_review_path": rel, "reviewer_mode": review.get("reviewer_mode")}, ensure_ascii=False))


def publication_status(review, limitations):
    if review.get("reviewer_mode") != "independent_agent" or review.get("independent_review_passed") is not True:
        return "candidate_ready"
    return "completed_with_limitations" if limitations else "completed"


def install(engine):
    old_check = engine.check_report

    def check(out, row, source=None, evidence=None):
        errors = old_check(out, row, source, evidence)
        if row.get("report_profile_version", 1) < 4 or row.get("mode") == "review":
            return errors
        if source is None:
            if not row.get("md_path") or not engine.inside(out, row["md_path"]).is_file():
                return errors
            source = engine.inside(out, row["md_path"]).read_text(encoding="utf-8")
        if not row.get("teaching_review_path"):
            return errors + ["V4 teaching review required"]
        try:
            plan, plan_sha, visual_plan, visual_sha = _read_bound(engine, out, row, source)
            review = engine.readjson(engine.inside(out, row["teaching_review_path"]))
            errors += review_errors(engine, review, row, source, plan, plan_sha, visual_plan, visual_sha, out)
        except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
        return errors

    engine.check_report = check
