"""Recheck sealed evidence without instantiating the server or opening a .blend."""
import base64
from hashlib import sha256
from io import BytesIO
import json
from math import dist
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from optics import audit, close, require

MODE = "current_surface_focus"
DEV = "LIVE002"
NO_POINT = "no_current_primary"
CASES = (DEV, "K1", "K2", "K3")


def digest(raw):
    return sha256(raw).hexdigest()


def as_bytes(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def read(path):
    return json.loads(path.read_bytes())


def pinned(path, sha):
    value = path.read_bytes()
    require(digest(value) == sha, "hash_mismatch_"+path.name)
    return value


def fetch(item):
    value = pinned(Path(item["path"]), item["sha256"])
    require(len(value) == item["bytes"], "length_mismatch")
    return value


def unpack(item):
    return json.loads(fetch(item))


def no_authority(value):
    require(value["read_only"] is True and value["geometry_edit_authorized"] is False
            and type(value["writes"]) is int and value["writes"] == 0, "unexpected_authority")


def check_rpc(row, n, query, photograph=None):
    args = dict(query=query, include_image=photograph is not None)
    expect = dict(jsonrpc="2.0", id=n, method="tools/call",
                  params=dict(name="human_eye_scene_observe", arguments=args))
    require(row["tx"] == expect and row["isError"] is False, "m4_request")
    blocks = [dict(type="text", text=row["text"])]
    images = []
    if photograph is not None:
        blocks.append(dict(type="image", mimeType="image/png", data=base64.b64encode(photograph).decode()))
        images.append(dict(sha256=digest(photograph), bytes=len(photograph)))
    reply = dict(id=n, jsonrpc="2.0", result=dict(isError=False, content=blocks))
    require(images == row["images"] and digest(as_bytes(reply)) == row["canonical_reply_sha256"],
            "m4_delivery")
    body = json.loads(row["text"])
    no_authority(body)
    require(body["new_render"] is False and body["execution_authority"] is False, "side_effect")
    return body


def check_seal(home, expected, box):
    seal = read(home/"SEAL.json")
    require(seal["method"] == expected, "method_drift")
    method = unpack(expected)
    fetch(method["reader"])
    unpack(method["installation"])
    reg = unpack(method["registration"])
    observation, live = unpack(seal["observation"]), unpack(seal["live"])
    require(fetch(seal["observation"]) == (home/"OBSERVATION.json").read_bytes()
            and fetch(seal["live"]) == (home/"LIVE.json").read_bytes(), "wrong_case")
    for value in (live, observation, seal):
        no_authority(value)
    src = reg["current"]
    require(observation["current"] == src and observation["request"] == {"region_xyxy_px": box}
            and observation["registration"] == seal["registration"] == method["registration"]
            and live["selection"] == box and live["tool_calls"] == 2
            and src["source"]["sha256"] == method["source_sha256"] == live["source"]["sha256"]
            and observation["status"] == seal["status"] and observation["execution_authority"] is False,
            "wrong_source")
    for name in ("source", "native"):
        require(fetch(src[name]) == fetch(reg["files"][name]), "changed_source")
    for key in ("front", "oblique"):
        require(fetch(src["views"][key]["file"]) == fetch(reg["files"]["views"][key]), "changed_image")
    require(unpack(reg["capture"])["pid"] == unpack(reg["closed"])["pid"]
            and unpack(reg["closed"])["returncode"] == 0, "unclean_capture")
    one, two = [unpack(item) for item in live["rpc"]]
    picture = fetch(src["views"]["front"]["file"])
    issue = check_rpc(one, 1, {"mode": MODE}, picture)
    require(issue["image_sha256"] == digest(picture) and live["registered_photo"] ==
            src["views"]["front"]["file"], "source_image")
    query = dict(mode=MODE, photo_ref=issue["photo_ref"], region_xyxy_px=box)
    if reg["schema"] in ("m4.current_registration.v3", "m4.current_registration.v4"):
        menu = dict(issue["menu"])
        menu_id = menu.pop("menu_id")
        wide = reg["schema"] == "m4.current_registration.v4"
        side = 5 if wide else 3
        first = 2 if wide else 4
        ordered = ([c+d for c in "ABCDE" for d in "12345"] if wide else
                   sorted("ABCDEFGHI", key=lambda c: digest(as_bytes([issue["photo_ref"], c]))))
        def axis(k):
            return [(26*box[k] + (2*first + 4*i + 1)*(box[k+2]-box[k]))/26 for i in range(side)]
        require(menu_id == digest(as_bytes([issue["photo_ref"], menu]))
                and menu["region_xyxy_px"] == reg["region_xyxy_px"] == box
                and menu["image_sha256"] == digest(picture)
                and menu["schema"] == ("m4.profile_menu.v2" if wide else "m4.profile_menu.v1")
                and menu["columns_x_px"] == axis(0) and menu["rows_y_px"] == axis(1)
                and menu["rows"] == [ordered[i:i+side] for i in range(0,len(ordered),side)], "invalid_menu")
        pick = live["selection_receipt"]
        choice = pick["choice"]
        grid = None if choice == "skip" else [first+2*(ordered.index(choice)%side),
                                               first+2*(ordered.index(choice)//side)]
        require(pick == observation["work"]["selection"] == dict(menu_id=menu_id, choice=choice, grid_xy=grid)
                and reg["focus_policy"] == observation["work"]["policy"] == (
                    "assisted_grid" if wide else "assisted_horizontal")
                and observation["work"]["front_probes"] == (0 if grid is None else 5)
                and (grid is not None or observation["reason"] == "agent_declined"), "invalid_selection")
        query.update(menu_id=menu_id, choice=choice)
    focus = check_rpc(two, 2, query)
    if "menu_id" in query:
        require(focus["selection"] == pick, "invalid_echo")
    require(focus["photo_ref"] == issue["photo_ref"] and focus["region_xyxy_px"] == box
            and focus["point"] == observation["point"] and focus["status"] == observation["status"],
            "selection_mismatch")
    if focus["point"] is None:
        require(focus["status"] == "unknown" and focus["reason"] == observation["reason"]
                and "evidence_ref" not in focus and live["binding"] is live["binding_sha256"] is None,
                "unexpected_unknown_ticket")
    else:
        require(focus["status"] == "observed" and focus["evidence_ref"]
                and focus["evidence_sha256"] == live["evidence_sha256"] == seal["observation"]["sha256"]
                and digest(as_bytes(live["binding"])) == live["binding_sha256"], "wrong_binding")
    return observation, live


def host(home, obs, live):
    folder = home/"live"
    wire = read(folder/"WIRE.json")
    closed = read(folder/"CLOSED.json")
    require(not closed["forced"] and closed["returncode"] == 0 and wire["checked"] ==
            len(wire["records"]) == (4 if obs["point"] is None else 5), "not_closed")
    ids = set()
    payload = None
    for row in wire["records"]:
        p = folder/"tcp"/("%03d" % row["index"])
        sent = read(p/"SENT.json")
        raw = pinned(p/"REPLY.bin", sent["rx_sha256"])
        request = read(p/"REQUEST.json")
        reply = json.loads(json.loads(raw)["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))
        require(request["command"] == row["command"] == "capture_registered_strip_state"
                and row["success"] and request["id"] == reply["id"] == row["id"]
                and row["id"] not in ids and digest(as_bytes(reply["result"])) == row["observed"],
                "wrong_host_reply")
        ids.add(row["id"])
        require(payload is None or payload == reply["result"], "host_changed")
        payload = reply["result"]
    require(live["binding"] is None or live["binding"] == payload, "different_endpoint")
    src = obs["current"]
    require(payload["source_sha256"] == src["source"]["sha256"] and payload["read_only"] is True
            and payload["execution_authority"] is False and payload["object_name"] == src["object_name"]
            and payload["frame"] == src["frame"] and payload["units_m"] == src["units_m"]
            and payload["resolution"] == src["views"]["front"]["full_resolution"]
            and len(payload["identity"]["object_instances"]) == 1 and payload["mesh_instance"] > 0,
            "wrong_host_identity")
    with np.load(BytesIO(fetch(src["native"])), allow_pickle=False) as source:
        arrays = {k: source[k] for k in source.files}
    for name, a in arrays.items():
        require(dict(shape=list(a.shape), dtype=a.dtype.str, sha256=digest(a.tobytes())) ==
                payload["arrays"][name], "wrong_native_array")
    return arrays, payload["cameras"], dict(requests=wire["checked"], seconds=closed["elapsed_s"],
                                            elapsed_ns=live["elapsed_ns"])

def m6_wire(folder, observation, live):
    tx, rx = (list(map(json.loads, (folder/"stdio"/(x+".jsonl")).read_bytes().splitlines()))
              for x in ("TX", "RX"))
    expected = ["initialize", "tools/list"] + (["tools/call"] * 2 if observation["point"] else [])
    require([t["method"] for t in tx] == expected and [v["id"] for v in tx] == [v["id"] for v in rx]
            == list(range(1, len(tx)+1)), "wire_order")
    receipt = read(folder/"RECEIVED.json")
    no_authority(receipt)
    require(receipt["historical_correspondence"] == receipt["repair_direction"] == "unknown",
            "unexpected_claim")
    if not observation["point"]:
        require(receipt["point"] is None and receipt["reason"] == NO_POINT and receipt["status"] == "unknown",
                "false_dispatch")
        return dict(status=receipt["status"], reason=NO_POINT, calls=0)
    result, selected = receipt["point"], observation["point"]
    require(receipt["status"] == "confirmed_current_point" and
            receipt["binding_sha256"] == live["binding_sha256"], "stale_receipt")
    exact = ["pixel", "triangle", "polygon", "material_slot", "ordered_vertices", "loop_indices"]
    require(all(result[k] == selected[k] for k in exact) and close(selected["barycentric"], result["barycentric"]),
            "wrong_material_point")
    mm = dist(selected["world_m"], result["world_m"])*1000
    require(mm <= .008 and close(mm, receipt["delta_mm"]), "world_point_disagrees")
    source = observation["current"]
    calls = [t["params"] for t in tx[2:]]
    args = dict(op="measure_current_reference_point", session_id=calls[0]["arguments"]["session_id"])
    photo = None
    for pos, (request, answer) in enumerate(zip(calls, rx[2:])):
        require(request["name"] == "human_eye_local_refine" and request["arguments"] == args,
                "unexpected_argument")
        blocks = answer["result"]["content"]
        require(not answer["result"]["isError"] and len(blocks) == (2-pos), "m6_failed")
        text = json.loads(blocks[0]["text"])
        no_authority(text)
        require(text["binding_sha256"] == live["binding_sha256"]
                and text["source_sha256"] == source["source"]["sha256"]
                and text["geometry_sha256"] == source["geometry_sha256"]
                and text["image_sha256"] == source["views"]["front"]["file"]["sha256"]
                and text["oblique_sha256"] == source["views"]["oblique"]["file"]["sha256"]
                and text["full_resolution"] == source["views"]["front"]["full_resolution"]
                and text["frame"] == source["frame"] and text["units_m"] == source["units_m"]
                and text["region_xyxy_px"] == live["selection"], "m6_wrong_registration")
        if pos == 0:
            require(text["status"] == "photo_ready" and blocks[1]["type"] == "image"
                    and blocks[1]["mimeType"] == "image/png"
                    and base64.b64decode(blocks[1]["data"], validate=True) ==
                    fetch(source["views"]["front"]["file"]), "m6_wrong_photo")
            photo = text["photo_ref"]
            require(photo and photo != json.loads(unpack(live["rpc"][0])["text"])["photo_ref"],
                    "producer_photo_reused")
            args.update(photo_ref=photo, pixel=selected["pixel"])
        else:
            require(text["status"] == "observed" and all(result[k] == text[k] for k in result),
                    "receipt_fields_changed")
    native = {}
    for view in ("front", "oblique"):
        a, b = selected[view], result[view]
        require(a["triangle"] == b["triangle"] == selected["triangle"]
                and dist(a["pixel"], b["pixel"]) <= 1.e-5
                and abs(a["depth_m"]-b["depth_m"])*1000 <= .008
                and 0 <= b["native_hit_error_mm"] <= .008, "m6_ray")
        native[view] = b["native_hit_error_mm"]
    return dict(status=receipt["status"], calls=2, delta_mm=mm, native_errors_mm=native)


def run(root, consumer, seals):
    freeze = read(root/"FROZEN.json")
    lock = read(root/"K"/"LOCK.json")
    generation = read(root/"K"/"GENERATION.json")
    require(unpack(generation["lock"]) == lock and lock["installation"] == freeze["installation"],
            "different_installation")
    for pin in freeze["code"]+lock["source_codes"]:
        fetch(pin)
    checks = read(root/"K"/"RUN.json")
    receipt = read(consumer/"K_RECEIPT_LOCK.json")
    require(receipt["lock"] == digest((consumer/"K_LOCK.json").read_bytes()), "consumer_lock_changed")
    for name, sha in seals.items():
        pinned(consumer/name, sha)
    for row in receipt["rows"]:
        folder = consumer/"engineering"/row["case"]
        summary = json.loads(pinned(folder/"SUMMARY.json", row["summary"]))
        pinned(folder/"RECEIVED.json", row["received"])
        fetch(summary["m4_receipts"]["seal"])
        close_info = summary["closed"]
        require(summary["status"] == "passed" and row["exit"] == close_info["exit_code"] == 0
                and close_info["process_reaped"] and not close_info["forced"] and summary["source_unchanged"]
                and not close_info["released_port"]["any_listener"], "unclean_consumer")
    require([r["case"] for r in receipt["rows"]] == lock["names"], "wrong_matrix")
    shapes = unpack(generation["draw"])
    reports = {}
    for name in CASES:
        dev = name == DEV
        case = root if dev else root/"K"/name
        if not dev:
            require(unpack(checks[name])["code"] == 0, "failed_exit")
        box = (freeze if dev else lock)["region"]
        plan = read(case/"PLAN.json")
        require(plan["region"] == box and unpack(plan["binding"])["installation"] == lock["installation"],
                "wrong_owner_install")
        obs, live = check_seal(case/"live"/"primary", plan["binding"], box)
        mesh, cameras, host_stats = host(case, obs, live)
        item = audit(obs, obs["current"], mesh, cameras, shapes.get(name))
        home = consumer/"engineering"/name
        repeat, same = check_seal(home/"m4_actual", plan["binding"], box)
        require(obs == repeat and (same["binding"] is None or
                same["binding"]["identity"]["document_epoch"] != live["binding"]["identity"]["document_epoch"]),
                "separate_owner")
        require((home/"m4_actual"/"OBSERVATION.json").read_bytes() ==
                (case/"live"/"primary"/"OBSERVATION.json").read_bytes(), "different_output")
        consumer_stats = m6_wire(home, repeat, same)
        r1 = root/"r1"/("dev" if dev else name)
        second = read(r1/"PLAN.json")
        require(second["region"] == box and unpack(second["binding"])["installation"] ==
                read(root/"r1"/"RECHECK_LOCK.json")["installation"], "wrong_r1_install")
        final, new_live = check_seal(r1/"live"/"primary", second["binding"], box)
        require(final == obs and (r1/"live"/"primary"/"OBSERVATION.json").read_bytes() ==
                (case/"live"/"primary"/"OBSERVATION.json").read_bytes(), "r1_changed")
        _, _, second_stats = host(r1, final, new_live)
        reports[name] = dict(optics=item, owner=host_stats, same_document_consumer=consumer_stats,
                             restricted_owner=second_stats, exact_observation_readback=True)
    return dict(schema="m4.focus.audited.v1", cases=reports, all_face_rays=sum(
        row["optics"]["all_face_rays"] for row in reports.values()), authority=False)


if __name__ == "__main__":
    # Consumer pins are copied from the independently supplied receipts.
    m4, m6, seals_file, output = (Path(s).resolve() for s in sys.argv[1:])
    report = run(m4, m6, read(seals_file))
    if output.exists():
        require(read(output) == report, "audit_not_reproduced")
    else:
        with output.open("xb") as stream:
            stream.write(as_bytes(report))
    print(json.dumps(dict(cases=len(report["cases"]), rays=report["all_face_rays"],
                          sha256=digest(output.read_bytes()))))
