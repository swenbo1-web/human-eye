"""Operator-only current review on a caller-owned, already open Blender copy.

The legacy review() accepts a half-open image rectangle. assisted() binds a
trusted local callback to choose a single label on an owner-pinned rectangle.
The caller chooses the optional additional inspection and owns all paths,
registration, port, process lifetime and service credentials.
"""
import base64
import json
from pathlib import Path
import sys
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import joint
from reader import ASSISTED, check, need, pin, put, digest, canonical

OP = "measure_current_reference_point"
TOOL = "human_eye_local_refine"


def _inputs(binding_pin):
    spec = joint._decode(joint._read(binding_pin))
    reg = joint._decode(joint._read(spec["registration"]))
    fields = {"schema", "current", "files", "capture", "closed"}
    legacy = reg.get("schema") == "m4.current_registration.v1" and set(reg) == fields
    opt_in = (reg.get("schema") == "m4.current_registration.v2"
              and set(reg) == fields | {"focus_policy"}
              and reg["focus_policy"] == "horizontal_center")
    guided = (reg.get("schema") in ASSISTED
              and set(reg) == fields | {"focus_policy", "region_xyxy_px"}
              and reg["focus_policy"] == ASSISTED[reg["schema"]])
    need(spec["schema"] == "m4.current_focus_owner.v1" and (legacy or opt_in or guided),
         "invalid_registered_owner")
    current = reg["current"]
    need(current["source"]["sha256"] == spec["source_sha256"], "different_registration")
    return spec, current


def stage_workspace(binding_pin, directory):
    """Prepare the actual file to open. Never use a hard link to the source."""
    path = Path(directory)
    need(path.is_absolute() and not path.is_symlink(), "absolute_private_workspace_required")
    path = path.parent.resolve(strict=True)/path.name
    _, current = _inputs(binding_pin)
    path.mkdir(exist_ok=False)
    (path/"delivery").mkdir()
    copies = {"input.blend": current["source"]}
    copies.update({role+".png": current["views"][role]["file"] for role in ("front", "oblique")})
    for name, original in copies.items():
        with (path/name).open("xb") as stream:
            stream.write(check(original))
    return pin(path/"input.blend")


def _copy(root, name, original):
    f = root/name
    need(f.resolve(strict=True) == f and f.is_file() and not f.samefile(original["path"]),
         "independent_copy_required")
    item = dict(original, path=str(f))
    check(item)
    return item


def _site(spec):
    info = joint._decode(joint._read(spec["installation"]))
    root = Path(info["installation"]).resolve(strict=True)
    check(info["wheel"])
    members = {r["path"]: r["sha256"] for r in info["members"]}
    need(len(members) == info["installed"] == len(info["members"]), "invalid_installation")
    for rel, sha in {**members, **info["package_data"]}.items():
        f = (root/rel).resolve(strict=True)
        need(f.is_relative_to(root) and digest(f.read_bytes()) == sha, "invalid_runtime")
    sys.path.insert(0, str(root))
    joint._check_site(spec)
    return info


def registered_preview(binding_pin, region_xyxy_px):
    """Verify a static v4 registration without opening a socket or issuing a ticket."""
    need(sys.flags.isolated and sys.dont_write_bytecode, "use_isolated_python")
    spec, source = joint._method(binding_pin, region_xyxy_px, assisted=True)
    _site(spec)
    from human_eye_plugin.assisted_focus import GRID_POLICY
    from human_eye_plugin.current_surface_focus import CurrentSurfaceFocus
    focus = CurrentSurfaceFocus(spec["registration"], source_sha256=spec["source_sha256"],
                                current_file=source["source"]["path"])
    try:
        _, current, _, _, policy = focus._load(verify_files=True)
        need(policy == GRID_POLICY and current == source, "prepared_grid_required")
        return current, joint._read(current["views"]["front"]["file"], limit=4_194_304)
    finally:
        focus.close()


def _configuration(root, current, info, box, port, session):
    source = _copy(root, "input.blend", current["source"])
    delivery = root/"delivery"
    need(delivery.resolve(strict=True) == delivery and delivery.is_dir() and not any(delivery.iterdir()),
         "fresh_delivery_required")
    settings = {k: current[k] for k in ("object_name", "frame", "geometry_sha256",
                                        "appearance_sha256", "units_m", "skin_material_slots")}
    settings.update(region_xyxy_px=box, views={})
    for role in ("front", "oblique"):
        view = current["views"][role]
        need(view.get("crop") is None, "full_views_required")
        settings["views"][role] = dict(file=_copy(root, role+".png", view["file"]),
            **{k: view[k] for k in ("world_camera", "scale", "full_resolution")})
    return dict(schema_version="1.0", enabled=True, observe_on_prompt=False,
        project_root=info["installation"], expected_identity=dict(source_sha256=info["source_sha256"]),
        state_file=str(root/"STATE.json"), audit_file=str(root/"AUDIT.jsonl"), request_budget_s=25.,
        blender=dict(host="127.0.0.1", port=port, timeout_s=20.),
        local_refine=dict(workspace=str(root), input_blend=source["path"], input_sha256=source["sha256"],
                          output_root=str(delivery), registration={}, session_id=session, current_reference=settings))


def review(*, binding_pin, workspace, host_port, region_xyxy_px, include_profile=False, session_id=None):
    """One selection and zero, two or at most ten independent current-tool calls."""
    return _review(binding_pin=binding_pin, workspace=workspace, host_port=host_port, session_id=session_id,
                   region_xyxy_px=region_xyxy_px, include_profile=include_profile, choose=None)


def assisted(choose):
    """Adapt a trusted choose(menu, original_png_bytes) callback to review_region."""
    need(callable(choose), "missing_selector")

    class AssistedOwner:
        @staticmethod
        def review(*, binding_pin, workspace, host_port, region_xyxy_px, include_profile=False, session_id=None):
            return _review(binding_pin=binding_pin, workspace=workspace, host_port=host_port,
                           session_id=session_id, region_xyxy_px=region_xyxy_px,
                           include_profile=include_profile, choose=choose)

    return AssistedOwner()


def _review(*, binding_pin, workspace, host_port, region_xyxy_px, include_profile, session_id, choose):
    need(sys.flags.isolated and sys.dont_write_bytecode, "use_isolated_python")
    need(type(host_port) is int and 0 < host_port < 65536 and type(include_profile) is bool,
         "invalid_owner_settings")
    session = "current-"+uuid4().hex if session_id is None else session_id
    need(type(session) is str and session, "private_session_required")
    root = Path(workspace)
    need(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(), "private_workspace")
    for child in ("OWNER.json", "STATE.json", "AUDIT.jsonl", "M6.json", "PROFILE.json", "m4_actual"):
        need(not (root/child).exists() and not (root/child).is_symlink(), "fresh_workspace_required")
    spec, source = joint._method(binding_pin, region_xyxy_px, assisted=choose is not None)
    info = _site(spec)
    box = list(region_xyxy_px)
    config = _configuration(root, source, info, box, host_port, session)
    config_file = root/"OWNER.json"
    put(config_file, config)
    from human_eye_plugin.production_server import construct_live_service
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer

    service = server = None
    rows = []
    called = 0

    def rpc(method, params):
        tx = dict(jsonrpc="2.0", method=method, id=len(rows)+1, params=params)
        response = server.handle_jsonrpc_message(tx)
        need(response["id"] == tx["id"] and "result" in response, "rpc_error")
        value = response["result"]
        receipt = dict(request=tx, result_sha256=digest(canonical(value)))
        if method == "tools/call":
            blocks = value["content"]
            need(1 <= len(blocks) <= 2 and blocks[0]["type"] == "text", "unexpected_blocks")
            receipt["text"] = blocks[0]["text"]
            if len(blocks) == 2:
                picture = blocks[1]
                photo = source["views"]["front"]["file"]
                need(picture["type"] == "image" and picture["mimeType"] == "image/png"
                     and base64.b64decode(picture["data"], validate=True) == check(photo), "different_photo")
                receipt["photo_sha256"] = photo["sha256"]
        rows.append(receipt)
        return value

    def call_tool(name, args):
        nonlocal service, server, called
        need(name == TOOL and args["op"] == OP and args["session_id"] == session
             and set(args) == ({"op", "session_id"} if called % 2 == 0
                               else {"op", "session_id", "photo_ref", "pixel"})
             and called < (10 if include_profile else 2), "outside_current_review")
        if server is None:
            service = construct_live_service(config_file)
            server = LiveSpatialMCPServer(service, default_session_id=session)
            identity = rpc("initialize", {})["_meta"]["human_eye"]
            need(identity["source_kind"] == "installed_distribution"
                 and identity["source_sha256"] == info["source_sha256"]
                 and identity["distribution_version"] == info["version"], "different_service")
            tools = {t["name"]: t for t in rpc("tools/list", {})["tools"]}
            need("human_eye_transform" not in tools and OP in json.dumps(tools[TOOL]),
                 "not_current_measurement")
        called += 1
        return rpc("tools/call", dict(name=name, arguments=args))

    try:
        result = joint.review_current(binding_pin=binding_pin, current_file=root/"input.blend",
                    host_port=host_port, session_id=session, call_tool=call_tool, out=root/"m4_actual",
                    region_xyxy_px=box, include_profile=include_profile, choose=choose)
    finally:
        if service is not None:
            service.host.close()
        put(root/"M6.json", dict(transport="in_process_live_spatial_mcp", calls=called, records=rows))
    _copy(root, "input.blend", source["source"])
    need(not (root/"STATE.json").exists() and not any((root/"delivery").iterdir())
         and result["writes"] == 0 and result["geometry_edit_authorized"] is False, "unexpected_write")
    put(root/"PROFILE.json", result)
    return result
