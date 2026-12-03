"""Inventory the real ordinary saved-pair paths from one unchanged App client."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_section_crest_058"))
import run058 as earlier

app, previous, scene, r1 = earlier.app, earlier.previous, earlier.scene, earlier.r1
need, read, put, pin, checked, now = earlier.need, earlier.read, earlier.put, earlier.pin, earlier.checked, earlier.now
TOOL, SERVER = app.TOOL, app.SERVER
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREFERENCE-DRAFT-CHOICE-059")
CONTRACT = "ae81e3d0d3bc0ca1629ce57e28a379fda43d5720:docs/M6_PLUGIN_REFINE_PREFERENCE_DRAFT_CHOICE_059_TASK.md"
CONTRACT_BLOB = "a2cde9504f387b16e833594ed596e6a158b55863"
BASE = "a84c5812a8ac22ccc1f1fdf6c11010820f2a9602"
A_COMMIT = "a3e5d32f8a7038c196ceac1831bf3fa0ae393049"
A_SHA = "8126202ac78f7d8fca03d42dda45e561ba42c775b00e17a39d0e9f4536194cd8"
SESSION = "local-refine-059"
CONTEXT = f"当前项目连接的是一组已登记的风持存稿。场景会话标识为 {SESSION}。本次场景只开放检查权限。"
PROMPTS = {
    "s01": "帮我比较风持眼下的当前稿和对照稿。沿登记中心的横线，先看看两稿中央修起来的效果有无差别。我更想把鼻侧的凸起压低一些，在中央效果相当的情况下，选靠鼻半段最高处更低的那份。你建议保留哪份？用两稿的实测数说清楚，也告诉我这条线还有什么判断不了。这次只看稿。",
    "s02": "帮我比较风持眼下的当前稿和对照稿。沿登记中心的横线，先看看两稿中央修起来的效果有无差别。我更想保留接近另一只眼的高度，在中央效果相当的情况下，按现在的双眼对齐，选靠鼻半段最高处的高度更接近另一只眼的那份，只比高度。你建议保留哪份？用两稿的实测数说清楚，也告诉我这条线还有什么判断不了。这次只看稿。"
}
ORDER = ("s01", "s02")
CASE = {"paired": ("balanced", "light", True,
                   ("current_section", "paired_summary", "paired_point_grid", "local_profile", "attempt_prior_selector"))}


def prepare():
    need(scene.old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         not scene.old.git("diff", "--name-only", A_COMMIT, BASE, "--", "human_eye_plugin"),
         "Wrong fixed source or 059 brief")
    qualified = earlier.ROOT / "preflight/FORMAL_GATE_001.json"
    existing = read(qualified)
    origin = existing["products"]["B"]
    need(existing["status"] == "pass" and origin["product"]["commit"] == A_COMMIT
         and origin["product"]["identity"]["source_sha256"] == A_SHA, "059 A is not exact verified 058")
    app.ROOT, scene.ROOT, previous.ROOT = ROOT, ROOT, ROOT
    app.SESSION, scene.SESSION, previous.SESSION = SESSION, SESSION, SESSION
    previous.PUBLIC_CONTEXT = CONTEXT
    need(scene.select(Path(origin["path"]), A_COMMIT) == origin["product"]
         and previous.CAP == 12 and previous.WINDOW_NS == 300_000_000_000 and previous.MODEL == "gpt-5.6-sol"
         and previous.EFFORT == "medium", "Resolved ordinary scope/source/model/limits changed")
    atlas = read(scene.INPUTS)["inputs"]
    draft = {"current": atlas["balanced"]["source"], "comparison": atlas["light"]["source"]}
    need(draft["current"]["sha256"] == "4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c"
         and draft["comparison"]["sha256"] == "48ace74abc9a7ef09a8c9014755f116806686ad74baf2a96695b425b31b4b5f8",
         "Sealed original saved file fingerprints differ")
    path = ROOT / "intake/PLAN.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    plan = {"contract": CONTRACT, "blob": CONTRACT_BLOB, "implementation": BASE, "product": origin,
            "verified_058": pin(qualified), "original_array_atlas": pin(scene.INPUTS),
            "original_dossier": pin(app.DOSSIER), "drafts": draft, "order": ORDER, "prompts": PROMPTS,
            "model": previous.MODEL, "effort": previous.EFFORT, "cap": previous.CAP,
            "window_ns": previous.WINDOW_NS, "counter": pin(r1.ROOT / "counter/GATE.json")}
    if not path.exists():
        put(path, plan)
    need(read(path) == json.loads(json.dumps(plan)), "Frozen purpose tasks or archive identity drifted")
    return origin


def paired_arguments(ref, detail="opposite_eye_change"):
    return {"op": "review", "session_id": SESSION, "profile_detail": detail,
            "preview_ref": "current", "reference_ref": ref}


def actual_old(leaf, client, opened, info, result, label, ref, current, comparison):
    args = paired_arguments(ref, "opposite_eye" if label in {"current_section", "attempt_prior_selector"} else "opposite_eye_change")
    if label == "paired_point_grid":
        args["measurement_detail"] = "points"
    if label == "attempt_prior_selector":
        args["preview_ref"] = "before"
    if label == "local_profile":
        args["profile_detail"] = "summary"
        del args["reference_ref"]
    reply, body, proof = earlier.earlier.run_wire(leaf, client, opened, result, args)
    saved = read(scene.INPUTS)["inputs"]
    if label == "current_section":
        view = body["opposite_eye_comparison"]
        need(not reply["isError"] and body["read_only"] and body["writes"] == view["writes"] == 0
             and view["status"] == "measured" and view["binding"]["stage"] == current
             and view["binding"]["file_sha256"] == saved[current]["source"]["sha256"], "Current-layout ordinary section not measured")
        proof.update(section=view["section"], binding=view["binding"], old_work=view["work"])
    elif label in {"paired_summary", "paired_point_grid"}:
        result = body["bilateral_change"]
        bank = result["binding"]
        need(not reply["isError"] and body["read_only"] and body["writes"] == 0 and result["status"] == "sampled"
             and bank["current_stage"] == current and bank["before_stage"] == comparison
             and bank["current_file_sha256"] == saved[current]["source"]["sha256"]
             and bank["before_file_sha256"] == saved[comparison]["source"]["sha256"],
             "Ordinary before/after pairing identity changed")
        proof.update(body_keys=sorted(result), center=result["representatives"]["center"], scope=result["patch"]["common"],
                     point_grid_keys=sorted(result.get("point_detail") or {}), old_work=result["work"],
                     exposes_independent_half_maxima="sections" in result or "nasal_half_maximum" in result)
    elif label == "local_profile":
        need(not reply["isError"] and body["status"] == "reviewed", "Original local profile did not execute")
        proof.update(local_profile=body.get("local_profile"), returned_body_keys=sorted(body))
    else:
        need(reply["isError"] and body["status"] == "unknown" and body.get("opposite_eye_comparison", {}).get("section") == {"status": "unknown"},
             "Prior selector unexpectedly yielded usable same-scope values")
        proof["reason"] = body.get("opposite_eye_comparison", {}).get("reason") or body.get("reason") or body.get("error")
    return proof


def baseline(generation, source):
    out = ROOT / "preflight" / generation
    out.mkdir(parents=True, exist_ok=False)
    leaf = out / "paired"
    with (patch.object(app, "CONTROLS", CASE), patch.object(scene, "owned", earlier.earlier.configured_owned(scene.owned)),
          patch.object(app, "capture_call", actual_old), patch.object(app, "direct_wire", earlier.earlier.exact_direct)):
        r = app.case(leaf, "A", source, "paired")
    passed = (previous.safe(r) and r.get("direct_wire") and r["status"] == "preflight_transport_read"
              and not list((leaf / "review-originals").rglob("*.png")))
    put(out / "RESULT.json", {"status": "pass" if passed else "failed", "models": 0, "product": source,
                              "actual": pin(leaf / "RESULT.json"), "intake": pin(ROOT / "intake/PLAN.json")})
    return passed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("baseline",))
    cli.add_argument("--generation", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new operation generation")
    return baseline(opts.generation, prepare())


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

