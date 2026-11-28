"""Exercise the narrow adapter against the frozen installed parser and validator."""
from __future__ import annotations

import argparse
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
source = spec_from_file_location("_redundant_target_adapter", HERE / "relay.py")
adapter = module_from_spec(source)
source.loader.exec_module(adapter)
tools = adapter.transport


def template(name="Target"):
    return {"jsonrpc": "2.0", "id": "fixed-1", "method": "tools/call",
            "params": {"name": adapter.OBSERVE,
                       "arguments": {"session_id": "original-session", "include_image": False,
                                     "query": {"mode": "surface_nearest", "objects": [{"name": name}],
                                               "focal_id": name}}}}


def changed(edit, name="Target"):
    request = template(name)
    edit(request, request["params"]["arguments"], request["params"]["arguments"]["query"])
    return request


def packet(request):
    return (json.dumps(request, ensure_ascii=True, separators=(", ", ": ")) + "\r\n").encode("ascii")


def original_validation(data, wire, validate):
    try:
        request = wire.parse_request(data)
        if "id" not in request or request["method"] != "tools/call":
            return {"kind": "non_dispatch"}
        params = request["params"]
        validate(params["name"], params.get("arguments", {}))
        return {"kind": "ordinary_validation_accepted"}
    except (ValueError, TypeError) as exc:
        return {"kind": "ordinary_validation_rejected", "error": type(exc).__name__, "message": str(exc)}


def cases():
    exact = "blender:" + "a" * 64
    lookalike = "BLENDER:" + "F" * 64
    return [
        ("exact_clause", template(), True),
        ("literal_non_ascii_name", template("Bräckét_井"), True),
        ("literal_spaces_not_trimmed", template(" Bracket "), True),
        ("metadata_session_detail_preserved", changed(lambda r,a,q: (
            a.update(response_detail="brief", task_instruction="leave literal"), r["params"].update(_meta={"read": 1}))), True),
        ("literal_case_conflict", changed(lambda r,a,q: q.update(focal_id="target")), False),
        ("literal_space_conflict", changed(lambda r,a,q: q.update(focal_id="Target ")), False),
        ("canonical_unicode_forms_are_not_equated", changed(lambda r,a,q: q.update(focal_id="Bre\u0301"), "Bré"), False),
        ("stable_id_shaped_name", template(exact), False),
        ("stable_id_uppercase_lookalike", template(lookalike), False),
        ("stable_id_selector", changed(lambda r,a,q: q.update(objects=[{"id": exact}], focal_id=exact)), False),
        ("id_and_name_fields", changed(lambda r,a,q: q.update(objects=[{"id": exact, "name": "Target"}])), False),
        ("lone_inner_name", changed(lambda r,a,q: q.pop("objects")), False),
        ("lone_inner_stable_id", changed(lambda r,a,q: (q.pop("objects"), q.update(focal_id=exact))), False),
        ("object_in_wrong_location", changed(lambda r,a,q: q.update(focal_id={"name": "Target"})), False),
        ("multiple_selectors", changed(lambda r,a,q: q["objects"].append({"name": "Other"})), False),
        ("ordinary_legal_clean_request", changed(lambda r,a,q: q.pop("focal_id")), False),
        ("legitimate_top_level_id_only", changed(lambda r,a,q: (
            a.update(focal_id=exact), q.pop("focal_id"), q.pop("objects"))), False),
        ("top_level_focal_id_also_present", changed(lambda r,a,q: a.update(focal_id=exact)), False),
        ("top_level_null_focal_id_also_present", changed(lambda r,a,q: a.update(focal_id=None)), False),
        ("missing_required_session", changed(lambda r,a,q: a.pop("session_id")), False),
        ("blank_session", changed(lambda r,a,q: a.update(session_id=" ")), False),
        ("nonstring_session", changed(lambda r,a,q: a.update(session_id=123)), False),
        ("missing_explicit_no_image", changed(lambda r,a,q: a.pop("include_image")), False),
        ("image_requested", changed(lambda r,a,q: a.update(include_image=True)), False),
        ("integer_is_not_false", changed(lambda r,a,q: a.update(include_image=0)), False),
        ("extra_inner_field", changed(lambda r,a,q: q.update(reference_id="Other")), False),
        ("extra_outer_argument", changed(lambda r,a,q: a.update(unknown="Target")), False),
        ("other_tool", changed(lambda r,a,q: r["params"].update(name="human_eye_surface_nearest")), False),
        ("other_mode", changed(lambda r,a,q: q.update(mode="directory")), False),
        ("blank_name", template(" \t"), False),
        ("name_exceeds_stock_utf8_size", template("石"*86), False),
        ("unpaired_surrogate", template("\ud800"), False),
        ("tools_call_notification", changed(lambda r,a,q: r.pop("id")), False),
        ("boolean_rpc_id", changed(lambda r,a,q: r.update(id=False)), False),
        ("production_frame_duplicate_json_key",
         packet(template()).replace(b'"focal_id": "Target"', b'"focal_id": "Wrong", "focal_id": "Target"'), False),
        ("non_object_wire", b"[]\n", False),
        ("incomplete_wire", b'{"jsonrpc": "2.0",\n', False),
    ]


def audit(output):
    wire, validate, proof = adapter.installed_validator()
    rows = []
    for label, request, allowed in cases():
        data = request if isinstance(request, bytes) else packet(request)
        identity, _ = adapter.outbound(data, "A", wire, validate)
        adapted, original = adapter.outbound(data, "B", wire, validate)
        original_status = original_validation(data, wire, validate)
        final_status = original_validation(adapted, wire, validate)
        tools.require(identity == data and (adapted != data) is allowed, "unexpected transformation: " + label)
        if allowed:
            expected = deepcopy(original)
            obj = expected["params"]["arguments"]["query"]
            del obj["focal_id"]
            tools.require(wire.parse_request(adapted) == expected and original == request
                          and original_status["kind"] == "ordinary_validation_rejected"
                          and final_status["kind"] == "ordinary_validation_accepted", label)
        else:
            tools.require(adapted == data and original_status == final_status, label)
        rows.append({"case": label, "convert": allowed, "A_kept_exact_bytes": identity == data,
                     "B_one_field_removed_or_bytes_unchanged": True,
                     "input_sha256": hashlib.sha256(data).hexdigest(),
                     "forwarded_sha256": hashlib.sha256(adapted).hexdigest(),
                     "input_bytes": len(data), "forwarded_bytes": len(adapted),
                     "stock_input_validation": original_status, "stock_forwarded_validation": final_status})
    result = {"status": "pass", "cases": len(rows), "converted": sum(row["convert"] for row in rows),
              "verbatim": sum(not row["convert"] for row in rows), "new_model_turns": 0, "Blender_started": 0,
              "production_service_or_socket_started": 0, "adapter": tools.pin(HERE/"relay.py"),
              "test": tools.pin(Path(__file__)), "validator": proof, "rows": rows}
    output = output.resolve()
    tools.require(output.is_relative_to(adapter.ROOT / "adapter"), "output must remain in private adapter lane")
    output.parent.mkdir(parents=True, exist_ok=True)
    tools.save(output, result)
    print(json.dumps(tools.pin(output)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=adapter.ROOT/"adapter/BOUNDARIES.json")
    args = parser.parse_args()
    audit(args.out)

