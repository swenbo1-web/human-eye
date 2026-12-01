"""Run the 025 visual organizer on independently captured 024 render artifacts."""
from __future__ import annotations

import ast
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from struct import unpack
import importlib
import json
import shutil
import sys
from time import perf_counter_ns
from types import ModuleType
import zlib


ROOT = Path("D:/HumanEye/runs")
OLDER = ROOT / "M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024"
PRIVATE = ROOT / "M6-PLUGIN-REFINE-VISIBLE-CHANGE-025"
SOURCE = Path(__file__).resolve().parents[2] / "human_eye_plugin"


def read(path):
    return json.loads(Path(path).read_bytes())


def serializer_from_product():
    # The server serializer has no Blender dependency, while its unrelated
    # server-side imports carry Pillow. Exercise that exact function here.
    tree = ast.parse((SOURCE / "local_refine.py").read_bytes())
    declared = ("_VIEW_LIMIT", "_VIEW_TOTAL_LIMIT", "_VIEW_SETS")
    members = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets[0].id in declared:
            members.append(node)
        if isinstance(node, ast.FunctionDef) and node.name == "_inside":
            members.append(node)
        if isinstance(node, ast.ClassDef) and node.name == "LocalRefinement":
            node.body = [method for method in node.body if isinstance(method, ast.FunctionDef)
                         and method.name == "image_content"]
            members.append(node)
    assert len(members) == 5
    values = {"b64encode":b64encode,"Path":Path,"sha256":sha256,"unpack":unpack}
    exec(compile(ast.Module(body=members,type_ignores=[]), str(SOURCE / "local_refine.py"),"exec"),values)
    return values["LocalRefinement"]


def unpack_result(case, output, visual):
    source = OLDER / "impact_runtime_002" / case / "delivery/.local_refine_views"
    states, geometry, appearance = {}, {}, None
    endpoint_pins = []
    for entry in sorted(source.rglob("RENDER_RESULT.json")):
        endpoint = read(entry)
        requested = read(entry.parent / "RENDER_REQUEST.json")
        side = "before" if Path(requested["snapshot_path"]).name == "comparative.blend" else "preview"
        frames = deepcopy(endpoint["frames"])
        endpoint_pins.append({"result":str(entry), "sha256":sha256(entry.read_bytes()).hexdigest(),
                              "side":side, "roles":list(frames)})
        for role, row in frames.items():
            copied = output / side / role
            copied.mkdir(parents=True, exist_ok=False)
            target = copied / (role + ".png")
            shutil.copyfile(row["path"], target)
            assert visual.image_pin(target)["sha256"] == row["sha256"]
            row["path"] = str(target)
            if "impact_geometry" in row and row["impact_geometry"]["status"] == "available":
                data = row["impact_geometry"]
                point_path = copied / "PORTRAIT_NATIVE.npz"
                shutil.copyfile(data["path"], point_path)
                assert visual._file_pin(point_path) == data["pin"]
                data["path"] = str(point_path)
        states.setdefault(side, {}).update(frames)
        geometry[side] = endpoint["geometry_sha256"]
        if appearance is None:
            appearance = endpoint["appearance_sha256"]
        assert appearance == endpoint["appearance_sha256"]
    for frames in states.values():
        assert set(frames) == set(visual.DETAIL + visual.PORTRAIT)
    return states, geometry, appearance, endpoint_pins


def inspect(case, input_record, classification, expected_roles, output, visual, control):
    path = output / case
    path.mkdir()
    states, geometry, appearance, inputs = unpack_result(case, path, visual)
    config = read(input_record["visual"]["path"])
    config["first_view_set"] = "visible_change"
    registration = read(input_record["registration"]["path"])
    prepared = {"scope":"offline-control-" + case, "root":path,
                "baseline":states["before"], "base_geometry":geometry["before"], "baseline_signal":"before",
                "signature":visual._camera_signature(config)}
    deadline = perf_counter_ns() + 90_000_000_000
    result = visual._response(prepared, config, states["preview"], visual.DETAIL + visual.PORTRAIT,
                              "current","visible_change",True,appearance,geometry["preview"],"draft",
                              registration,deadline)
    converter = control()
    converter.visual, converter.visual_root, converter.session_id = config, path, "offline"
    body, frames = converter.image_content(result, {"op":"view_preview","preview_ref":"current"})
    assert body["visible_change"]["classification"] == classification
    assert [item["role"] for item in body["images"]] == expected_roles
    assert len(frames) == len(body["images"])
    for row in body["images"]:
        assert sha256(b64decode(frames[row["content_index"]-1]["data"])).hexdigest() == row["sha256"]
        if row["state"] == "shared":
            assert row["states"] == ["before", "preview"]
            for side in row["states"]:
                expected = states[side][row["view"]]
                pin = row["state_bindings"][side]
                assert pin["sha256"] == expected["sha256"]
                assert pin["evaluated_geometry_sha256"] == geometry[side]
    if classification == "outside_local_frames_witnessed":
        assert body["impact"]["window"]["outside_both_local_frames"] is True
    assert body["image_transmission"]["delivered_png_bytes"] == sum(
        len(b64decode(frame["data"])) for frame in frames)
    return {"inputs":inputs, "visual":body["visible_change"], "impact":body["impact"],
            "images":[{k:v for k,v in row.items() if k not in {"camera"}} for row in body["images"]],
            "transmission":body["image_transmission"]}


def compare_encodings(output, visual):
    header = visual.struct.pack(">IIBBBBB", 12, 8, 8, 2, 0, 0, 0)
    same = bytes(range(36))
    rows = b"".join(b"\x00" + same for _ in range(8))
    rows_sub = b"".join(b"\x01" + same[:3] + bytes([3]*33) for _ in range(8))
    originals = []
    for name, data, gamma in (("original", rows, 45455), ("different_filter", rows_sub, 45455),
                              ("different_interpretation", rows_sub, 22000)):
        path = output / (name + ".png")
        raw = (visual.PNG + visual._chunk(b"IHDR", header) +
               visual._chunk(b"gAMA", visual.struct.pack(">I", gamma)) +
               visual._chunk(b"IDAT", zlib.compress(data)) + visual._chunk(b"IEND", b""))
        with path.open("xb") as stream:
            stream.write(raw)
        originals.append({**visual.image_pin(path), "view":"front", "camera":{"crop":[1, 1, 13, 9]}})
    a,b,c = originals
    deadline = perf_counter_ns() + 10_000_000_000
    assert a["sha256"] != b["sha256"]
    assert visual._same_view_pixels(a,b,deadline)
    assert not visual._same_view_pixels(a,c,deadline)
    assert not visual._same_view_pixels(a,{**b,"view":"target_angle"},deadline)
    b["camera"]["crop"] = [2, 1, 14, 9]
    assert not visual._same_view_pixels(a,b,deadline)
    return {"equal_rgb_with_different_png_encoding":True,"color_context_difference_is_not_coalesced":True,
            "another_view_or_crop_is_not_coalesced":True,"width":12,"height":8}


if __name__ == "__main__":
    output = PRIVATE / sys.argv[-1]
    output.mkdir(exist_ok=False)
    package = ModuleType("_m25_offline")
    package.__path__ = [str(SOURCE)]
    sys.modules[package.__name__] = package
    visual = importlib.import_module(package.__name__ + ".local_refine_visual")
    control = serializer_from_product()
    input_spec = read(OLDER / "impact_fixtures_001/VISUAL_INPUTS.json")
    result = {
        "scope":"offline replay of independently saved/reopened 024 source with 025 organizer",
        "heldout":inspect("heldout",input_spec["heldout"],"outside_local_frames_witnessed",
                         ["impact_before","impact_preview","front_shared","target_angle_shared"],output,visual,control),
        "zero":inspect("zero",input_spec["zero"],"same_in_registered_studio_views",
                       ["portrait_shared","front_shared","target_angle_shared"],output,visual,control),
        "synthetic_pixel_control":compare_encodings(output,visual),
    }
    with (output/"RESULT.json").open("x",encoding="utf8") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
    print("025 visual organization offline replay passed")