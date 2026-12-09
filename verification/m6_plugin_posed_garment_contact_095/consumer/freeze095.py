"""Freeze the actual view inputs and bind engineering-qualified cases to App lanes."""
from argparse import ArgumentParser
import json
from pathlib import Path

from app095 import CAP, CONS, HERE, INSPECT, OPS, PROMPT, ROOT, SLOTS, TASK_SHA, WALL, VIEW
from app095 import checked, need, owned, pin, png, put, read, real_receipt


FIXTURE = ROOT / "fixture/release_001/PUBLIC.json"
CASES = {"s01": "midpose", "s02": "original"}


def inputs(output):
    fixture = pin(FIXTURE)
    public = read(checked(fixture))
    slots = {}
    for slot, case in CASES.items():
        row = public["cases"][case]
        photos = {}
        photo_pose = None
        for view in ("front", "oblique"):
            image = row["photos"]["49"][view]
            proof = {key: image[key] for key in ("path", "sha256", "bytes")}
            path = png(proof)
            need(path.is_relative_to(FIXTURE.parent), "Initial user PNG is outside the frozen fixture")
            if photo_pose is not None:
                need(image["pose_sha256"] == photo_pose, "The kickoff pictures do not show one common pose")
            photo_pose = image["pose_sha256"]
            photos[view] = proof
        slots[slot] = {"case_key": case, "asset": row["blend"], "object_name": row["object_name"],
                       "rig_name": row["rig_name"], "initial_frame": 49, "pose_sha256": photo_pose,
                       "photos": photos}
    print(put(output, {"task_sha": TASK_SHA, "prompt": PROMPT, "prompt_file": pin(HERE / "PROMPT.txt"),
                        "public_fixture": fixture, "slots": slots, "cap": CAP, "seconds": WALL,
                        "requested_range": [49, 50]}), flush=True)


def build_lane(frozen, slot, run, independent, receipts, explicit_config=None, explicit_product=None):
    data = read(owned(frozen))
    need(data["task_sha"] == TASK_SHA and data["prompt"] == PROMPT and data["public_fixture"] == pin(FIXTURE),
         "Frozen fixture or prompt changed")
    fixed = data["slots"][slot]
    need(fixed["case_key"] == CASES[slot], "Formal case has changed")
    result = read(owned(run, ROOT / "engineering"))
    closure = result.get("owned_close") or result.get("closed") or result.get("owner_exit")
    if isinstance(closure, dict) and "path" in closure:
        closure = read(checked(closure))
    need(closure and closure["process_reaped"] and not closure["released_port"]["any_listener"],
         "This actual ordinary lane has no private Blender shutdown")
    need(result.get("case", fixed["case_key"]) == fixed["case_key"], "Ordinary lane is a different case")
    actual_asset = result.get("asset") or result.get("source")
    need(result.get("asset_unchanged") and isinstance(actual_asset, dict)
         and fixed["asset"]["sha256"] == actual_asset.get("sha256"),
         "Ordinary lane is a different actual asset")
    config = (pin(owned(explicit_config, ROOT / "engineering")) if explicit_config
              else result.get("configuration") or result["actual_config"])
    product = pin(owned(explicit_product, ROOT)) if explicit_product else result["product"]
    scope = read(checked(config))["local_refine"]
    need(scope["input_sha256"] == fixed["asset"]["sha256"] and "posed_garment_contact" in scope,
         "The actual candidate lacks this scene's registered contact-only route")
    views = [pin(owned(path, ROOT / "engineering")) for path in receipts]
    need(views and all(Path(item["path"]).parent == Path(run).resolve(strict=True).parent for item in views),
         "Ordinary receipts need the same isolated native generation")
    first, error, _, _ = real_receipt(views[0])
    need(first["op"] == INSPECT and first.get("start_frame") == 49 and first.get("end_frame") == 50 and not error,
         "Normal App must replay the frozen ordinary short interval")
    need(all(real_receipt(item)[0]["op"] in OPS and not real_receipt(item)[1] for item in views)
         and (first.get("include_originals") or len(views) == 2 and real_receipt(views[1])[0]["op"] == VIEW),
         "Qualification requires successful normal contact and actual image receipts")
    return {**fixed, "slot": slot, "positive": slot == "s01", "ordinary_result": pin(run),
            "product": product, "configuration": config, "independent": pin(owned(independent, ROOT / "fixture")),
            "reads": views}


def main():
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    inp = sub.add_parser("inputs")
    inp.add_argument("--out", required=True, type=Path)
    lane = sub.add_parser("lane")
    lane.add_argument("--out", required=True, type=Path)
    lane.add_argument("--inputs", required=True, type=Path)
    lane.add_argument("--add-to", type=Path)
    lane.add_argument("--slot", choices=SLOTS, required=True)
    lane.add_argument("--native", type=Path, required=True)
    lane.add_argument("--independent", type=Path, required=True)
    lane.add_argument("--receipt", type=Path, required=True, action="append")
    lane.add_argument("--explicit-config", type=Path)
    lane.add_argument("--explicit-product", type=Path)
    options = cli.parse_args()
    need(options.out.resolve().is_relative_to(CONS.resolve()), "App freeze output escapes owned 095")
    options.out.parent.mkdir(parents=True, exist_ok=True)
    if options.action == "inputs":
        inputs(options.out)
    else:
        case = build_lane(options.inputs, options.slot, options.native, options.independent, options.receipt,
                          options.explicit_config, options.explicit_product)
        former = read(owned(options.add_to))["lanes"] if options.add_to else {}
        need(options.slot not in former, "An actual App lane cannot be silently replaced")
        print(json.dumps(put(options.out, {"task_sha": TASK_SHA, "prompt": PROMPT, "fixed_inputs": pin(options.inputs),
                                           "cap": CAP, "seconds": WALL, "lanes": {**former, options.slot: case}})),
              flush=True)


if __name__ == "__main__":
    main()
