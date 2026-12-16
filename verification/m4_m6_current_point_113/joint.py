"""One invocation of the trusted owner. This file is never an MCP tool.

Only region_xyxy_px and an optional menu-bound choice may be user input. The owner controls
the registered files, Python installation, two private services and a new output
directory. Do not expose this function as a JSON kwargs handler.
"""
import base64
from concurrent.futures import Future
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread


def _require(ok, code):
    if not ok:
        raise ValueError(code)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate_key")
    return obj


def _decode(raw):
    obj = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    _require(type(obj) is dict, "not_an_object")
    _encode(obj)  # also rejects non-finite JSON numbers
    return obj


def _read(pin, expected=None, limit=256 * 1024):
    _require(type(pin) is dict and set(pin) == {"path", "bytes", "sha256"}
             and type(pin["bytes"]) is int and 0 < pin["bytes"] <= limit, "bad_pin")
    p = Path(pin["path"])
    _require(p.is_absolute() and (expected is None or
             p == expected and expected.resolve(strict=True) == expected), "wrong_pin_path")
    with p.open("rb") as stream:
        raw = stream.read(pin["bytes"] + 1)
    _require(len(raw) == pin["bytes"] and _sha(raw) == pin["sha256"], "pin_changed")
    return raw


def _read_only(value):
    _require(value["geometry_edit_authorized"] is False
             and type(value["writes"]) is int and value["writes"] == 0, "not_read_only")


def _method(binding_pin, box, *, assisted=False):
    if __package__:
        from .reader import ASSISTED
    else:
        from reader import ASSISTED
    owner = Path(binding_pin["path"]).resolve(strict=True)
    _require(owner.name == "BINDING.json", "bad_owner")
    spec = _decode(_read(binding_pin, owner))
    _require(spec["schema"] == "m4.current_focus_owner.v1", "unknown_owner")
    _read(spec["reader"], owner.with_name("reader.py"))
    registration = _decode(_read(spec["registration"]))
    current = registration["current"]
    _require(spec["source_sha256"] == current["source"]["sha256"], "wrong_source")
    size = current["views"]["front"]["full_resolution"]
    _require(type(box) is list and len(box) == 4 and all(type(x) is int for x in box)
             and 0 <= box[0] < box[2] <= size[0] and 0 <= box[1] < box[3] <= size[1],
             "bad_half_open_box")
    _require(assisted == (registration.get("schema") in ASSISTED),
             "selector_registration_mismatch")
    if assisted:
        _require(registration["focus_policy"] == ASSISTED[registration["schema"]]
                 and _encode(registration["region_xyxy_px"]) == _encode(box), "different_assisted_region")
    return spec, current


def _check_site(spec):
    from human_eye_plugin import current_point_handoff
    from human_eye_plugin.runtime_identity import runtime_identity

    info = _decode(_read(spec["installation"]))
    identity = runtime_identity()
    package = Path(info["installation"]).resolve(strict=True)
    _require(Path(current_point_handoff.__file__).resolve().parents[1] == package
             and identity["source_kind"] == "installed_distribution"
             and identity["distribution_version"] == info["version"]
             and identity["source_sha256"] == info["source_sha256"], "different_receiver")


def _check_mcp_bytes(row, n, raw_photo=None):
    blocks = [dict(type="text", text=row["text"])]
    if raw_photo is not None:
        blocks.append(dict(type="image", mimeType="image/png",
                           data=base64.b64encode(raw_photo).decode("ascii")))
    envelope = dict(jsonrpc="2.0", id=n, result=dict(content=blocks, isError=False))
    _require(_sha(_encode(envelope)) == row["canonical_reply_sha256"], "changed_mcp_bytes")


def _choose(header, out, view, box, choose, policy="assisted_horizontal"):
    """Only the clean menu and actual registered PNG reach the callback."""
    from human_eye_plugin.assisted_focus import menu_for, selection

    frame = _decode(header)
    _require(set(frame) == {"photo_rpc"}, "unexpected_reader_prompt")
    rpc_pin = frame["photo_rpc"]
    row = _decode(_read(rpc_pin, out/"RPC_01.json"))
    args = dict(include_image=True, query=dict(mode="current_surface_focus"))
    expected = dict(jsonrpc="2.0", id=1, method="tools/call",
                    params=dict(name="human_eye_scene_observe", arguments=args))
    _require(row["isError"] is False and _encode(row["tx"]) == _encode(expected), "wrong_photo_rpc")
    body = _decode(row["text"].encode("utf8"))
    _read_only(body)
    raw = _read(view["file"], limit=4_194_304)
    _check_mcp_bytes(row, 1, raw)
    menu = menu_for(body["photo_ref"], _sha(raw), box, policy=policy)
    _require(body["status"] == "observed" and body["image_source"] == "registered_current_front"
             and body["read_only"] is True and body["execution_authority"] is False
             and body["new_render"] is False and body["size_px"] == view["full_resolution"]
             and body["image_sha256"] == _sha(raw) and _encode(body["menu"]) == _encode(menu),
             "wrong_assisted_menu")
    # Hand over a copy. Even a callback that mutates it cannot redefine the menu.
    answer = choose(_decode(_encode(menu)), raw)
    pick = selection(menu, answer)
    return dict(photo_rpc=rpc_pin, menu=menu, pick=pick,
                reply=dict(menu_id=pick["menu_id"], choice=pick["choice"]))


def _bounded(callback, seconds):
    future = Future()

    def run():
        try:
            future.set_result(callback())
        except BaseException as exc:
            future.set_exception(exc)

    Thread(target=run, daemon=True).start()
    return future.result(timeout=seconds)


def _guided_run(cmd, out, encoded, view, box, choose, policy):
    """Wait outside the live tool request. No implicit centre or second try."""
    with subprocess.Popen([*cmd, "--assisted"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=out.parent,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        try:
            process.stdin.write(encoded)
            process.stdin.flush()
            header = _bounded(lambda: process.stdout.readline(4097), 30)
            _require(0 < len(header) <= 4096 and header.endswith(b"\n"), "bad_reader_prompt")
            decision = _bounded(lambda: _choose(header, out, view, box, choose, policy), 60)
            stdout, _ = process.communicate(input=_encode(decision["reply"])+b"\n", timeout=45)
            _require(process.returncode == 0, "reader_failed")
            return stdout, decision
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)


def _check_rpc(live, obs, out, box, decision=None):
    _require(len(live["rpc"]) == 2, "rpc_count")
    ticket = None
    for num, ref in enumerate(live["rpc"], 1):
        row = _decode(_read(ref, out / ("RPC_%02d.json" % num)))
        query = dict(mode="current_surface_focus")
        if num == 2:
            query.update(photo_ref=ticket, region_xyxy_px=box)
            if decision:
                query.update(decision["reply"])
        expected = dict(jsonrpc="2.0", id=num, method="tools/call",
                        params=dict(name="human_eye_scene_observe",
                                    arguments=dict(query=query, include_image=num == 1)))
        _require(_encode(row["tx"]) == _encode(expected) and row["isError"] is False, "wrong_rpc")
        body = _decode(row["text"].encode("utf8"))
        _read_only(body)
        _require(body["read_only"] is True and body["execution_authority"] is False
                 and body["result_kind"] == query["mode"] and body["new_render"] is False, "wrong_reply")
        if num == 1:
            ticket = body["photo_ref"]
            photo = live["registered_photo"]
            if decision:
                _require(ref == decision["photo_rpc"] and body["menu"] == decision["menu"],
                         "different_presented_photo")
            _require(ticket and body["image_sha256"] == photo["sha256"]
                     and row["images"] == [dict(bytes=photo["bytes"], sha256=photo["sha256"])],
                     "wrong_photo")
        else:
            if decision:
                from human_eye_plugin.assisted_focus import check_line, menu_policy
                _check_mcp_bytes(row, 2)
                _require(body["selection"] == live["selection_receipt"] == decision["pick"]
                         and body["focus_policy"] == menu_policy(decision["menu"])
                         and (obs["status"] == "observed" or body["work"] == obs["work"]),
                         "different_assisted_choice")
                check_line(decision["menu"], decision["pick"], obs)
            _require(body["photo_ref"] == ticket and body["region_xyxy_px"] == box
                     and body["point"] == obs["point"] and body["status"] == obs["status"]
                     and body.get("evidence_sha256") == live["evidence_sha256"]
                     and bool(body.get("evidence_ref")) == (obs["status"] == "observed")
                     and body.get("reason") == obs.get("reason") and row["images"] == [], "wrong_selection")


def _consume(stdout, *, binding_pin, current_file, host_port, session_id, call_tool, out,
             region_xyxy_px, include_profile, decision=None):
    """Private postcondition of review_current. Never accept uploaded receipts."""
    from human_eye_plugin.current_point_handoff import recheck_current_point

    spec, current = _method(binding_pin, region_xyxy_px, assisted=decision is not None)
    _require(0 < len(stdout) <= 16384, "bad_stdout")
    pins = _decode(stdout)
    _read_only(pins)
    seal = _decode(_read(pins["seal"], out / "SEAL.json"))
    _require(seal["schema"] == "m4.current_surface_focus.seal.v1"
             and seal["method"] == binding_pin and seal["registration"] == spec["registration"]
             and seal["observation"] == pins["observation"] and seal["live"] == pins["live"], "wrong_seal")
    raw_obs = _read(pins["observation"], out / "OBSERVATION.json")
    raw_live = _read(pins["live"], out / "LIVE.json")
    obs, live = _decode(raw_obs), _decode(raw_live)
    for value in (seal, obs, live):
        _read_only(value)
        _require(value["read_only"] is True, "not_a_read")
    _require(obs["status"] == pins["status"] == seal["status"]
             and obs["request"] == dict(region_xyxy_px=region_xyxy_px)
             and obs["registration"] == spec["registration"] and obs["current"] == current
             and live["host_port"] == host_port and live["selection"] == region_xyxy_px
             and live["source"] == dict(current["source"], path=str(current_file))
             and live["registered_photo"] == current["views"]["front"]["file"]
             and live["new_render"] is False and live["tool_calls"] == 2
             and live["request_mode"] == "in_process_live_spatial_mcp", "wrong_context")
    if obs["status"] == "observed":
        binding = live["binding"]
        _require(_sha(_encode(binding)) == live["binding_sha256"]
                 and live["evidence_sha256"] == pins["observation"]["sha256"]
                 and binding["source_sha256"] == current["source"]["sha256"]
                 and binding["source_bytes"] == current["source"]["bytes"]
                 and binding["identity"]["document_epoch"] and binding["identity"]["object_instances"]
                 and type(binding["mesh_instance"]) is int, "unbound_observation")
    else:
        _require(obs["status"] == "unknown" and obs["point"] is None and live["binding"] is None
                 and live["binding_sha256"] is None and live["evidence_sha256"] is None, "invalid_unknown")
    _check_rpc(live, obs, out, region_xyxy_px, decision)
    return recheck_current_point(raw_obs, raw_live, observation_sha256=pins["observation"]["sha256"],
                                 live_sha256=pins["live"]["sha256"], host_port=host_port,
                                 region_xyxy_px=region_xyxy_px, session_id=session_id,
                                 call_tool=call_tool, include_profile=include_profile)


def review_current(*, binding_pin, current_file, host_port, session_id, call_tool, out,
                   region_xyxy_px, include_profile=False, python_executable=sys.executable, choose=None):
    """Run once, using a private parent and the owner's own M6 tools/call callback.

    Return the M6 current-only decision. Setup errors and bad seals abort the
    call. Do not retry with an old receipt or substitute a point on failure.
    """
    _require(type(host_port) is int and 0 < host_port <= 65535 and callable(call_tool)
             and type(session_id) is str and session_id and type(include_profile) is bool,
             "invalid_owner_context")
    _require(all(Path(p).is_absolute() for p in (current_file, out, python_executable)), "absolute_paths")
    binding_pin = dict(binding_pin)
    _require(choose is None or callable(choose), "invalid_selector")
    spec, current = _method(binding_pin, region_xyxy_px, assisted=choose is not None)
    box = list(region_xyxy_px)
    _check_site(spec)
    source = Path(current_file).resolve(strict=True)
    _require(source.suffix.lower() == ".blend" and source != Path(current["source"]["path"]).resolve()
             and not source.samefile(current["source"]["path"]), "private_copy_required")
    expected = dict(current["source"], path=str(source))
    _read(expected, source, 256 * 1024 * 1024)
    out = Path(out)
    _require(not out.exists() and not out.is_symlink() and out.name not in ("", ".."), "fresh_output_required")
    out = out.parent.resolve(strict=True) / out.name
    cmd = [str(Path(python_executable).resolve(strict=True)), "-IB", spec["reader"]["path"],
           "--binding-sha256", binding_pin["sha256"], "--port", str(host_port),
           "--current-file", str(source), "--out", str(out)]
    encoded = _encode(dict(region_xyxy_px=box)) + b"\n"
    decision = None
    if choose is None:
        done = subprocess.run(cmd, input=encoded, capture_output=True, cwd=out.parent, timeout=60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _require(done.returncode == 0, "reader_failed")
        stdout = done.stdout
    else:
        policy = _decode(_read(spec["registration"]))["focus_policy"]
        stdout, decision = _guided_run(cmd, out, encoded, current["views"]["front"], box, choose, policy)
    with (out / "OWNER_STDOUT.json").open("xb") as stream:
        stream.write(stdout)
    _read(expected, source, 256 * 1024 * 1024)
    return _consume(stdout, binding_pin=binding_pin, current_file=source, host_port=host_port,
                    session_id=session_id, call_tool=call_tool, out=out,
                    region_xyxy_px=box, include_profile=include_profile, decision=decision)
