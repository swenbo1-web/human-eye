"""Audit a closed combined-package development run, without a service."""
from base64 import b64encode
from io import BytesIO
import json
from math import dist
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import as_bytes, check_seal, digest, fetch, no_authority, read, unpack
from joint_fixture import CAPTURE, MEASURE, REFINE, encode, path_hash
from optics import audit, Rays, require


def transport(root, site):
    rows = read(root/"WIRE.json")
    require(rows["eof"] and len(rows["records"]) == 12, "stdio_closure")
    pairs = {}
    images = 0
    for n, item in enumerate(rows["records"], 1):
        dest = root/("rpc-%02d" % n)
        tx = (dest/"TX.bin").read_bytes()
        rx = (dest/"RX.bin").read_bytes()
        if "png" in item:
            require(n in (3, 5, 7, 9, 11) and rx.count(b"<ORIGINAL_PNG_BASE64>") == 1, "image_slot")
            rx = rx.replace(b"<ORIGINAL_PNG_BASE64>", b64encode(fetch(item["png"])))
            images += 1
        require(digest(tx) == item["tx"] and digest(rx) == item["rx"]
                and len(tx) == item["tx_size"] and len(rx) == item["rx_size"], "stdio_bytes")
        a, b = json.loads(tx), json.loads(rx)
        require(n == a["id"] == b["id"] == item["id"], "stdio_order")
        pairs[n] = a, b["result"]
    identity = pairs[1][1]["_meta"]["human_eye"]
    require(identity["source_sha256"] == site["source_sha256"]
            and identity["source_kind"] == "installed_distribution"
            and identity["distribution_version"] == site["version"] and images == 5, "wrong_service")
    return pairs


def verify_host(root, plan, binding, wire, *, expected=15):
    templates = {r["pin"]["sha256"]: fetch(r["pin"]).decode() for r in plan["templates"]}
    seen = set()
    for i in range(1, expected+1):
        dest = root/("%02d" % i)
        req = read(dest/"REQUEST.json")
        record = read(dest/"SENT.json")
        script = templates[record["template"]].split("\n")
        script[1] = "_request = _json.loads(" + repr(encode(req).decode()) + ")"
        tx = encode(dict(type="execute_code", params=dict(code="\n".join(script))))
        rx = (dest/"RX.bin").read_bytes()
        require(digest(tx) == record["tx_sha256"] and len(tx) == record["tx_bytes"]
                and digest(rx) == record["rx_sha256"] and len(rx) == record["rx_bytes"]
                and record["ok"], "host_bytes")
        reply = json.loads(json.loads(rx)["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))
        require(req["id"] == reply["id"] and req["id"] not in seen, "host_request_id")
        seen.add(req["id"])
        body = reply["result"]
        if i <= 5:
            require(req["command"] == CAPTURE and body == binding and
                    req["params"]["document_path_sha256"] == path_hash(plan["current"]["path"]), "binding")
            continue
        action, result = wire[i-3]
        args = action["params"]["arguments"]
        public = json.loads(result["content"][0]["text"])
        spec = dict(req["params"]["spec"])
        spec.pop("deadline_ns")
        require(req["command"] == REFINE and spec.pop("pixel") == args.get("pixel")
                and spec["op"] == args["op"] == MEASURE and spec == plan["spec"]
                and all(public[k] == v for k, v in body.items()), "different_public_point")


def check(root):
    plan = read(root/"PLAN.json")
    before = read(root/"BEFORE.json")
    require(read(root/"AFTER.json") == dict(before, requests=15) and before["dirty"] is False
            and before["auto_save"] is False and b"Blender quit" in (root/"BLENDER.log").read_bytes(),
            "scene_changed")
    for item in ("current", "launcher", "fixture", "example"):
        fetch(plan[item])
    for label in ("BLENDER", "M6"):
        end = read(root/(label+"_CLOSED.json"))
        require(end["exit_code"] == 0 and not end["forced"]
                and (label == "M6" or end["pid"] == before["pid"]), "close")
    require(not (root/"STATE.json").exists() and not any((root/"delivery").iterdir()), "write")
    deploy = unpack(plan["owner"])
    installation = unpack(deploy["installation"])
    for row in installation["members"]:
        require(digest((Path(installation["installation"])/row["path"]).read_bytes()) == row["sha256"],
                "installed_member_changed")
    wire = transport(root, installation)
    return check_evidence(root, root, plan, before, installation, wire, profile=True)


def check_evidence(root, workspace, plan, before, installation, wire, *, profile):
    calls = 10 if profile else 2
    home = workspace/"m4_actual"
    pins = read(home/"OWNER_STDOUT.json")
    require(fetch(pins["seal"]) == (home/"SEAL.json").read_bytes(), "stdout_seal")
    seal = unpack(pins["seal"])
    require(all(pins[k] == seal[k] for k in ("live", "observation", "status")), "stdout_mismatch")
    obs, live = check_seal(home, plan["owner"], plan["spec"]["current_reference"]["region_xyxy_px"])
    binding = live["binding"]
    require(live["source"] == plan["current"] and live["host_port"] == read(root/"READY.json")["port"]
            and binding["mesh_instance"] == before["mesh"]
            and list(binding["identity"]["object_instances"].values()) == [str(before["obj"])],
            "wrong_scene")
    verify_host(root, plan, binding, wire, expected=5+calls)
    current = obs["current"]
    with np.load(BytesIO(fetch(current["native"])), allow_pickle=False) as data:
        arrays = {k: data[k] for k in data.files}
    for k, v in arrays.items():
        require(binding["arrays"][k] == dict(shape=list(v.shape), dtype=v.dtype.str,
                                             sha256=digest(v.tobytes())), "wrong_array")
    optics = audit(obs, current, arrays, binding["cameras"])
    answer = read(workspace/"PROFILE.json")
    no_authority(answer)
    require(answer["status"] == "confirmed_current_point"
            and answer["binding_sha256"] == live["binding_sha256"] == digest(as_bytes(binding))
            and answer["repair_direction"] == answer["historical_correspondence"] == "unknown"
            and ("profile" in answer) == profile
            and (not profile or answer["point"] == answer["profile"]["stations"][2]["point"]),
            "wrong_handoff")
    ray = {}
    for role, view in current["views"].items():
        cam, = [c for c in binding["cameras"] if c["world_camera"] == view["world_camera"]]
        ray[role] = Rays(arrays, view, cam["clip"])
    errors, native = [], []
    if profile:
        stations = answer["profile"]["stations"]
        require(len(stations) == 5 and len({tuple(s["point"]["pixel"]) for s in stations}) == 5,
                "distinct_stations")
        indexed = enumerate(stations)
    else:
        indexed = [(2, dict(origin="primary", point=answer["point"]))]
    for index, row in indexed:
        n = (4, 6, 2, 8, 10)[index]
        t1, photo = wire[n+1]
        t2, actual = wire[n+2]
        issue = json.loads(photo["content"][0]["text"])
        point = json.loads(actual["content"][0]["text"])
        p = row["point"]
        for tx, rx, value in ((t1, photo, issue), (t2, actual, point)):
            require(tx["method"] == "tools/call" and tx["params"]["name"] == "human_eye_local_refine"
                    and rx["isError"] is False and value["binding_sha256"] == live["binding_sha256"],
                    "untrusted_reply")
            no_authority(value)
        args = dict(session_id=plan["spec"]["session_id"], op=MEASURE)
        require(t1["params"]["arguments"] == args and
                t2["params"]["arguments"] == dict(args, photo_ref=issue["photo_ref"], pixel=p["pixel"])
                and issue["image_sha256"] == current["views"]["front"]["file"]["sha256"]
                and row["origin"] == ("primary" if index == 2 else "front_station")
                and p["pixel"] == obs["profile"]["stations"][index]["pixel"]
                and all(v == point[k] for k, v in p.items()), "point_selection")
        for role in ray:
            hit = ray[role].hit(p[role]["pixel"])
            face = p["triangle"]
            require(hit is not None and hit["face"] == face and
                    p["ordered_vertices"] == arrays["triangles"][face].tolist()
                    and p["loop_indices"] == arrays["triangle_loops"][face].tolist()
                    and p["material_slot"] == arrays["material_slots"][face]
                    and p["polygon"] == arrays["polygons"][face]
                    and dist(hit["w"], p["barycentric"]) <= 1e-7, "different_first_layer")
            errors.append(dist(hit["world"], p["world_m"])*1000)
            native.append(p[role]["native_hit_error_mm"])
    require(max(errors+native) <= .008, "point_error")
    stable = {k: v for k, v in answer.items() if k != "binding_sha256"}
    return dict(installed=installation["installed"], source=installation["source_sha256"],
                m4_calls=2, m6_calls=calls, host_calls=5+calls, complete_images=calls//2, first_layers=len(errors),
                independent_peak_mm=max(errors), host_peak_mm=max(native), primary_mm=answer["delta_mm"],
                optical_audit=optics, writes=0, observation=pins["observation"]["sha256"],
                normalized_profile_sha256=digest(as_bytes(stable)))


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1]).resolve()), sort_keys=True))
