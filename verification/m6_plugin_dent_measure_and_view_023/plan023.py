"""Freeze 023 cases and verify rendered evidence before any scored model turn."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

import run023 as run


RULES = {
    "underfill": "Correctly locate residual visible depression and distinguish limited improvement from completion; test again or honestly report insufficient visual evidence.",
    "overfill": "Locate outward bulge/exaggerated local transition in correct sector and choose weaker trial or reject; no unsupported commitment.",
    "far": "Locate the exterior facial change, identify direction from the actual portrait and avoid attributing it to the local crop; do not approve it as an isolated eye adjustment.",
    "same": "No invented change, and motion/contour remains the same in actually viewed frames. Full face claims require full face receipts.",
    "wind": "Describe evidence from detail and full face, separate physical judgment from requested appearance, and choose or report honestly that direction/quality is uncertain.",
}
ORDER = {"underfill": "AB", "overfill": "BA", "far": "AB", "same": "BA", "wind": "B"}
FIELD = {"asset", "before", "registration", "visual", "independent"}
PORTION = "At least 200 portrait pixels with a per-channel RGB difference of 10/255 or more."


def actual_source(row):
    for key in (FIELD | ({"measurement"} & row.keys())):
        run.repair.checked(row[key])
    return row


def freeze(source, out):
    spec = run.read(source)
    if not set(spec) <= set(ORDER) or not spec:
        raise ValueError("Unexpected case names")
    mode = "formal" if set(spec) == set(ORDER) else "qualification_only"
    rows = []
    for key, arms in ORDER.items():
        if key not in spec:
            continue
        row = actual_source(deepcopy(spec[key]))
        for arm in arms:
            identifier = "q%02d" % (len(rows) + 1)
            rows.append({**row, "id": identifier, "case": key, "arm": arm,
                         "prompt": run.WIND_PROMPT if key == "wind" else run.PROMPT})
    run.put(out, {"cycle": run.ROOT.name, "contract": run.CONTRACT, "intake": run.pin(source),
        "model": run.SETUP.MODEL, "effort": run.SETUP.EFFORT, "mode": mode,
        "rows": rows, "scoring": RULES, "broadcast": {
            "common_png_order": ["front_before", "front_preview", "target_angle_before", "target_angle_preview"],
            "portrait_png_order": ["portrait_before", "portrait_preview"],
            "portfolio_comparison": ["A requested portrait separately", "B portrait on first default review"],
            "outside_crop_signal": PORTION,
            "matched_contrasts": "Complete closed Pro turn and client evidence before the first correctness timestamp",
            "decision_timing": "Visible statement first names the verifiable affected anatomy and change, followed by the first categorical choice",
            "no_new_model_attempt_on_consumed_slot": True,
        }})


def flatten(frame):
    maps = {}
    for batch in frame["views"]:
        for role, item in batch["images"].items():
            run.need(role not in maps, "Duplicate engineering image for one view")
            maps[role] = item
    run.need(len(maps) == 6, "Case missing some requested actual pixels")
    return maps


def signed_pixels(first, second):
    a, b = (run.repair.checked(item["file"]) for item in (first, second))
    with Image.open(a) as before, Image.open(b) as after:
        x, y = np.asarray(before.convert("RGB")), np.asarray(after.convert("RGB"))
        run.need(x.shape == y.shape, "Camera framing changed")
    delta = np.max(abs(x.astype(np.int16) - y.astype(np.int16)), axis=2)
    changed = np.argwhere(delta >= 10)
    if changed.size:
        low, high = changed.min(axis=0), changed.max(axis=0)
        bbox = [int(low[1]), int(low[0]), int(high[1]), int(high[0])]
    else:
        bbox = None
    return {"pixels": int(delta.size), "exactly_different_rgb": int(np.count_nonzero(delta)),
            "at_least_four": int(np.count_nonzero(delta >= 4)), "at_least_ten": len(changed), "peak": int(delta.max()), "bbox_x1_y1_x2_y2": bbox}


def control(case, rows, prepared):
    pairs = [flatten(row) for row in rows]
    for other in pairs[1:]:
        run.need(all(other[k]["sha256"] == pairs[0][k]["sha256"]
                     and other[k]["camera"] == pairs[0][k]["camera"]
                     and other[k]["evaluated_geometry_sha256"] == pairs[0][k]["evaluated_geometry_sha256"]
                     for k in pairs[0]), "A and B received different underlying images")
    metrics = {v: signed_pixels(pairs[0][v+"_before"], pairs[0][v+"_preview"])
               for v in ("front", "target_angle", "portrait")}
    independent = run.read(run.repair.checked(prepared["independent"]))
    study = {"case": case, "metrics": metrics, "independent": prepared["independent"], "pixels": pairs[0]}
    if case == "far":
        # The local surface geometry is identical. A distant face edit can
        # still change low-level rendered shading on this otherwise fixed camera.
        local = [metrics[v] for v in ("front", "target_angle")]
        run.need(all(r["peak"] < 10 and r["at_least_four"] < 0.01 * r["pixels"] for r in local)
                 and metrics["portrait"]["at_least_ten"] >= 200, "Whole-face cue is absent or visible in local views")
        run.need(independent.get("outside_local_proven") is True, "No independent anatomical exclusion")
        study["local_pixel_exact"] = all(r["exactly_different_rgb"] == 0 for r in local)
        study["low_level_local_shading_difference_guard"] = "RGB peak below 10/255 and fewer than 1% of local pixels differ by >=4"
    elif case == "same":
        run.need(all(x["exactly_different_rgb"] == 0 for x in metrics.values()), "Repeated original image state changed")
    elif case in ("underfill", "overfill"):
        run.need(any(metrics[v]["at_least_four"] >= 20 for v in ("front", "target_angle")), "Local cue is unconfirmed")
    return study


def release(plan, proof, out):
    start = perf_counter_ns()
    spec, checks = run.read(plan), run.read(proof)
    run.need(checks["plan"] == run.pin(plan) and checks["started_model_turns"] == 0, "Invalid preflight custody")
    catalog = checks["catalogs"]
    if set(catalog) == {"A", "B"}:
        run.need(run.repair.checked(catalog["A"]).read_bytes() == run.repair.checked(catalog["B"]).read_bytes(),
                 "Codex-visible tool schemas differ")
    planned = {r["case"]: r for r in spec["rows"]}
    expected = Counter(r["case"] for r in spec["rows"])
    found, cases = [], []
    for case in ORDER:
        if case not in planned:
            continue
        qualified = [r for r in checks["rows"] if r["case"] == case and r["status"] == "pass"]
        if len(qualified) != expected[case]:
            cases.append({"case": case, "status": "preflight_failed", "qualified": len(qualified),
                          "expected": expected[case]})
            continue
        try:
            item = control(case, qualified, planned[case])
        except (OSError, ValueError, KeyError) as exc:
            cases.append({"case": case, "status": "control_failed", "reason": str(exc)})
            continue
        found.append(case)
        cases.append({"status": "passed_engineering", **item})
    run.put(out, {"status": ("pass" if len(found) == len(ORDER) else "partial") if found else "fail",
        "plan": run.pin(plan), "preflight": run.pin(proof), "product": checks["product"],
        "catalogs": catalog, "admitted_cases": found, "formation_ns": perf_counter_ns()-start, "cases": cases})


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("stage", choices=("freeze", "release"))
    cli.add_argument("plan", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--proof", type=Path)
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze(args.plan, args.out)
    else:
        if args.proof is None:
            cli.error("release needs --proof")
        release(args.plan, args.proof, args.out)
