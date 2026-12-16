"""One invocation of the trusted owner. This file is never an MCP tool.

Only region_xyxy_px may originate in a user request. The owner already controls
the registered files, Python installation, two private services and a new output
directory. Do not expose this function as a JSON kwargs handler.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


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


def _method(binding_pin, box):
    owner = Path(binding_pin["path"]).resolve(strict=True)
    _require(owner.name == "BINDING.json", "bad_owner")
    spec = _decode(_read(binding_pin, owner))
    _require(spec["schema"] == "m4.current_focus_owner.v1", "unknown_owner")
    _read(spec["reader"], owner.with_name("reader.py"))
    current = _decode(_read(spec["registration"]))["current"]
    _require(spec["source_sha256"] == current["source"]["sha256"], "wrong_source")
    size = current["views"]["front"]["full_resolution"]
    _require(type(box) is list and len(box) == 4 and all(type(x) is int for x in box)
             and 0 <= box[0] < box[2] <= size[0] and 0 <= box[1] < box[3] <= size[1],
             "bad_half_open_box")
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


def _check_rpc(live, obs, out, box):
    _require(len(live["rpc"]) == 2, "rpc_count")
    ticket = None
    for num, ref in enumerate(live["rpc"], 1):
        row = _decode(_read(ref, out / ("RPC_%02d.json" % num)))
        query = dict(mode="current_surface_focus")
        if num == 2:
            query.update(photo_ref=ticket, region_xyxy_px=box)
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
            _require(ticket and body["image_sha256"] == photo["sha256"]
                     and row["images"] == [dict(bytes=photo["bytes"], sha256=photo["sha256"])],
                     "wrong_photo")
        else:
            _require(body["photo_ref"] == ticket and body["region_xyxy_px"] == box
                     and body["point"] == obs["point"] and body["status"] == obs["status"]
                     and body.get("evidence_sha256") == live["evidence_sha256"]
                     and bool(body.get("evidence_ref")) == (obs["status"] == "observed")
                     and body.get("reason") == obs.get("reason") and row["images"] == [], "wrong_selection")


def _consume(stdout, *, binding_pin, current_file, host_port, session_id, call_tool, out,
             region_xyxy_px, include_profile):
    """Private postcondition of review_current. Never accept uploaded receipts."""
    from human_eye_plugin.current_point_handoff import recheck_current_point

    spec, current = _method(binding_pin, region_xyxy_px)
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
    _check_rpc(live, obs, out, region_xyxy_px)
    return recheck_current_point(raw_obs, raw_live, observation_sha256=pins["observation"]["sha256"],
                                 live_sha256=pins["live"]["sha256"], host_port=host_port,
                                 region_xyxy_px=region_xyxy_px, session_id=session_id,
                                 call_tool=call_tool, include_profile=include_profile)


def review_current(*, binding_pin, current_file, host_port, session_id, call_tool, out,
                   region_xyxy_px, include_profile=False, python_executable=sys.executable):
    """Run once, using a private parent and the owner's own M6 tools/call callback.

    Return the M6 current-only decision. Setup errors and bad seals abort the
    call. Do not retry with an old receipt or substitute a point on failure.
    """
    _require(type(host_port) is int and 0 < host_port <= 65535 and callable(call_tool)
             and type(session_id) is str and session_id and type(include_profile) is bool,
             "invalid_owner_context")
    _require(all(Path(p).is_absolute() for p in (current_file, out, python_executable)), "absolute_paths")
    binding_pin = dict(binding_pin)
    spec, current = _method(binding_pin, region_xyxy_px)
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
    done = subprocess.run(cmd, input=_encode(dict(region_xyxy_px=box)) + b"\n",
                          capture_output=True, cwd=out.parent, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _require(done.returncode == 0, "reader_failed")
    with (out / "OWNER_STDOUT.json").open("xb") as stream:
        stream.write(done.stdout)
    _read(expected, source, 256 * 1024 * 1024)
    return _consume(done.stdout, binding_pin=binding_pin, current_file=source, host_port=host_port,
                    session_id=session_id, call_tool=call_tool, out=out,
                    region_xyxy_px=box, include_profile=include_profile)
