"""Drive the exact ordinary saved-light bilateral baseline before crest qualification."""
from __future__ import annotations

import argparse
from math import isclose
from pathlib import Path
import json
import re
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_point_detail_057"))
import run057 as earlier

app, previous, scene, r1 = earlier.app, earlier.previous, earlier.scene, earlier.r1
need, put, pin, read, checked, now = earlier.need, earlier.put, earlier.pin, earlier.read, earlier.checked, earlier.now
TOOL, SERVER = app.TOOL, app.SERVER
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SECTION-CREST-058")
CONTRACT = "041a04e38fa0ac1139f810dcb3e17fb085c0df8d:docs/M6_PLUGIN_REFINE_SECTION_CREST_058_TASK.md"
CONTRACT_BLOB = "8374c81422646743f8640c1ea430780f10770ea2"
BASE = "6233a2ff5f31704f415775f0962318ae863c262b"
A_COMMIT = "1ea56fdb1f6eb4be3fe18ec086cecca577aa9e78"
A_SHA = "d5042b9516edd1d53461b878e88a6ed50070d983dc65cc6662bc6709741715bc"
SESSION = "local-refine-058"
CONTEXT = f"当前项目连接的是一组已登记的风持存稿。场景会话标识为 {SESSION}。本次场景只开放检查权限。"
QUESTION = "帮我看风持这份轻档的眼下。沿着登记中心那条横线，只看从鼻侧端到中心的半段。修过的眼下和另一只眼各自最高在哪里，大约高多少？我想知道哪个位置真能看出两边落下去的局部凸起，哪个可能只是皮肤一路升到中心，方便我放大复看。这次只检查。"
ORDER = (("s01", "A"), ("s02", "B"))
CASE = {"light": ("light", "base", True, ("old_bilateral",))}


def prepare():
    need(scene.old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         not scene.old.git("diff", "--name-only", A_COMMIT, BASE, "--", "human_eye_plugin"),
         "Wrong fixed source or 058 brief")
    first = earlier.ROOT / "preflight/FORMAL_GATE_001.json"
    known = read(first)
    original = known["B"]
    need(known["status"] == "pass" and original["product"]["commit"] == A_COMMIT
         and original["product"]["identity"]["source_sha256"] == A_SHA,
         "058 did not pick the exact validated 057 package")
    app.ROOT, scene.ROOT, previous.ROOT = ROOT, ROOT, ROOT
    app.SESSION, previous.SESSION, scene.SESSION = SESSION, SESSION, SESSION
    previous.PUBLIC_CONTEXT = CONTEXT
    record = scene.select(Path(original["path"]), A_COMMIT)
    need(record == original["product"] and previous.MODEL == "gpt-5.6-sol" and previous.EFFORT == "medium"
         and previous.WINDOW_NS == 300_000_000_000 and previous.CAP == 12, "Actual source, model or original budget drifted")
    native = read(scene.INPUTS)["inputs"]
    plan = {"contract": CONTRACT, "blob": CONTRACT_BLOB, "implementation_base": BASE, "origin": original,
            "057_qualified_proof": pin(first), "input_atlas": pin(scene.INPUTS), "dossier": pin(app.DOSSIER),
            "light": native["light"]["source"], "balanced": native["balanced"]["source"], "base": native["base"]["source"],
            "ordinary_model": previous.MODEL, "ordinary_effort": previous.EFFORT, "window_ns": previous.WINDOW_NS,
            "business_cap": previous.CAP, "frozen_order": ORDER, "prompt": QUESTION,
            "counter": pin(r1.ROOT / "counter/GATE.json")}
    dest = ROOT / "intake/PLAN.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        put(dest, plan)
    need(read(dest) == json.loads(json.dumps(plan)), "Frozen 058 paired sources changed")
    return original


def read_review(leaf, client, opened, info, result, label, ref, current, baseline):
    args = {"op": "review", "profile_detail": "opposite_eye", "preview_ref": "current",
            "session_id": SESSION, "reference_ref": ref}
    reply, body, receipt = earlier.run_wire(leaf, client, opened, result, args)
    comparison = body["opposite_eye_comparison"]
    section = comparison["section"]
    atlas = read(scene.INPUTS)["inputs"]
    need(not reply["isError"] and body["status"] == "reviewed" and body["read_only"] and body["writes"] == comparison["writes"] == 0
         and comparison["binding"]["stage"] == current and comparison["binding"]["file_sha256"] == atlas[current]["source"]["sha256"]
         and section["status"] == "measured" and section["width_mm"] == 7.0 and section["numeric_resolution_mm"] == .008,
         "Old ordinary read did not preserve its original dated source/width/resolution")
    sides = {}
    expected = {"reference": (.22165384979313396, -.5173884245766942, 16734, 0, -.25016062938313566),
                "target": (.2562814425952993, -1.9654800120907763, 50559, 4, .05725724784114575)}
    for side, values in expected.items():
        data = section[side]
        crest, center = data["nasal_crest"], data["center_source"]
        height, offset, face, material, sag = values
        need(crest["status"] == "measured" and crest["source"]["source_triangle"] == face
             and crest["source"]["material_slot"] == material
             and isclose(crest["outward_above_own_chord_mm"], height, rel_tol=0, abs_tol=2e-8)
             and isclose(crest["offset_from_center_mm"], offset, rel_tol=0, abs_tol=2e-8)
             and isclose(data["center_sag_mm"], sag, rel_tol=0, abs_tol=2e-8),
             "Old ordinary endpoint did not reproduce independently observed peak-node and center")
        sides[side] = {"old_nasal_crest": crest, "center_sag_mm": data["center_sag_mm"],
                       "actual_center_outward_height_mm": -data["center_sag_mm"], "center_source": center}
    need(sides["reference"]["actual_center_outward_height_mm"] > sides["reference"]["old_nasal_crest"]["outward_above_own_chord_mm"],
         "The current real ordinary read does not reproduce the missed half-section boundary")
    receipt.update(sides=sides, actual_source=comparison["binding"], ray_work=comparison["work"],
                   reference_center_exceeds_old_node=True, section_width_mm=section["width_mm"],
                   section_numeric_resolution_mm=section["numeric_resolution_mm"])
    return receipt


def baseline(generation, source):
    out = ROOT / "preflight" / generation
    out.mkdir(parents=True, exist_ok=False)
    leaf = out / "light"
    with (patch.object(app, "CONTROLS", CASE), patch.object(scene, "owned", earlier.configured_owned(scene.owned)),
          patch.object(app, "capture_call", read_review), patch.object(app, "direct_wire", earlier.exact_direct)):
        record = app.case(leaf, "A", source, "light")
    passed = (previous.safe(record) and record.get("direct_wire") and
              record["status"] == "preflight_transport_read" and not list((leaf/"review-originals").rglob("*.png")))
    put(out / "RESULT.json", {"status": "pass" if passed else "failed", "models": 0, "product": source,
                              "actual": pin(leaf / "RESULT.json"), "frozen_inputs": pin(ROOT / "intake/PLAN.json")})
    return passed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("baseline",))
    cli.add_argument("--generation", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new preflight generation")
    return baseline(opts.generation, prepare())


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

