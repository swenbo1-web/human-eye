"""Exercise the fixed assessment through real production stdio and an owned Blender."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path
from struct import unpack
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_surface_reconstruction_066"))
import run066 as host
from blind075 import FIXTURE, ROOT, checked, pin, read, store


SESSION = "visible-skin-target-075"


def configure(leaf, owner, runtime, source, registration, calibration):
    native = pin(owner.workspace / "input.blend")
    config = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False, "project_root": str(source),
              "state_file": str(leaf / "STATE.json"), "audit_file": str(leaf / "AUDIT.jsonl"),
              "quad_size": 128, "max_sessions": 4, "request_budget_s": 85.,
              "expected_identity": {"source_sha256": runtime["source_sha256"]},
              "blender": {"host": owner.host, "port": owner.port, "timeout_s": 80.}}
    destination = leaf / "delivery"
    destination.mkdir()
    config["local_refine"] = {"workspace": str(ROOT), "session_id": SESSION, "input_blend": native["path"],
        "input_sha256": native["sha256"], "registration": {}, "output_root": str(destination),
        "surface_target": {"observation": registration["observation"], **registration["chart"],
                           "calibration": calibration["calibration"],
                           "calibration_sha256": calibration["calibration_sha256"]}}
    return Path(store(leaf / "ARMED.json", config)["path"])


def original_pictures(value, receipt):
    pictures = []
    native = value["originals_delivery"]["files"]
    published = {item["role"]: item for item in native}
    for index, row in enumerate(value["images"], 1):
        source = Path(published[row["role"]]["path"])
        part = receipt["content"][index]
        png = b64decode(part["data"], validate=True)
        dims = list(unpack(">II", png[16:24]))
        assert part["type"] == "image" and part["mimeType"] == "image/png" and source.read_bytes() == png
        assert dims == [row["width"], row["height"]] and dims == [1440, 1440]
        pictures.append({**pin(source), "size": dims, "role": row["role"]})
    assert {item["role"] for item in pictures} == {"portrait", "target_angle"}
    return pictures


def drive(leaf, rpc, owner, registration, packet, result, pictures):
    tool = host.older.TOOL
    listed = rpc.rpc("tools/list", {})["tools"]
    entry, = [item for item in listed if item["name"] == tool]
    schema = entry["inputSchema"]
    assert len(listed) == 7 and schema["properties"]["op"]["const"] == "assess_surface_target"
    store(leaf / "TOOLS.json", listed)
    subject = registration["observation"]["object_name"]
    before = host.base.probe(owner, leaf, "NATIVE_BEFORE", subject)
    slot = host.Slot(leaf, rpc)
    value, response = slot.ask("CURRENT_ASSESSMENT", "assess_surface_target")
    assert not response["isError"] and value["status"] == "assessed" and value["writes"] == 0
    current = value["assessment_ref"]
    repeat, reread = slot.ask("CURRENT_STATE_REPEAT", "assess_surface_target", assessment_ref=current)
    assert not reread["isError"] and repeat["scene_packet_sha256"] == value["scene_packet_sha256"]
    assert repeat["estimators"] == value["estimators"] and repeat["assessment_ref"] == current
    wrong, refused = slot.ask("WRONG_ASSESSMENT", "assess_surface_target", assessment_ref="skin-target:" + "0" * 64)
    assert refused["isError"] and "assessment_expired" in wrong.get("error", "")
    denied, refused = slot.ask("READ_ONLY_PREVIEW", "preview", scope_ref="missing", strength="light",
                                edit="reconstruct_eye")
    assert refused["isError"] and not list((leaf / "delivery").glob("*.blend"))
    result.update(first=value, repeated=repeat, rejected_reference=wrong, rejected_preview=denied,
                  status="verified_ordinary_read_only")
    if pictures:
        request = value["next_requests"]["original_views"]
        params = {k: v for k, v in request.items() if k not in ("op", "session_id")}
        view, envelope = slot.ask("EXACT_ASSESSMENT_ORIGINALS", request["op"], **params)
        assert not envelope["isError"] and view["assessment_ref"] == current
        result["pictures"] = original_pictures(view, envelope)
        result["sections"] = view["section_points"]
    assert before == host.base.probe(owner, leaf, "NATIVE_AFTER", subject)
    result["native_geometry_unchanged"] = True
    result["independent_packet"] = packet


def execute(args):
    at = perf_counter_ns()
    run = ROOT / "ordinary" / args.generation / args.subject / args.case
    run.mkdir(parents=True, exist_ok=False)
    runtime = read(args.product)
    source, identity = Path(runtime["path"]), runtime["product"]["identity"]
    base = FIXTURE / args.dataset / args.subject / args.case
    packet = read(base / "PACKET.json")
    reg = read(base / "REGISTRATION.json")
    source_asset = checked(packet["copy"])
    result = {"status": "initial", "case": args.case, "subject": args.subject, "source": pin(source_asset),
              "runtime": pin(args.product), "registration": pin(base / "REGISTRATION.json")}
    owner = None
    try:
        host.ROOT, host.SESSION = ROOT, SESSION
        host.set_source(source)
        assert host.older.verify_product(runtime["product"]["commit"]) == runtime["product"]
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {packet["copy"]["sha256"]: args.subject}
        support = launcher.prepare()
        owner = launcher.Owned(run / "native", packet["copy"], support,
                              {"cycle_id": ROOT.name, "status": "available", "token": args.generation})
        host.base.gui_qa(owner, "PRIVATE_SESSION_ADMISSION",
                         "import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
                         "print(bpy.context.scene.frame_current)\n", run)
        launch = configure(run, owner, identity, source, reg, read(args.calibration))
        with host.r1.client(run / "stdio", launch, identity) as rpc:
            drive(run, rpc, owner, reg, packet["real_arrays"], result, args.pictures)
    except Exception:
        result.update(status="driver_failure", error=traceback.format_exc())
    finally:
        if owner is not None:
            result["close"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(source_asset) == packet["copy"]
        if "pictures" in result:
            result["originals_after_close"] = all(pin(item["path"])["sha256"] == item["sha256"]
                                                  for item in result["pictures"])
        result["wall_ns"] = perf_counter_ns() - at
        store(run / "RESULT.json", result)
    print(args.subject, args.case, result["status"], result["wall_ns"] / 1e9, flush=True)
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("product", type=Path)
    parser.add_argument("calibration", type=Path)
    parser.add_argument("subject", choices=("artec", "lee_perry_smith"))
    parser.add_argument("case", choices=("narrow", "wide", "foreground", "healthy", "different_light"))
    parser.add_argument("--dataset", default="build_003")
    parser.add_argument("--pictures", action="store_true")
    raise SystemExit(int(execute(parser.parse_args())["status"] == "driver_failure"))
