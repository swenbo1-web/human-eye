"""Run fixed Smile variants through the existing ordinary Blender conductor."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074")
PREVIOUS = HERE.parent / "m6_plugin_expression_guided_skin_repair_073"
sys.path.insert(0, str(PREVIOUS))
import run073 as old


old.ROOT, old.SESSION = ROOT, "continuous-surface-074"
setup_face = old.setup
commit_request = old.inherited.base.commit_request
BaseSlot = old.inherited.Slot


def score(leaf, generation, method, actual):
    key = f"{generation}_{method}"
    scorer = HERE / "verify" / "score074.py"
    with (leaf / "INDEPENDENT_SCORE.log").open("xb") as log:
        subprocess.run([sys.executable, "-B", str(scorer), key, str(actual)], stdout=log,
                       stderr=subprocess.STDOUT, timeout=60, check=True)
    result = ROOT / "verify" / key / "SCORE.json"
    data = old.read(result)
    return {**data, "geometry_score_can_keep": data["geometry_only_gate_074"]}, old.pin(result)


def setup_foreground(leaf, owner, public):
    import numpy as np

    scope = old.read(old.qualified(public["scope"]))
    front = public["cameras"]["front"]
    matrix = np.array(front["world_camera"], dtype=float)
    right, up, back, origin = matrix[:3].T
    a, b, c, d = scope["coarse_bbox_px"]
    scale = front["scale"]
    size = front["full_resolution"][0]
    plane = origin - .04 * back
    vertices = [
        (plane + scale * ((x / size - .5) * right + (.5 - y / size) * up)).tolist()
        for x, y in ((a - 8, b - 8), (c + 8, b - 8), (c + 8, d + 8), (a - 8, d + 8))
    ]
    old.inherited.base.gui_qa(owner, "PHYSICAL_FOREGROUND",
        "import bpy\n"
        "m = bpy.data.meshes.new('074 foreground geometry')\n"
        f"m.from_pydata({vertices!r}, [], [(0,1,2), (0,2,3)])\n"
        "m.update()\n"
        "o = bpy.data.objects.new('074 foreground', m)\n"
        "bpy.context.scene.collection.objects.link(o)\n"
        "bpy.context.view_layer.update()\n"
        "print(len(m.polygons))\n", leaf)


def run(args):
    active = {}

    def setup(leaf, owner, support, source, runtime, public, method, control):
        active.update(owner=owner, public=public)
        if args.foreground:
            setup_foreground(leaf, owner, public)
        path = setup_face(leaf, owner, support, source, runtime, public, method, control)
        if args.no_write_permission:
            config = old.read(path)
            del config["local_refine"]
            return Path(old.put(leaf / "READ_ONLY_ARMED.json", config)["path"])
        return path

    def commit(preview, review, previous_label):
        return commit_request(preview, review, "smile-074-" + args.method.replace("_", "-"))

    if args.live_controls:
        class ControlSlot(BaseSlot):
            def ask(self, tag, operation, **arguments):
                value, envelope = super().ask(tag, operation, **arguments)
                if tag == "ACTUAL_REVIEW":
                    draft = arguments["preview_ref"]
                    controls(self, draft, value, active["owner"])
                return value, envelope

        old.inherited.Slot = ControlSlot

        def control_score(*params):
            result, record = score(*params)
            return {**result, "geometry_score_can_keep": False}, record

        old.score = control_score
    else:
        old.score = score
    old.setup = setup
    old.inherited.base.commit_request = commit
    if args.no_write_permission:
        old.drive = read_only
    return old.launch(args.generation, args.product, args.case, args.method, "missing", args.external_edit)


def read_only(leaf, rpc, owner, public, case, method, generation, result, reference_control, external_edit):
    tools = rpc.rpc("tools/list", {})["tools"]
    old.put(leaf / "TOOLS.json", tools)
    old.need(old.inherited.older.TOOL not in {tool["name"] for tool in tools}, "An unarmed scene exposed the editor")
    before = old.inherited.base.probe(owner, leaf, "NATIVE_BEFORE", public["object_name"])
    attempt, refusal = BaseSlot(leaf, rpc).ask("UNARMED_PREVIEW", "preview", scope_ref="no-grant",
                                                   edit="reconstruct_eye", strength="moderate")
    old.need(refusal["isError"] and not list((leaf / "delivery").glob("*.blend"))
             and before == old.inherited.base.probe(owner, leaf, "NATIVE_AFTER", public["object_name"]),
             "An unarmed request changed the isolated scene")
    result.update(status="read_only_request_rejected", refused=attempt, actual_native_unchanged=True)


def controls(slot, draft, review, owner):
    leaf = slot.leaf
    close, envelope = slot.ask("DECISION_EXACT_DRAFT", "view_preview", preview_ref=draft, view_set="decision")
    old.need(not envelope["isError"] and close["originals_delivery"]["status"] == "complete",
             "Existing draft did not get real current images")
    old_review, envelope = slot.ask("REVIEW_EXACT_DRAFT", "review", preview_ref=draft)
    old.need(not envelope["isError"] and "save_if_selected" in old_review["next_actions"],
             "Same published draft does not have a choice")
    selection = old_review["next_actions"]["save_if_selected"]["arguments"]
    stale = {k: v for k, v in selection.items() if k not in {"op", "session_id"}}
    _, envelope = slot.ask("WRONG_DRAFT_REF", "commit", **{**stale, "preview_ref": "preview:stale-074"})
    old.need(envelope["isError"], "An old preview was accepted")
    old.inherited.base.gui_qa(owner, "MOVE_UNRELATED_LIGHT", "import bpy\n"
        "s=bpy.context.scene\n"
        "l=next(o for o in s.objects if o.type=='LIGHT')\n"
        "bpy.app.driver_namespace['he074_light']=(l.name,l.location.copy())\n"
        "l.location.x += .001\nbpy.context.view_layer.update()\nprint(l.name)\n", leaf)
    try:
        _, envelope = slot.ask("EXTERNAL_CHANGE_OLD_DRAFT_SAVE", "commit", **stale)
        old.need(envelope["isError"] and not list((leaf / "delivery").glob("*.blend")),
                 "Changed scene accepted an old selection")
    finally:
        old.inherited.base.gui_qa(owner, "RESTORE_UNRELATED_LIGHT", "import bpy\n"
            "name,location=bpy.app.driver_namespace.pop('he074_light')\n"
            "bpy.context.scene.objects[name].location=location\nbpy.context.view_layer.update()\nprint(name)\n", leaf)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("product", type=Path)
    parser.add_argument("case", choices=old.CASES)
    parser.add_argument("method", choices=("local_geometry", "continuous_total", "continuous_peak"))
    parser.add_argument("--foreground", action="store_true")
    parser.add_argument("--external-edit", action="store_true")
    parser.add_argument("--no-write-permission", action="store_true")
    parser.add_argument("--live-controls", action="store_true")
    args = parser.parse_args()
    result = run(args)
    raise SystemExit(int(result["status"] == "driver_failure"))
