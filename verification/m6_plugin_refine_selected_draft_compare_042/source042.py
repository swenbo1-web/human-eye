"""Independently bind ordinary draft numbers and PNGs to recorded client RPC traffic."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042")
VIEW_STAGES = ("FIRST_COMPLETE_VIEW", "SECOND_COMPLETE_VIEW", "SECOND_REPEATED_VIEW",
               "RESTORED_FIRST_COMPLETE_VIEW")
ROLES = {"front", "target_angle", "portrait"}
CONTRAST_FAMILIES = ("horizontal_radius_div_4", "horizontal_radius_div_2",
                     "vertical_radius_div_4", "vertical_radius_div_2")


def read(path):
    return json.loads(path.read_bytes())


def stamp(path):
    raw = path.read_bytes()
    return {"path": str(path.resolve()), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def endpoints(body, role, payload, directory):
    assert payload["type"] == "image" and payload["mimeType"] == "image/png"
    raw = base64.b64decode(payload["data"], validate=True)
    assert raw.startswith(b"\x89PNG\r\n\x1a\n") and raw[12:16] == b"IHDR"
    dims = struct.unpack(">II", raw[16:24])
    png = stamp(directory / (role["role"] + ".png"))
    assert (len(raw), hashlib.sha256(raw).hexdigest(), dims) == (
        role["bytes"], role["sha256"], (role["width"], role["height"]))
    assert (png["bytes"], png["sha256"]) == (role["bytes"], role["sha256"])
    signed_role = role["state"]
    assert signed_role in ("before", "preview") and role["view"] in ROLES
    sha_key = "base_geometry_sha256" if signed_role == "before" else "evaluated_geometry_sha256"
    render_key = "base_render_state_sha256" if signed_role == "before" else "preview_render_state_sha256"
    assert role["evaluated_geometry_sha256"] == body[sha_key]
    assert role["role"] == role["view"] + "_" + signed_role
    assert role["preview_ref"] == body["preview_ref"]
    return {"role": role["role"], "endpoint_geometry_sha256": body[sha_key],
            "render_state_sha256": body[render_key], "file": png, "dimensions": list(dims)}


def raw_views(site):
    recorded = [read(site / (label + ".json")) for label in VIEW_STAGES]
    requests = {}
    production = site / "production"
    with (production / "TX.jsonl").open("rb") as src:
        for line in src:
            packet = json.loads(line)
            if packet.get("method") == "tools/call":
                requests[packet["id"]] = packet["params"]

    visual = {}
    waiting = list(zip(VIEW_STAGES, recorded, strict=True))
    call_counts = {}
    session_ids = set()
    with (production / "RX.jsonl").open("rb") as src:
        for line in src:
            packet = json.loads(line)
            req = requests.pop(packet.get("id"), None)
            if req is None:
                continue
            args = req["arguments"]
            op = args.get("op")
            if op:
                call_counts[op] = call_counts.get(op, 0) + 1
                session_ids.add(args["session_id"])
            if op != "view_preview":
                continue
            name, evidence = waiting.pop(0)
            reply = packet["result"]
            parts = reply["content"]
            body = json.loads(parts[0]["text"])
            assert not reply["isError"] and parts[0]["type"] == "text"
            assert req["name"] == evidence["tool"] and args == evidence["arguments"] and body == evidence["body"]
            assert body["status"] == "preview_view" and len(parts) == 7
            assert body["preview_ref"] == args["preview_ref"] and body["view_set"] == "complete"
            roles = body["images"]
            assert {role["role"] for role in roles} == {view + "_" + state for view in ROLES
                                                       for state in ("before", "preview")}
            assert [role["content_index"] for role in roles] == list(range(1, 7))
            files = [endpoints(body, role, parts[role["content_index"]], site / (name + "_PNG")) for role in roles]
            visual[name] = {
                "request_id": packet["id"], "preview_ref": body["preview_ref"],
                "camera_registration_sha256": body["camera_registration_sha256"],
                "render_appearance_sha256": body["render_appearance_sha256"],
                "photo_comparison_basis": {
                    "baseline_geometry_sha256": body["base_geometry_sha256"],
                    "current_geometry_sha256": body["evaluated_geometry_sha256"],
                    "actual_image_sources": files,
                },
                "body_receipt": stamp(site / (name + ".json")),
                "work": body["work"],
            }
    assert not requests and not waiting
    assert len(session_ids) == 1 and call_counts.get("preview") == 2 and "commit" not in call_counts
    return {"session_id": session_ids.pop(), "calls_per_refine_operation": call_counts,
            "client_tx": stamp(production / "TX.jsonl"), "client_rx": stamp(production / "RX.jsonl"),
            "images": visual}


def audit_a(site):
    result = read(site / "CASE.json")
    assert result["arm"] == "A" and result["status"] == "two_actual_drafts"
    first = result["first"]
    second = result["second"]
    selected = result["second_plan"]["visible_support"]
    a = first["preview_ref"]
    b = second["preview_ref"]
    original = first["base_geometry_sha256"]
    assert a != b and selected["basis_preview_ref"] == a
    assert selected["before_geometry_sha256"] == first["evaluated_geometry_sha256"]
    assert second["visible_support"]["basis_preview_ref"] == a
    assert original == second["base_geometry_sha256"]
    sections = {}
    for label, row, draft in (
            ("first", result["first_review"], first), ("second", result["second_review"], second),
            ("repeated", result["repeated_review"], second), ("restored", result["restored_review"], first)):
        profile = row["local_profile"]
        assert row["status"] == "reviewed" and profile["binding"]["preview_ref"] == draft["preview_ref"]
        assert profile["binding"]["current_geometry_sha256"] == draft["evaluated_geometry_sha256"]
        assert profile["binding"]["before_preview_ref"] is None
        assert profile["binding"]["before_geometry_sha256"] == original
        assert profile["reference_target_depth_mm"] is None
        sections[label] = profile["sections"]
    assert sections["first"] == sections["restored"] and sections["second"] == sections["repeated"]

    wire = raw_views(site)
    images = wire["images"]
    assert {stage["photo_comparison_basis"]["baseline_geometry_sha256"] for stage in images.values()} == {original}
    assert len({stage["camera_registration_sha256"] for stage in images.values()}) == 1
    assert len({stage["render_appearance_sha256"] for stage in images.values()}) == 1
    for entry, repeated, ref, digest in (
            ("FIRST_COMPLETE_VIEW", "RESTORED_FIRST_COMPLETE_VIEW", a, first["evaluated_geometry_sha256"]),
            ("SECOND_COMPLETE_VIEW", "SECOND_REPEATED_VIEW", b, second["evaluated_geometry_sha256"])):
        pair = [images[k] for k in (entry, repeated)]
        assert all(row["preview_ref"] == ref and row["photo_comparison_basis"]["current_geometry_sha256"] == digest
                   for row in pair)
        assert all(pair[0]["photo_comparison_basis"]["actual_image_sources"][i]["file"]["sha256"] ==
                   pair[1]["photo_comparison_basis"]["actual_image_sources"][i]["file"]["sha256"] for i in range(6))
        assert pair[1]["work"]["preview_renders_this_request"] == pair[1]["work"]["baseline_renders_this_request"] == 0

    derived = {}
    for axis in CONTRAST_FAMILIES:
        old, new = (sections[label][axis] for label in ("first", "second"))
        if old["status"] == new["status"] == "measured":
            total = old["max_material_tangent_drift_mm"] + new["max_material_tangent_drift_mm"]
            derived[axis] = {
                "from_first_to_second_center_sag_decrease_mm": old["after"]["center_sag_mm"] - new["after"]["center_sag_mm"],
                "second_relative_to_original_center_sag_decrease_mm": new["center_sag_decrease_mm"],
                "conservative_pairwise_material_drift_bound_mm": total,
                "first_sag_mm": old["after"]["center_sag_mm"],
                "second_sag_mm": new["after"]["center_sag_mm"],
            }
        else:
            assert axis.startswith("vertical") and old["status"] == new["status"] == "unknown"
            derived[axis] = {"status": "unknown", "reason": [old["reason"], new["reason"]]}

    rejected = [read(site / (name + ".json")) for name in ("FIRST_REF_IS_NOT_CURRENT", "REVERTED_SECOND_REF_EXPIRED")]
    assert all(rec["is_error"] for rec in rejected)
    restore = result["revert"]
    assert restore["restored_selected_preview_ref"] == a and restore["evaluated_geometry_sha256"] == first["evaluated_geometry_sha256"]
    return {
        "status": "two_real_native_drafts_retained",
        "first": a,
        "second": b,
        "basis_preview_id_retained_by_second_plan": selected["basis_preview_ref"],
        "numeric_wire_basis_for_both_previews": "original_geometry",
        "photo_wire_basis_for_both_previews": "original_geometry",
        "selected_to_current_derived_offline_only": derived,
        "matched_first_after_revert": result["matched_first_after_revert"],
        "strict_inactive_references": [record["body"] for record in rejected],
        "wire": wire,
        "case": stamp(site / "CASE.json"),
    }


def wire_receipts(site, names):
    """Resolve named receipts to their exact production replies and client calls."""
    by_args = {}
    for name in names:
        receipt = read(site / (name + ".json"))
        assert not receipt["is_error"]
        key = json.dumps([receipt["tool"], receipt["arguments"]], sort_keys=True)
        by_args.setdefault(key, []).append((name, receipt["body"]))
    requests = {}
    with (site / "production/TX.jsonl").open("rb") as source:
        for line in source:
            packet = json.loads(line)
            if packet.get("method") == "tools/call":
                req = packet["params"]
                key = json.dumps([req["name"], req["arguments"]], sort_keys=True)
                if key in by_args:
                    requests[packet["id"]] = key
    accepted = {}
    with (site / "production/RX.jsonl").open("rb") as source:
        for line in source:
            packet = json.loads(line)
            key = requests.pop(packet.get("id"), None)
            if key is not None and not packet["result"]["isError"]:
                actual = json.loads(packet["result"]["content"][0]["text"])
                for name, body in by_args[key]:
                    if actual == body:
                        assert name not in accepted
                        accepted[name] = {"id": packet["id"], "body": body}
    assert not requests and set(accepted) == set(names)
    assert sorted(r["id"] for r in accepted.values()) == [accepted[k]["id"] for k in names]
    return accepted

def audit_b(site):
    case = read(site / "CASE.json")
    assert case["arm"] == "B" and case["status"] == "two_actual_drafts"
    wire = raw_views(site)
    names = ("FIRST_VISIBLE_PREVIEW", "FIRST_ORDINARY_REVIEW", "SECOND_VISIBLE_PREVIEW",
             "SECOND_ORDINARY_REVIEW", "SECOND_REPEATED_REVIEW", "RESTORED_FIRST_ORDINARY_REVIEW")
    receipts = wire_receipts(site, names)
    pictures_by_draft = {}
    for stage in VIEW_STAGES:
        body = read(site / (stage + ".json"))["body"]
        visual = wire["images"][stage]
        pictures_by_draft[stage] = {
            row["role"]: {
                "preview_ref": body["preview_ref"], "evaluated_geometry_sha256": row["evaluated_geometry_sha256"],
                "sha256": row["sha256"], "bytes": row["bytes"], "width": row["width"], "height": row["height"],
                "camera_sha256": hashlib.sha256(json.dumps(row["camera"], sort_keys=True).encode("utf8")).hexdigest(),
                "appearance_sha256": body["render_appearance_sha256"],
            } for row in body["images"] if row["state"] == "preview"
        }
        reported = body["comparison_image_basis"] if stage != "RESTORED_FIRST_COMPLETE_VIEW" else {
            "before": {"evaluated_geometry_sha256": body["base_geometry_sha256"]},
            "preview": {"evaluated_geometry_sha256": body["evaluated_geometry_sha256"]},
        }
        visual["stated_comparison_image_basis"] = reported
        assert reported["before"]["evaluated_geometry_sha256"] == body["base_geometry_sha256"]
        assert reported["preview"]["evaluated_geometry_sha256"] == body["evaluated_geometry_sha256"]

    outputs = {}
    contracted = {"target_angle_preview", "portrait_preview", "closeup_preview"}
    for name, received in receipts.items():
        result = received["body"]
        measured = result["draft_comparison"]
        binding = measured["binding"]
        marked = measured["images"]
        assert marked["default_view_preview_basis"] == {"before": binding["original"], "preview": binding["current"]}
        roles = marked["already_published_previous_to_current"]
        assert set(roles) == contracted
        unknown = {"status": "unknown", "reason": "both_matching_draft_images_not_published"}
        if name in ("SECOND_ORDINARY_REVIEW", "SECOND_REPEATED_REVIEW"):
            old, new = (pictures_by_draft[stage] for stage in VIEW_STAGES[:2])
            assert wire["images"]["SECOND_COMPLETE_VIEW"]["request_id"] < received["id"]
            assert wire["images"]["FIRST_COMPLETE_VIEW"]["request_id"] < receipts["SECOND_VISIBLE_PREVIEW"]["id"]
            for role in contracted.intersection(old, new):
                assert roles[role] == {"status": "paired", "previous": old[role], "current": new[role]}
                assert old[role]["camera_sha256"] == new[role]["camera_sha256"]
                assert old[role]["appearance_sha256"] == new[role]["appearance_sha256"]
            for role in contracted.difference(old.keys() & new.keys()):
                assert roles[role] == unknown
        else:
            assert all(row == unknown for row in roles.values())
        if name in ("SECOND_VISIBLE_PREVIEW", "SECOND_ORDINARY_REVIEW", "SECOND_REPEATED_REVIEW"):
            assert binding["previous"]["preview_ref"] == case["first"]["preview_ref"]
            assert binding["current"]["preview_ref"] == case["second"]["preview_ref"]
            assert binding["previous"]["evaluated_geometry_sha256"] == case["first"]["evaluated_geometry_sha256"]
        else:
            assert binding["previous"] == binding["original"]
            assert binding["current"]["preview_ref"] == case["first"]["preview_ref"]
        assert binding["current"]["evaluated_geometry_sha256"] == result["evaluated_geometry_sha256"]
        outputs[name] = {"request_id": received["id"], "images": marked}
    for stage in ("SECOND_REPEATED_VIEW", "RESTORED_FIRST_COMPLETE_VIEW"):
        work = wire["images"][stage]["work"]
        assert work["preview_renders_this_request"] == work["baseline_renders_this_request"] == 0
    return {"status": "wire_provenance_pass", "reply_images": outputs, "wire": wire}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / "engineering/stock_001")
    parser.add_argument("--candidate", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    audit = audit_b if args.candidate else audit_a
    rows = {name: audit(source / name) for name in ("forward", "reverse")}
    assert rows["forward"]["wire"]["session_id"] == rows["reverse"]["wire"]["session_id"]
    diagnosis = {"status": ("wire_provenance_pass" if args.candidate else "source_gap_confirmed"), "rows": rows,
                 "same_session_label_for_two_separate_owned_hosts": rows["forward"]["wire"]["session_id"],
                 "model_sessions": 0, "native_host_started": False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(diagnosis, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    if args.candidate:
        print("Two live ordinary photo chains verified")
    else:
        print(*[rows[direction]["selected_to_current_derived_offline_only"]["horizontal_radius_div_2"]
                ["from_first_to_second_center_sag_decrease_mm"] for direction in rows], sep=" / ")


if __name__ == "__main__":
    main()
