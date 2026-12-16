"""Independently verify a saved local refinement without dispatching another write."""
from __future__ import annotations

from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory, mkdtemp
from time import perf_counter_ns
from typing import Any
from urllib.parse import quote

from .agent_hooks import StateLockTimeoutError, _atomic_write, _state_lock

_MAX_RECORD_BYTES = 128 * 1024
_MAX_BLEND_BYTES = 128 * 1024 * 1024
_MAX_EXECUTABLE_BYTES = 256 * 1024 * 1024
_TIMEOUT_S = 45.0
_SCHEMA = "human-eye-local-refine-delivery-v1"
_REOPEN_WORKER = Path(__file__).resolve().with_name("local_refine_reopen_worker.py")
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_FACTS = ("evaluated_geometry_sha256", "base_geometry_sha256", "shape_key_coordinate_sha256")
_LAST_STROKE_STATES = {"1/0": "accepted_draft", "1/1": "selected_last_stroke", "0/0": "original_source"}
_LAST_STROKE_CHECKS = {"last_stroke_relative_to_accepted", "accepted_key_coordinates",
                       "stroke_off_exact_accepted_draft", "other_shape_keys_unchanged",
                       "connected_resource_paths_unchanged"}
_SHADING_HELPER = _REOPEN_WORKER.with_name("local_refine_shading_native.py")
_SHADING_CHECKS = {"independent_blender_process", "same_registered_pose", "same_selected_shading",
                   "only_registered_corners_changed", "shading_off_exact_baseline",
                   "shading_restored_exact", "independent_existing_geometry_key"}


def _require(value, message):
    if not value:
        raise ValueError(message)


def _canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_data(items):
    result = {}
    for key, value in items:
        _require(key not in result, "delivery_record_duplicate_field")
        result[key] = value
    return result


def _bytes(path, limit):
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    _require(len(raw) <= limit, "delivery_record_too_large")
    return raw


def _decode(raw):
    result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_data)
    # Re-encoding rejects non-finite values regardless of their nesting depth.
    _canonical(result)
    _require(type(result) is dict, "delivery_record_object_required")
    return result


def _file_pin(path, limit):
    _require(path.is_file() and path.resolve() == path, "delivery_file_scope_or_type")
    with path.open("rb") as source:
        before = os.fstat(source.fileno())
        _require(0 < before.st_size <= limit, "delivery_file_size")
        digest = file_digest(source, "sha256").hexdigest()
        after = path.stat()
    keys = ("st_dev", "st_ino", "st_size", "st_mtime_ns")
    _require(all(getattr(before, key) == getattr(after, key) for key in keys),
             "delivery_file_changed_while_reading")
    return {"sha256": digest, "bytes": after.st_size, "mtime_ns": after.st_mtime_ns}


def _colour_helper_identity(worker):
    helpers = ("local_refine_appearance_edit.py", "local_refine_appearance_surface.py",
               "local_refine_shading_native.py", "local_refine_native.py")
    return {name: _file_pin(worker.with_name(name), _MAX_BLEND_BYTES)["sha256"] for name in helpers}


def _seconds_left(deadline):
    return max(0.0, (deadline - perf_counter_ns()) / 1e9)


def _bind_saved(spec, root):
    op = spec["operation_id"]
    path = root / ("lift-" + op + ".blend")
    record = path.with_suffix(".json")
    _require(record.is_file() and record.resolve() == record, "delivery_operation_receipt_unavailable")
    data = _bytes(record, _MAX_RECORD_BYTES)
    receipt = _decode(data)
    _require(set(receipt) == {"identity", "result"} and type(receipt["result"]) is dict,
             "delivery_commit_receipt_invalid")
    saved = receipt["result"]
    _require(saved.get("status") == "saved" and saved.get("operation_id") == op
             and saved.get("reopen") == "verification_pending"
             and saved.get("path") == str(path) and saved.get("object") == spec["registration"]["object_name"]
             and type(saved.get("saved_host_pid")) is int and saved["saved_host_pid"] > 0
             and type(saved.get("bytes")) is int and saved["bytes"] > 0,
             "delivery_commit_receipt_invalid")
    for key in (*_FACTS, "saved_sha256"):
        _require(type(saved.get(key)) is str and _SHA.fullmatch(saved[key]), "delivery_commit_digest_invalid")
    for key in ("preview_ref", "review_ref", "layer"):
        _require(type(saved.get(key)) is str and 0 < len(saved[key]) <= 128, "delivery_commit_reference_invalid")
    if "last_stroke" in saved:
        row = saved["last_stroke"]
        digests = ("accepted_shape_key_coordinate_sha256", "unchanged_shape_keys_sha256",
                   "connected_resource_paths_sha256")
        _require(type(row) is dict and saved.get("regional_draft") is True
                 and type(saved.get("selected_geometry_sha256")) is str
                 and _SHA.fullmatch(saved["selected_geometry_sha256"])
                 and type(saved.get("selected_preview_ref")) is str
                 and 0 < len(saved["selected_preview_ref"]) <= 128
                 and row.get("accepted_layer") == "Human Eye \u00b7 Local Lift"
                 and row.get("stroke_layer") == saved["layer"] == "Human Eye \u00b7 Last Stroke"
                 and row.get("relative_relationship") == "last_stroke_relative_to_accepted"
                 and row.get("default_weights") == [1, 1]
                 and row.get("weights_to_state") == _LAST_STROKE_STATES
                 and all(type(row.get(key)) is str and _SHA.fullmatch(row[key]) for key in digests),
                 "delivery_last_stroke_receipt_invalid")
    if ("shading_delivery" in saved) != ("eye_shading" in spec):
        raise ValueError("delivery_shading_session_mismatch")
    if ("colour_delivery" in saved) != ("skin_appearance" in spec):
        raise ValueError("delivery_colour_session_mismatch")
    identity = [spec["session_id"], op, saved["preview_ref"], saved["review_ref"], "save_copy_and_reopen"]
    _require(sha256(_canonical(identity)).hexdigest() == receipt["identity"], "delivery_operation_session_mismatch")
    return path, saved, {"receipt_file": str(record), "receipt_sha256": sha256(data).hexdigest(),
                         "identity": receipt["identity"]}


def _isolated_environment(profile):
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    for name in ("APPDATA", "LOCALAPPDATA", "BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS",
                 "BLENDER_USER_DATAFILES", "BLENDER_USER_EXTENSIONS", "TMP", "TEMP"):
        target = profile / name
        target.mkdir()
        env[name] = str(target)
    return env


def _inspect(path, saved, spec, executable, worker, folder):
    before = perf_counter_ns()
    subject = spec["registration"]
    requested = {"path": str(path), "object": saved["object"], "layer": saved["layer"],
                 "frame": subject["frame"], "units_m": subject["units_m"], "saved_host_pid": saved["saved_host_pid"],
                 **{key: saved[key] for key in _FACTS}}
    last_stroke = saved.get("last_stroke")
    if last_stroke is not None:
        requested.update(last_stroke=last_stroke, selected_geometry_sha256=saved["selected_geometry_sha256"])
    shading = saved.get("shading_delivery")
    if shading is not None:
        requested["shading"] = shading
    colour = saved.get("colour_delivery")
    if colour is not None:
        requested["colour"] = colour
    if "measurement" in spec:
        requested.update(measurement=spec["measurement"], registration=spec["registration"])
    output = folder / "READBACK.json"
    job = folder / "REQUEST.json"
    _atomic_write(job, requested)
    command = [str(executable), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
               str(path), "--python-exit-code", "73", "--python", str(worker), "--", str(job), str(output)]
    maximum = min(_TIMEOUT_S, _seconds_left(spec["deadline_ns"]))
    _require(maximum > 0.0, "delivery_verification_deadline")
    stderr = folder / "BLENDER.log"
    with TemporaryDirectory(prefix="profile-", dir=folder, ignore_cleanup_errors=True) as profile, stderr.open("xb") as log:
        env = _isolated_environment(Path(profile))
        # Blender starts with its own user paths and no socket or project scripts.
        child = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT, shell=False,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        forced = False
        try:
            child.wait(timeout=maximum)
        except subprocess.TimeoutExpired:
            forced = True
            child.kill()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.poll()
        lifecycle = {"pid": child.pid, "exit_code": child.returncode, "forced": forced,
                     "process_reaped": child.returncode is not None,
                     "duration_ns": perf_counter_ns() - before, "argv": command, "log": str(stderr)}
    lifecycle["private_profile_removed"] = not Path(profile).exists()
    _atomic_write(folder / "PROCESS.json", lifecycle)
    if forced or child.returncode != 0 or not output.is_file() or not lifecycle["private_profile_removed"]:
        reason = ("independent_reopen_cleanup_unverified" if not (
                    lifecycle["process_reaped"] and lifecycle["private_profile_removed"])
                  else "independent_reopen_timeout" if forced else "independent_reopen_worker_failed")
        return {"status": "verification_failed", "reason": reason, "process": lifecycle}
    out = _decode(_bytes(output, _MAX_RECORD_BYTES))
    expected_checks = {"independent_blender_process", "same_registered_pose", "same_selected_evaluated_mesh",
                       "same_named_key_coordinates", "live_named_key_is_editable", "zero_weight_exact_original",
                       "restored_weight_exact_candidate"}
    if last_stroke is not None:
        expected_checks |= _LAST_STROKE_CHECKS
    if shading is not None:
        expected_checks = _SHADING_CHECKS
    if colour is not None:
        from .local_refine_appearance_config import CHECKS

        expected_checks = CHECKS
    _require(out.get("pid") == child.pid and child.pid != saved["saved_host_pid"]
             and out.get("object") == saved["object"] and out.get("layer") == saved["layer"]
             and out.get("path") == str(path) and type(out.get("checks")) is dict
             and set(out["checks"]) == expected_checks, "delivery_worker_result_identity_mismatch")
    state = "verified" if all(out["checks"][name] is True for name in expected_checks) else "verification_failed"
    if state == "verified" and last_stroke is not None:
        evidence = out.get("last_stroke")
        digests = {"1/0": saved["selected_geometry_sha256"], "1/1": saved["evaluated_geometry_sha256"],
                   "0/0": saved["base_geometry_sha256"], "restored_1/1": saved["evaluated_geometry_sha256"]}
        _require(type(evidence) is dict and evidence.get("geometry_by_weight") == digests
                 and evidence.get("accepted_layer") == last_stroke["accepted_layer"]
                 and evidence.get("stroke_layer") == last_stroke["stroke_layer"]
                 and evidence.get("accepted_layer_value") == evidence.get("stroke_layer_value") == 1.0
                 and evidence.get("accepted_shape_key_coordinate_sha256")
                 == last_stroke["accepted_shape_key_coordinate_sha256"]
                 and evidence.get("connected_resource_paths_sha256")
                 == last_stroke["connected_resource_paths_sha256"]
                 and evidence.get("unchanged_shape_keys_sha256") == last_stroke["unchanged_shape_keys_sha256"],
                 "delivery_worker_last_stroke_evidence_mismatch")
    facts = {"status": state, "readback_record": str(output), "readback": out, "process": lifecycle}
    if state == "verification_failed":
        facts["reason"] = "independent_blender_readback_mismatch"
    return facts


def verify_delivery(spec: dict[str, Any], blender_path: str, blender_sha256: str) -> dict[str, Any]:
    """Read the exact saved operation and cache its independent Blender proof."""
    started = perf_counter_ns()
    op = spec["operation_id"]
    _require(type(op) is str and _ID.fullmatch(op), "delivery_operation_id_invalid")
    _require(type(blender_sha256) is str and _SHA.fullmatch(blender_sha256), "delivery_binary_pin_required")
    _require(type(spec["deadline_ns"]) is int and _seconds_left(spec["deadline_ns"]) > 0.0,
             "delivery_verification_deadline")
    root = Path(spec["output_root"]).resolve(strict=True)
    _require(root.is_dir(), "delivery_output_scope_invalid")
    if not spec["registration"] and "expression_repair" in spec:
        # A new stdio process has no live face binding. The isolated permit
        # still pins the subject and pose; the cold worker checks the saved
        # evaluation, original at weight zero, and the exact selected key.
        observation = spec["expression_repair"]["observation"]
        spec = {**spec, "registration": {key: observation[key] for key in ("object_name", "frame", "units_m")}}
    result = {"operation_id": op, "status": "unknown", "saved": False, "verified": False,
              "save_reapplied": False, "verification_cache_hit": False}
    try:
        path, saved, receipt = _bind_saved(spec, root)
    except (OSError, ValueError) as error:
        result.update(reason=str(error), elapsed_ns=perf_counter_ns() - started)
        return result
    if spec.get("expected_selected_preview_ref", saved["preview_ref"]) != saved["preview_ref"]:
        return {**result, "reason": "delivery_operation_saved_a_different_draft", "elapsed_ns": perf_counter_ns() - started}
    result.update(save_receipt=saved, operation_binding=receipt, status="verification_failed")
    try:
        before_file = _file_pin(path, _MAX_BLEND_BYTES)
        _require((before_file["sha256"], before_file["bytes"]) == (saved["saved_sha256"], saved["bytes"]),
                 "delivery_saved_file_content_changed")
        result.update(saved=True, saved_file=before_file)
        executable = Path(blender_path).resolve(strict=True)
        _require(_file_pin(executable, _MAX_EXECUTABLE_BYTES)["sha256"] == blender_sha256, "delivery_blender_binary_changed")
        worker = _REOPEN_WORKER
        worker_hash = _file_pin(worker, _MAX_RECORD_BYTES)["sha256"]
        bind = {"schema": _SCHEMA, "receipt": receipt, "file_content_sha256": saved["saved_sha256"],
                "blender_sha256": blender_sha256, "worker_sha256": worker_hash,
                "registration": {key: spec["registration"][key] for key in ("frame", "units_m", "object_name")}}
        if "shading_delivery" in saved:
            bind["shading_helper_sha256"] = _file_pin(_SHADING_HELPER, _MAX_RECORD_BYTES)["sha256"]
        if "colour_delivery" in saved:
            bind["colour_helper_sha256"] = _colour_helper_identity(worker)
        measurement_issue = None
        if "measurement" in spec:
            from . import local_refine_measure
            module = Path(local_refine_measure.__file__).resolve()
            measure_hash = _file_pin(module, _MAX_RECORD_BYTES)["sha256"]
            measurement_issue = local_refine_measure.reference_issue(spec["measurement"])
            bind.update(measurement=spec["measurement"], measurement_module_sha256=measure_hash)
        proof_root = root / ".delivery_verification"
        proof_root.mkdir(exist_ok=True)
        _require(proof_root.is_dir() and proof_root.resolve() == proof_root, "delivery_verification_scope_invalid")
        proof = proof_root / (op + ".json")
        lock = proof.with_name(proof.name + ".lock")
        _require(proof.resolve() == proof and lock.resolve() == lock, "delivery_verification_scope_invalid")
        with _state_lock(proof, timeout_s=min(5.0, _seconds_left(spec["deadline_ns"]))):
            _require(_seconds_left(spec["deadline_ns"]) > 0.0, "delivery_verification_deadline")
            if proof.is_file():
                prior = _decode(_bytes(proof, _MAX_RECORD_BYTES))
                _require(prior.get("binding") == bind and type(prior.get("verification")) is dict
                         and prior.get("verification_sha256") == sha256(_canonical(prior["verification"])).hexdigest(),
                         "delivery_cached_verification_binding_mismatch")
                outcome = prior["verification"]
                result["verification_cache_hit"] = True
            else:
                folder = Path(mkdtemp(prefix=op + "-", dir=proof_root)).resolve(strict=True)
                outcome = _inspect(path, saved, spec, executable, worker, folder)
                if _file_pin(path, _MAX_BLEND_BYTES) != before_file:
                    outcome.update(status="verification_failed", reason="delivery_changed_during_verification")
                _require(_file_pin(worker, _MAX_RECORD_BYTES)["sha256"] == worker_hash,
                         "delivery_worker_source_changed")
                if "shading_helper_sha256" in bind:
                    _require(_file_pin(_SHADING_HELPER, _MAX_RECORD_BYTES)["sha256"] == bind["shading_helper_sha256"],
                             "delivery_shading_helper_source_changed")
                if "colour_helper_sha256" in bind:
                    _require(_colour_helper_identity(worker) == bind["colour_helper_sha256"],
                             "delivery_colour_helper_source_changed")
                if "measurement" in spec:
                    _require(_file_pin(module, _MAX_RECORD_BYTES)["sha256"] == measure_hash,
                             "delivery_measurement_source_changed")
                    if ("readback" in outcome and
                            local_refine_measure.reference_issue(spec["measurement"]) != measurement_issue):
                        # A changed reference cannot furnish a cached saved measurement.
                        outcome["readback"].pop("measurement", None)
                retryable = (spec.get("retry_incomplete_verification") is True
                             and outcome.get("reason") == "independent_reopen_timeout")
                if retryable:
                    outcome = {**outcome, "status": "saved"}
                else:
                    _atomic_write(proof, {"binding": bind, "verification": outcome,
                                          "verification_sha256": sha256(_canonical(outcome)).hexdigest()})
            try:
                after = _file_pin(path, _MAX_BLEND_BYTES)
            except (OSError, ValueError):
                result.update(saved=False)
                raise
            if after != before_file:
                result.update(saved=False)
                raise ValueError("delivery_changed_during_verification")
            record = Path(receipt["receipt_file"])
            _require(record.resolve() == record
                     and sha256(_bytes(record, _MAX_RECORD_BYTES)).hexdigest() == receipt["receipt_sha256"],
                     "delivery_commit_receipt_changed_during_verification")
            if "measurement" in spec and "measurement" in outcome.get("readback", {}):
                measurement_issue = local_refine_measure.reference_issue(spec["measurement"]) or measurement_issue
                if measurement_issue:
                    measurement = {"status": "target_depth_unknown", "reason": measurement_issue,
                                   "target_depth_mm": None, "writes": 0}
                    outcome = {**outcome, "readback": {**outcome["readback"], "measurement": measurement}}
            state = outcome["status"]
            _require(state in {"verified", "verification_failed", "saved"}, "delivery_verification_state_invalid")
            result.update(status=state, verified=state == "verified", saved_file_unchanged=True,
                          verification_receipt=str(proof) if state != "saved" else None, verification=outcome)
            if state == "verified":
                result["markdown_link"] = f"[Verified Blender file]({quote(path.as_posix(), safe='/:')})"
    except StateLockTimeoutError:
        result.update(status="saved", reason="verification_in_progress")
    except (OSError, ValueError, RuntimeError) as error:
        result.update(reason=str(error))
    result["elapsed_ns"] = perf_counter_ns() - started
    return result
