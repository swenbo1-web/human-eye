"""Private launcher. v3 accepts one menu-bound label after the actual photograph."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
RELEASE = HERE / "BINDING.json"
MODE = "current_surface_focus"
ASSISTED = {"m4.current_registration.v3": "assisted_horizontal", "m4.current_registration.v4": "assisted_grid"}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def pin(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=digest(data))


def check(ref):
    path = Path(ref["path"])
    need(path.is_absolute() and path.stat().st_size == ref["bytes"], "file_missing")
    data = path.read_bytes()
    need(digest(data) == ref["sha256"], "file_changed")
    return data


def put(path, body):
    with path.open("xb") as stream:
        stream.write(canonical(body))
    return pin(path)


def unique(pairs):
    value = dict(pairs)
    need(len(value) == len(pairs), "duplicate_key")
    return value


def region(data, size):
    need(0 < len(data) <= 4096, "box_only")
    value = json.loads(data.decode("utf8"), object_pairs_hook=unique)
    need(type(value) is dict and set(value) == {"region_xyxy_px"}, "box_only")
    box = value["region_xyxy_px"]
    need(type(box) is list and len(box) == 4 and all(
        type(v) in (int, float) and 0 <= v <= size[k % 2] and math.isfinite(v)
        for k, v in enumerate(box)) and all(box[k+2]-box[k] >= 1 for k in (0, 1)), "invalid_box")
    return box


def check_binding(binding_sha):
    raw = RELEASE.read_bytes()
    need(digest(raw) == binding_sha, "release_changed")
    spec = json.loads(raw)
    need(spec["schema"] == "m4.current_focus_owner.v1" and
         pin(__file__) == spec["reader"], "invalid_owner")
    reg = json.loads(check(spec["registration"]))
    need(reg["current"]["source"]["sha256"] == spec["source_sha256"], "invalid_source")
    info = json.loads(check(spec["installation"]))
    site = Path(info["installation"]).resolve()
    need(site.is_dir() and len(info["members"]) == info["installed"], "invalid_site")
    check(info["wheel"])
    for entry in info["members"]:
        f = (site / entry["path"]).resolve()
        need(f.is_relative_to(site) and digest(f.read_bytes()) == entry["sha256"], "invalid_module")
    return spec, reg["current"], info, site


def open_channel(parts, current, port, out):
    spec, src, info, site = parts
    sys.path.insert(0, str(site))
    from human_eye_plugin.current_surface_focus import CurrentSurfaceFocus
    from human_eye_plugin.production_server import construct_live_service
    from human_eye_plugin.runtime_identity import runtime_identity
    identity = runtime_identity()
    need(identity["source_sha256"] == info["source_sha256"]
         and identity["source_kind"] == "installed_distribution"
         and identity["distribution_version"] == info["version"], "wrong_installation")
    need(current.suffix.lower() == ".blend" and current.stat().st_size == src["source"]["bytes"]
         and pin(current)["sha256"] == spec["source_sha256"], "wrong_current_file")
    channel = CurrentSurfaceFocus(spec["registration"], source_sha256=spec["source_sha256"],
                                  current_file=current)
    config = out / "OWNER.json"
    put(config, dict(schema_version="1.0", enabled=True, project_root=str(site),
                     state_file="state.json", audit_file="audit.jsonl", request_budget_s=15.,
                     blender=dict(host="127.0.0.1", port=port, timeout_s=12.)))
    return construct_live_service(config), channel


def call(server, root, n, args, want_png=None):
    tx = dict(jsonrpc="2.0", id=n, method="tools/call",
              params=dict(name="human_eye_scene_observe", arguments=args))
    start = time.perf_counter_ns()
    answer = server.handle_jsonrpc_message(tx)
    wait = time.perf_counter_ns() - start
    result = answer["result"]
    blocks = result["content"]
    images = [base64.b64decode(b["data"], validate=True) for b in blocks[1:]]
    put(root / ("RPC_%02d.json" % n),
        dict(tx=tx, text=blocks[0]["text"], isError=result["isError"], elapsed_ns=wait,
             images=[dict(sha256=digest(raw), bytes=len(raw)) for raw in images],
             canonical_reply_sha256=digest(canonical(answer))))
    body = json.loads(blocks[0]["text"])
    need(not result["isError"], body.get("error", "rejected"))
    need(answer["id"] == n and blocks[0]["type"] == "text" and
         all(b["type"] == "image" and b["mimeType"] == "image/png" for b in blocks[1:]) and
         images == ([] if want_png is None else [check(want_png)]), "wrong_image")
    need(body["read_only"] is True and body["result_kind"] == MODE and body["writes"] == 0
         and body["geometry_edit_authorized"] is False and body["execution_authority"] is False
         and body["new_render"] is False, "invalid_observation")
    return body, wait


def _read_choice(out, menu):
    print(json.dumps(dict(photo_rpc=pin(out / "RPC_01.json"))), flush=True)
    raw = sys.stdin.buffer.readline(4097)
    need(0 < len(raw) <= 4096 and raw.endswith(b"\n"), "invalid_choice_frame")
    reply = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    from human_eye_plugin.assisted_focus import selection
    return reply, selection(menu, reply)


def observe(parts, current, port, out, box, *, assisted=False):
    spec, src, _, _ = parts
    source = pin(current)
    svc, channel = open_channel(parts, current, port, out)
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
    try:
        session = "m4-owner-" + uuid.uuid4().hex
        server = LiveSpatialMCPServer(svc, session, current_surface_focus=channel)
        front = src["views"]["front"]
        photo, t1 = call(server, out, 1, dict(include_image=True, query=dict(mode=MODE)), front["file"])
        need(photo["image_sha256"] == front["file"]["sha256"] and
             photo["size_px"] == front["full_resolution"], "wrong_photo")
        ref = photo["photo_ref"]
        query = dict(mode=MODE, photo_ref=ref, region_xyxy_px=box)
        need(assisted == ("menu" in photo), "wrong_focus_registration")
        choice = {}
        if assisted:
            started = time.perf_counter_ns()
            menu = photo["menu"]
            need(canonical(menu["region_xyxy_px"]) == canonical(box), "wrong_menu_box")
            choice, pick = _read_choice(out, menu)
            wait_ns = time.perf_counter_ns() - started
            query.update(choice)
        body, t2 = call(server, out, 2, dict(include_image=False, query=query))
        need(body["region_xyxy_px"] == box and body["photo_ref"] == ref, "wrong_request")
        if body["status"] == "observed":
            start = time.perf_counter_ns()
            live = channel.handoff(body["evidence_ref"], session_id=session, region_xyxy_px=box, **choice)
            t3 = time.perf_counter_ns() - start
            obs = live.pop("observation")
            need(digest(canonical(obs)) == live["evidence_sha256"] == body["evidence_sha256"]
                 and digest(canonical(live["binding"])) == live["binding_sha256"] and
                 obs["current"] == src and obs["registration"] == spec["registration"] and
                 obs["request"] == dict(region_xyxy_px=box) and obs["point"] == body["point"]
                 and obs["point"]["role"] == "primary", "handoff_mismatch")
        else:
            need(body["status"] == "unknown" and body["point"] is None and
                 "evidence_ref" not in body, "invalid_unknown")
            obs = dict(schema="m4.current_surface_focus.v1", status="unknown", point=None,
                       reason=body["reason"], request=dict(region_xyxy_px=box), current=src,
                       registration=spec["registration"], read_only=True, writes=0,
                       geometry_edit_authorized=False, execution_authority=False)
            live = dict(binding=None, binding_sha256=None, evidence_sha256=None,
                        read_only=True, writes=0, geometry_edit_authorized=False)
            t3 = 0
            if assisted:
                obs["work"] = body["work"]
        if assisted:
            from human_eye_plugin.assisted_focus import check_line
            need(body["selection"] == pick, "different_assisted_selection")
            check_line(menu, pick, obs)
            live.update(selection_receipt=pick, decision_wait_ns=wait_ns)
        need(pin(current) == source and not (out/"state.json").exists(), "unexpected_change")
        live.update(source=source, host_port=port, registered_photo=front["file"],
                    elapsed_ns=dict(photo=t1, observation=t2, handoff=t3), selection=box,
                    tool_calls=2, request_mode="in_process_live_spatial_mcp",
                    session=session, new_render=False,
                    rpc=[pin(out / ("RPC_%02d.json" % n)) for n in (1, 2)])
        return obs, live
    finally:
        channel.close()
        svc.host.close()


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode, "use_isolated_python")
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--binding-sha256", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--current-file", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--assisted", action="store_true")
    args = parser.parse_args()
    started = time.perf_counter()
    need(1 <= args.port <= 65535 and args.current_file.is_absolute() and
         args.out.is_absolute(), "invalid_owner_arguments")
    parts = check_binding(args.binding_sha256)
    raw = sys.stdin.buffer.readline(4097) if args.assisted else sys.stdin.buffer.read(4097)
    box = region(raw, parts[1]["views"]["front"]["full_resolution"])
    reg = json.loads(check(parts[0]["registration"]))
    need(args.assisted == (reg["schema"] in ASSISTED) and
         (not args.assisted or (ASSISTED[reg["schema"]] == reg["focus_policy"] and
                               canonical(reg["region_xyxy_px"]) == canonical(box))), "wrong_focus_registration")
    out = args.out.resolve()
    out.mkdir(exist_ok=False)
    try:
        obs, live = observe(parts, args.current_file.resolve(strict=True), args.port, out, box,
                            assisted=args.assisted)
        check_binding(args.binding_sha256)
        observation = put(out / "OBSERVATION.json", obs)
        active = put(out / "LIVE.json", live)
        if obs["status"] == "observed":
            need(observation["sha256"] == live["evidence_sha256"], "wrong_evidence_digest")
        seal = put(out / "SEAL.json", dict(schema="m4.current_surface_focus.seal.v1",
                   method=pin(RELEASE), observation=observation, live=active, status=obs["status"],
                   registration=parts[0]["registration"], read_only=True, writes=0,
                   geometry_edit_authorized=False))
        print(json.dumps(dict(observation=observation, live=active, seal=seal, status=obs["status"],
                              elapsed_s=time.perf_counter()-started, writes=0, geometry_edit_authorized=False)))
    except Exception as exc:
        put(out / "REJECTED.json", dict(reason=str(exc)[:180], writes=0, geometry_edit_authorized=False))
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps(dict(rejected=str(exc)[:180], writes=0, geometry_edit_authorized=False)), file=sys.stderr)
        raise SystemExit(1)
