"""Exercise fixed A through the production tools and owned Blender window."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback


VERIFY = Path(__file__).resolve().parents[2]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094")
A = "5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
PRODUCT = ROOT / "product_A/PRODUCT.json"
STOCK_INPUTS = (ROOT.with_name("M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073")
                / "shading/intake_001/INPUTS.json")
LEE_REGISTRATION = (ROOT.with_name("M6-PLUGIN-HELD-OUT-SKIN-TARGET-075")
                    / "fixture/runner_input/release_001/lee_perry_smith/healthy/REGISTRATION.json")
TOOL = "human_eye_local_refine"

sys.path.insert(0, str(VERIFY / "m6_plugin_expression_guided_skin_repair_073/shading"))
import run_shading073 as stock

production = stock.production
host = stock.old
ensure, pin, put, read = production.need, production.pin, production.put, production.read


def configure(leaf, owner, support, product, lane, session, candidate=None):
    out = leaf / "delivery"
    out.mkdir()
    editor = {
        "workspace": str(ROOT),
        "input_blend": str(owner.workspace / "input.blend"),
        "input_sha256": lane["asset"]["sha256"],
        "output_root": str(out),
        "session_id": session,
        "registration": lane["registration"],
        "visual": lane["visual"],
        "reopen": {"blender_path": support["blender"]["path"], "blender_sha256": support["blender"]["sha256"]},
    }
    if candidate is None:
        editor["eye_shading"] = lane["automatic"]
    else:
        editor.update(candidate)
    config = leaf / "ARMED.json"
    put(config, {
        "schema_version": "1.0",
        "enabled": True,
        "observe_on_prompt": False,
        "project_root": product["path"],
        "state_file": str(leaf / "STATE.json"),
        "audit_file": str(leaf / "AUDIT.jsonl"),
        "quad_size": 128,
        "max_sessions": 4,
        "request_budget_s": 110.0,
        "expected_identity": {"source_sha256": product["product"]["identity"]["source_sha256"]},
        "blender": {"host": owner.host, "port": owner.port, "timeout_s": 105.0},
        "local_refine": editor,
    })
    return config


def run(generation, case, package_file, lane, drive, *, candidate=None, product_commit=A):
    start = perf_counter_ns()
    asset = lane["asset"]
    host.checked(asset)
    package = read(package_file)
    ensure(package["product"]["commit"] == product_commit, "Product commit differs")
    host.ROOT, host.SESSION = ROOT, f"skin-appearance-094-{generation}-{case}"
    host.set_source(Path(package["path"]))
    ensure(host.older.verify_product(product_commit) == package["product"], "Pinned product changed")
    folder = ROOT / "engineering" / generation / case
    folder.mkdir(parents=True, exist_ok=False)
    result = {"case": case, "status": "opening", "asset": asset, "product": pin(package_file)}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {asset["sha256"]: case}
        support = launcher.prepare()
        owner = launcher.Owned(folder / "native", asset, support,
                               {"cycle_id": ROOT.name, "status": "available", "token": generation})
        host.base.gui_qa(owner, "HOST_ADMISSION", "import bpy\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
            "print(bpy.context.scene.frame_current)\n", folder)
        result["host_ready_ns"] = perf_counter_ns() - start
        config = configure(folder, owner, support, package, lane, host.SESSION, candidate)
        result["actual_config"] = pin(config)
        with host.r1.client(folder / "production", config, package["product"]["identity"]) as client:
            result["client_ready_ns"] = perf_counter_ns() - start
            drive(case, folder, owner, client, lane, result)
    except Exception:
        result.update(status="driver_failure", exception=traceback.format_exc())
    finally:
        if owner is not None:
            result["owned_close"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(asset["path"]) == asset
        result["wall_ns"] = perf_counter_ns() - start
        put(folder / "RESULT.json", result)
    print(case, result["status"], round(result["wall_ns"] / 1e9, 3), flush=True)
    return result


def lee_lane(source):
    reference = read(LEE_REGISTRATION)["observation"]
    register = {
        "object_name": source["object_name"], "units_m": source["units_m"], "frame": source["frame"],
        "matrix_world": source.get("matrix_world", [[int(a == b) for a in range(4)] for b in range(4)]),
        "hard_regions": {}, "transition_vertices": [], "visibility_ray": {"max_distance_world": 0.9},
    }
    cameras = {key: {value: data[value] for value in ("world_camera", "scale", "full_resolution")}
               for key, data in source["views"].items() if key in ("front", "oblique")}
    automatic = {"frame": source["frame"], "units_m": source["units_m"], "eyes": reference["eyes"],
                 "object_name": source["object_name"], "skin_material_slots": [source["material_slot"]],
                 "arm": "rules", "cameras": cameras}
    def photo(view):
        matrix = cameras[view]["world_camera"]
        position, up, back = ([row[axis] for row in matrix[:3]] for axis in (3, 1, 2))
        return {"position": position, "up": up, "back": back, "scale": cameras[view]["scale"], "crop": None,
                "target": [p - direction * .5 for p, direction in zip(position, back, strict=True)]}

    visual = {"views": {"front": photo("front"), "portrait": photo("front"), "target_angle": photo("oblique")},
              "size": cameras["front"]["full_resolution"][0], "coarse_current_scene": True}
    return {"asset": source["blend"], "registration": register, "visual": visual,
            "automatic": {"automatic": automatic, "writable": False}, "source": source}


def feature_drill(case, folder, owner, client, lane, result):
    listing = client.rpc("tools/list", {})["tools"]
    result["catalogue"] = put(folder / "TOOLS.json", listing)
    tool = next(item for item in listing if item["name"] == TOOL)
    operations = tool["inputSchema"]["properties"]["op"]["enum"]
    result["ordinary_available_operations"] = operations
    ensure(len(listing) == 7 and {"assess_shading", "diagnose_visible_seam"} <= set(operations),
           "Expected existing ordinary shading operations")

    subject = lane["registration"]["object_name"]
    from native_state094 import capture
    before = capture(owner, folder, "NATIVE_BEFORE", subject)
    slot = host.Slot(folder, client)
    assessment, frame = slot.ask("A_CORNER_EVIDENCE", "assess_shading")
    result["corner_evidence"] = {"body": assessment, "is_error": frame["isError"]}
    ensure(not assessment.get("writes"), "Ordinary corner assessment changed scene")
    optics, frame = slot.ask("A_SAME_SCENE_OPTICS", "diagnose_visible_seam", pictures="overview")
    result["optical"] = {"body": optics, "is_error": frame["isError"]}
    ensure(not optics.get("writes"), "Ordinary optics changed scene")
    box = lane["source"]["coarse_boxes"]["front"]
    picture = optics.get("picture_ref")
    if not frame["isError"] and isinstance(picture, str):
        pixel = [(box["x1"] + box["x2"]) // 2, (box["y1"] + box["y2"]) // 2]
        value, reply = slot.ask("A_PUBLIC_POSITION_OPTICS", "diagnose_visible_seam",
                                pictures="detail", picture_ref=picture, pixel=pixel)
        result["selected_optical"] = {"body": value, "is_error": reply["isError"]}
        ensure(not value.get("writes"), "Ordinary optical selection changed scene")
    result["native_unchanged"] = before == capture(owner, folder, "NATIVE_AFTER", subject)
    ensure(result["native_unchanged"] and not list((folder / "delivery").glob("*.blend")),
           "Read-only previous route moved or saved the scene")
    result["status"] = "baseline_observed"


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("cases", nargs="+")
    cli.add_argument("--public", type=Path)
    cli.add_argument("--product", type=Path, default=PRODUCT)
    args = cli.parse_args()
    source = read(args.public or STOCK_INPUTS)["cases"]
    patch = args.public is not None
    drive = feature_drill if patch else stock.drive
    stock.PARITY_ONLY = True
    results = [run(args.generation, case, args.product, lee_lane(source[case]) if patch else source[case], drive)
               for case in args.cases]
    return all(result["status"] != "driver_failure" for result in results)


if __name__ == "__main__":
    raise SystemExit(int(not main()))
