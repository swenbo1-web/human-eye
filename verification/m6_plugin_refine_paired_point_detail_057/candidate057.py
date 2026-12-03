"""Qualify real saved-pair point details plus original read-only controls."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from unittest.mock import patch

import run057 as run
from geometry057 import check_reply
import candidate056 as photo
from gate055 import stable_body

ROOT, app, scene, previous = run.ROOT, run.app, run.scene, run.previous
need, pin, checked, read, put = run.need, run.pin, run.checked, run.read, run.put
TRUTH = ROOT / "geometry/POINT_TRUTH_001.json"
B_CASES = {
    tag: (stage, "base", True, ("original", "without_points"))
    for tag, (_, _, stage) in run.HISTORY.items()
}
B_CASES.update({
    "s03_p01": ("light", "base", True, ("original", "without_points", "single_side", "plain_view", "legacy_measure")),
    "same": ("light", "light", True, ("points",)),
    "foreground": ("light", "base", True, ("points",)),
    "foreign": ("light", "base", True, ("foreign_ref", "wrong_session")),
    "invalid": ("light", "base", True, ("other_summary", "other_current", "explicit_summary_value")),
    "photo_regression": ("light", "base", True, ("first_publish",)),
})

def mounted(original):
    def own(leaf, selected, baseline, source, *, admitted_dossier=None, inlet=None):
        def mount(leaf, owner, registration, content):
            if inlet:
                content = inlet(leaf, owner, registration, content)
            directory = photo.publication_root(leaf)
            directory.mkdir(exist_ok=False)
            content["local_refine"]["review_originals_root"] = str(directory.resolve(strict=True))
            return content
        return original(leaf, selected, baseline, source, admitted_dossier=admitted_dossier, inlet=mount)
    return own


def selected_truth(before, current):
    key = "same_light" if before == current == "light" else f"{before}_to_{current}"
    return read(TRUTH)["cases"][key]


def checked_points(leaf, body, chosen, based):
    comparison = body["bilateral_change"]
    truth = selected_truth(based, chosen)
    need(comparison["binding"]["before_stage"] == based and comparison["binding"]["current_stage"] == chosen,
         "Ordinary point details were produced for different saved endpoints")
    observed = check_reply(body, truth, detail=True)
    if chosen == based:
        need(all(cell == 0.0 for row in comparison["point_detail"]["rows"] for cell in row if type(cell) in (float, int)),
             "Same saved source did not retain numeric zero independently of unknowns")
    return {**observed, "format_wall_ns": comparison["point_detail_format_wall_ns"],
            "ray_work": comparison["work"], "source_capture": comparison["source_work"], "truth": pin(TRUTH)}


def paired_args(ref):
    return {"op": "review", "session_id": run.SESSION, "preview_ref": "current",
            "profile_detail": "opposite_eye_change", "reference_ref": ref, "measurement_detail": "points"}


def invoke(leaf, client, opened, info, result, label, ref, selected, baseline):
    if label in {"without_points", "single_side", "plain_view", "legacy_measure"}:
        return run.baseline_call(leaf, client, opened, info, result, label, ref, selected, baseline)
    if label == "first_publish":
        with patch.object(run.old, "SESSION", run.SESSION):
            return photo.read_request(leaf, client, opened, info, result, label, ref, selected, baseline)
    args = run.new_historical_args(leaf, ref) if label == "original" else paired_args(ref)
    if label == "foreign_ref":
        past = read(leaf.parent / "s01_p05/VISIBLE_CATALOG.json")[run.SERVER][run.TOOL]
        foreign = past["inputSchema"]["properties"]["reference_ref"]["const"]
        need(foreign != ref, "Foreign file generation has the same registered private scope")
        args["reference_ref"] = foreign
    if label == "wrong_session":
        args["session_id"] = run.SESSION + "-expired"
    if label in {"other_summary", "other_current"}:
        args["profile_detail"] = "summary" if label == "other_summary" else "opposite_eye"
        if label == "other_summary":
            del args["reference_ref"]
    if label == "explicit_summary_value":
        args["measurement_detail"] = "summary"
    reply, body, proof = run.run_wire(leaf, client, opened, result, args)
    if leaf.name in {"foreground", "foreign"} or label in {"other_summary", "other_current", "explicit_summary_value"}:
        packet = body.get("bilateral_change") or {}
        expected = {
            "points": "historical_live_reopen_does_not_match_pinned_draft",
            "foreign_ref": "opposite_eye_reference_mismatch_or_expired",
            "wrong_session": "opposite_eye_session_mismatch",
        }.get(label, "local_refine_operation_arguments_invalid")
        reason = packet.get("reason") or body.get("error") or body.get("reason")
        need(reply["isError"] and reason == expected and "point_detail" not in packet and no_public_files(leaf),
             f"Untrusted request produced measured detail, wrong refusal or export ({label}, {reason})")
        proof["reason"] = reason
    else:
        need(not reply["isError"] and body["status"] == "reviewed" and body["read_only"] and body["writes"] == 0
             and not body.get("originals_delivery") and no_public_files(leaf),
             "Ordinary original request did not produce read-only saved-pair points")
        summary = body["bilateral_change"]
        need(summary["writes"] == 0 and not summary["requests_further_edit"], "Point detail requested an unapproved write")
        proof["point_receipt"] = checked_points(leaf, body, selected, baseline)
    return proof


def no_public_files(leaf):
    return not photo.shared_work(leaf)


def without_optional(leaf, actual):
    explicit, default = (actual["actual_reads"][label] for label in ("original", "without_points"))
    body, original = (previous.body(read(checked(row["artifact"]))["reply"]) for row in (explicit, default))
    report = body["bilateral_change"]
    report.pop("point_detail")
    formatting = report.pop("point_detail_format_wall_ns")
    check_reply(original, selected_truth(report["binding"]["before_stage"], report["binding"]["current_stage"]), detail=False)
    adjusted = [stable_body(data, [], tag, None) for data, tag in ((body, "points"), (original, "summary"))]
    need(adjusted[0] == adjusted[1] and report["source_work"]["current_native_scene_captures"] == 1
         and report["source_work"]["before_native_scene_captures"] == 0,
         "Only formatting may be added; current capture/rays/ordinary fields changed")
    return {"body_delta_utf8_bytes": explicit["body_utf8_bytes"] - default["body_utf8_bytes"],
            "explicit_ns": explicit["elapsed_ns"], "default_ns": default["elapsed_ns"], "format_ns": formatting,
            "same_ray_work": report["work"], "current_capture_count": 1, "before_capture_count": 0,
            "all_old_fields_match": True, "body_unchanged_except_new_format_clock_and_point_detail": True}


def preflight(generation, source):
    path = ROOT / "preflight" / generation
    path.mkdir(parents=True, exist_ok=False)
    results = {}
    for name in B_CASES:
        leaf = path / name
        with (patch.object(app, "CONTROLS", B_CASES), patch.object(scene, "owned", mounted(scene.owned)),
              patch.object(app, "capture_call", invoke), patch.object(app, "direct_wire", photo.exact_direct)):
            actual = app.case(leaf, "B", source, name)
        proof = {"status": "pass" if previous.safe(actual) and actual.get("direct_wire") else "failed",
                 "actual": pin(leaf / "RESULT.json")}
        results[name] = proof
        if proof["status"] == "pass":
            if name in run.HISTORY:
                proof["incremental"] = without_optional(leaf, actual)
            if name == "photo_regression":
                with patch.object(run.old, "SESSION", run.SESSION):
                    proof["persistent_056"] = photo.closure(leaf, actual)
        if not actual.get("owner_exit") or actual.get("app_cleanup_failure"):
            break
    complete = set(results) == set(B_CASES) and all(row["status"] == "pass" for row in results.values())
    put(path / "RESULT.json", {"status": "pass" if complete else "failed", "product": source, "models": 0,
                               "cases": results, "truth": pin(TRUTH), "intake": pin(ROOT / "intake/PLAN.json")})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--commit", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid candidate result generation")
    run.prepare()
    src = opts.source.resolve(strict=True)
    source = {"path": str(src), "product": scene.select(src, opts.commit)}
    return preflight(opts.generation, source)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

