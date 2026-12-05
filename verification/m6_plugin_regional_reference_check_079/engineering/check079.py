"""Exercise the original and regional comparison on production stdio and private Blender."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_bound_reference_to_preview_078/engineering"))
from check078 import ensure, host, pin, prior, put, read, stage


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079")
OLD = Path("D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077")
PREVIOUS = Path("D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078")
GALLERY = ROOT / "fixture/GALLERY.json"
GALLERY_SHA256 = "4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b"
A_COMMIT = "10a046773ac3e5414716c32b91ba5c72c0e01c0a"
A_PRODUCT = ROOT / "product_078/PRODUCT.json"
TOOL = prior.TOOL


def prepare():
    input_root = ROOT / "fixture"
    input_root.mkdir(parents=True, exist_ok=True)
    copies = [stage(OLD / "gallery/GALLERY.json", GALLERY),
              stage(prior.PAST / "artec_input/HISTORY_WORLD.npz", input_root / "HISTORY_WORLD.npz")]
    ensure(copies[0]["local_copy"]["sha256"] == GALLERY_SHA256, "Unexpected frozen gallery")
    proof = input_root / "COPY_PROOF.json"
    if not proof.exists():
        put(proof, {"byte_identical": copies})
    if not A_PRODUCT.exists():
        sys.path.insert(0, str(VERIFY / "m6_plugin_eye_surface_reconstruction_066"))
        from run066 import export_product
        export_product(A_COMMIT, A_PRODUCT.parent)
    ensure(read(A_PRODUCT)["product"]["commit"] == A_COMMIT, "Incorrect control product")
    return A_PRODUCT


def addressed(views, version, view, coordinates):
    if len(coordinates) == 2:
        selection = {"pixel": list(coordinates)}
    else:
        selection = {"box": dict(zip(("x1", "y1", "x2", "y2"), coordinates))}
    return {"image_ref": views[version, view], **selection}


def request(session, target, reference, feature="horizontal_relief", **extras):
    return {"op": "compare_reference", "session_id": session, "target": target, "reference": reference,
            "feature": feature, "preserve": prior.PRESERVE, **extras}


def invoke(rpc, leaf, tag, arguments, *, expect_error=False, tool=TOOL):
    started = perf_counter_ns()
    response = rpc.rpc("tools/call", {"name": tool, "arguments": arguments})
    elapsed = perf_counter_ns() - started
    content = response["content"]
    body = response.get("structuredContent") or json.loads(content[0]["text"])
    images = []
    for index, row in enumerate(content):
        if row["type"] == "image":
            encoded = b64decode(row["data"], validate=True)
            images.append({"content_index": index, "mime_type": row["mimeType"], "bytes": len(encoded),
                           "sha256": sha256(encoded).hexdigest()})
    put(leaf / (tag + ".json"), {
        "request": arguments, "tool": tool, "rpc_id": rpc.sequence,
        "value": body, "is_error": bool(response.get("isError")), "wall_ns": elapsed,
        "image_count": len(images), "images": images,
        "text_utf8_bytes": sum(len(row["text"].encode("utf-8")) for row in content if row["type"] == "text"),
    })
    if expect_error is not None:
        ensure(bool(response.get("isError")) == expect_error, body)
    return body


def follow(rpc, leaf, tag, action, **checks):
    return invoke(rpc, leaf, tag, action["arguments"], tool=action["tool"], **checks)


def gallery(rpc, leaf, session, *, roles=("front", "oblique", "left_near", "right_near")):
    intro = invoke(rpc, leaf, "GALLERY", {"op": "reference_gallery", "session_id": session})
    views = {(row["source"], row["role"]): row["image_ref"] for row in intro["images"]}
    for role in roles:
        image_refs = [views[src, role] for src in ("current", "historical")]
        actual = invoke(rpc, leaf, "ORIGINALS_" + role.upper(),
                        {"op": "reference_gallery", "session_id": session, "image_refs": image_refs})
        ensure([row["image_ref"] for row in actual["images"]] == image_refs and actual["image_bytes"] > 0, actual)
    return views


def inputs(case):
    # From the literal 078 model first answers. Coordinates never enter admission configuration.
    if case == "wind":
        return {
            "B_TWO_BOXES": (("current", "oblique", (735, 790, 850, 865)),
                            ("historical", "oblique", (690, 770, 830, 845))),
            "B_TWO_POINTS": (("current", "oblique", (800, 825)), ("historical", "oblique", (770, 805))),
        }
    return {
        "B_TWO_BOXES": (("current", "front", (390, 320, 650, 750)), ("current", "front", (825, 370, 1180, 680))),
        "B_TWO_POINTS": (("current", "front", (515, 525)), ("current", "front", (1002.5, 525))),
        "A_TWO_BOXES": (("current", "left_near", (580, 360, 890, 720)),
                        ("historical", "right_near", (560, 450, 900, 720))),
        "A_TWO_POINTS": (("current", "left_near", (720, 520)), ("historical", "right_near", (720, 560))),
        "A_FRONT_BOX": (("current", "front", (390, 330, 620, 560)),
                        ("historical", "right_near", (560, 450, 900, 720))),
        "A_FRONT_POINT": (("current", "front", (500, 430)), ("historical", "right_near", (720, 560))),
    }


def requested(rpc, leaf, session, views, case, arm):
    prompts = PREVIOUS / "consumer/app_formal_001"
    folders = ("wind_B",) if case == "wind" else ("artec_A", "artec_B")
    put(leaf / "REPLAY_SOURCES.json", {"first_answers": {folder: pin(prompts / folder / "turn_1/FINAL.txt")
                                                         for folder in folders}, "requests": inputs(case)})
    results = {}
    for tag, (target, reference) in inputs(case).items():
        arguments = request(session, addressed(views, *target), addressed(views, *reference),
                            "cheekward_slope" if case == "wind" else "horizontal_relief")
        expected_error = arm == "A" and "BOX" in tag
        body = invoke(rpc, leaf, "REPLAY_" + tag, arguments, expect_error=expected_error)
        if expected_error:
            ensure(body.get("error") == "guided_reference_pixel_arguments_invalid" and
                   body.get("host_mutation_started") is False, body)
        else:
            ensure(body["writes"] == 0 and body["geometry_edit_authorized"] is False, body)
        results[tag] = {"status": body.get("status"), "transfer": body.get("transfer"), "expected_error": expected_error}
    return results


def cycle(generation, product_path, arm, case, *, trial_only=False):
    started = perf_counter_ns()
    packet = read(product_path)
    runtime, source = packet["product"]["identity"], Path(packet["path"])
    prior.ROOT, prior.GALLERY = ROOT, GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(packet["product"]["commit"]) == packet["product"], "Wrong product identity")
    case_data = read(GALLERY)["cases"][case]["sources"]
    original = case_data["current"]["source"]
    leaf = ROOT / "engineering" / generation / (arm + "_" + case)
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "started", "arm": arm, "case": case, "product": pin(product_path), "current": original}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]: "regional-reference-" + case}
        support = launcher.prepare()
        owner = launcher.Owned(leaf / "native", original, support,
                               {"cycle_id": ROOT.name, "status": "available", "token": generation})
        subject = case_data["current"]["object_name"]
        host.base.gui_qa(owner, "SCENE_ADMISSION", f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode == 'SCULPT' and bpy.context.view_layer.objects.active == obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""", leaf)
        config, session = prior.settings(leaf, runtime, owner, case, "B", source)
        before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
        result["host_ready_ns"] = perf_counter_ns() - started
        with host.r1.client(leaf / "stdio", config, runtime) as rpc:
            listing = rpc.rpc("tools/list", {})["tools"]
            result["stdio_ready_ns"] = perf_counter_ns() - started
            put(leaf / "TOOLS.json", listing)
            tool = next(row for row in listing if row["name"] == TOOL)
            ensure(len(listing) == 7 and "compare_reference" in tool["inputSchema"]["properties"]["op"]["enum"],
                   "The ordinary seven-tool catalogue did not expose comparison")
            if trial_only:
                views = gallery(rpc, leaf, session, roles=("front",))
            else:
                views = gallery(rpc, leaf, session)
                result["replays"] = requested(rpc, leaf, session, views, case, arm)
            if arm == "B":
                from candidate079 import exercise
                exercise(rpc, leaf, session, case, case_data, result, owner, subject, before, views,
                         trial_only=trial_only)
            after = host.base.probe(owner, leaf, "SOURCE_AFTER", subject)
            ensure(after == before, "Read-only comparison or restored trial changed the source")
        result["status"] = "passed"
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(original["path"]) == original
        result["wall_ns"] = perf_counter_ns() - started
        put(leaf / "RESULT.json", result)
    print(arm, case, result["status"], result["wall_ns"] / 1e9, flush=True)
    return result["status"] == "passed"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation", nargs="?", default="p01")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--product", type=Path)
    parser.add_argument("--arm", choices=("A", "B"), default="A")
    parser.add_argument("--case", choices=("artec", "wind"), default="artec")
    parser.add_argument("--trial-only", action="store_true")
    args = parser.parse_args()
    if args.trial_only and (args.arm, args.case) != ("B", "artec"):
        parser.error("--trial-only is the focused QA recovery for B Artec")
    if args.prepare:
        print(prepare(), flush=True)
    else:
        selected = args.product or prepare()
        raise SystemExit(0 if cycle(args.generation, selected, args.arm, args.case, trial_only=args.trial_only) else 1)
