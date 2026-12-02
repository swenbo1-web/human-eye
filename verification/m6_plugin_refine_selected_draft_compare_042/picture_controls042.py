"""Test the candidate's optional picture links using real A wire payloads, without a host."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

from source042 import ROOT, audit_a, read, stamp

PAIR_ROLES = {"target_angle_preview", "portrait_preview", "closeup_preview"}


def wire_views(lane, indices):
    replies = {}
    with (lane / "production/RX.jsonl").open("rb") as source:
        for line in source:
            row = json.loads(line)
            if row.get("id") in indices:
                replies[row["id"]] = row["result"]
    return [replies[index] for index in indices]


def case_controls(refinement, lane):
    original = read(lane / "CASE.json")
    records = (original["first"], original["second"])
    verified = audit_a(lane)["wire"]
    stages = ("FIRST_COMPLETE_VIEW", "SECOND_COMPLETE_VIEW")
    views = wire_views(lane, [verified["images"][stage]["request_id"] for stage in stages])

    def endpoint(kind, record=None):
        return {"kind": kind, "preview_ref": record["preview_ref"] if record else None,
                "evaluated_geometry_sha256": (record["evaluated_geometry_sha256"] if record
                                              else records[0]["base_geometry_sha256"])}

    original_endpoint = endpoint("original")
    previous_endpoint = endpoint("previous_active", records[0])
    current_endpoint = endpoint("current_active", records[1])

    def exercise(previous_view, current_view, scope_change=False):
        editor = refinement.__new__(refinement)
        editor.session_id = verified["session_id"]
        editor._ordinary_draft = None
        editor.profile_enabled = True
        editor.visual = {}
        editor.reopen = None

        for i, (record, supplied) in enumerate(zip(records, (previous_view, current_view), strict=True)):
            scope = record["scope_ref"] if i == 0 or not scope_change else "different-scope-control"
            draft = current_endpoint if i else previous_endpoint
            comparison = {"binding": {"scope_ref": scope, "original": original_endpoint,
                                      "previous": previous_endpoint if i else original_endpoint, "current": draft}}
            trial = {**record, "scope_ref": scope, "draft_comparison": comparison}
            placeholder = editor._ordinary_result(trial, {"op": "preview"})
            pending = placeholder["draft_comparison"]["images"]["already_published_previous_to_current"]
            assert all(image["status"] == "unknown" for image in pending.values())
            if supplied is not None:
                editor.record_visible_lift_publication({"op": "view_preview", "session_id": editor.session_id},
                                                       None, supplied)

        checked = editor._ordinary_result({**original["second_review"], "draft_comparison": comparison},
                                          {"op": "review"})
        pictures = checked["draft_comparison"]["images"]
        assert pictures["default_view_preview_basis"] == {"before": original_endpoint, "preview": current_endpoint}
        return pictures["already_published_previous_to_current"]

    def reshape(wire, fix):
        wire = deepcopy(wire)
        data = json.loads(wire["content"][0]["text"])
        fix(data)
        wire["content"][0]["text"] = json.dumps(data)
        return wire

    def select(data, role):
        return next(row for row in data["images"] if row["role"] == role)

    names = (
        ("no_previous_publication", None, views[1], False, set()),
        ("no_current_publication", views[0], None, False, set()),
        ("signed_first_and_second", *views, False, PAIR_ROLES - {"closeup_preview"}),
        ("same_camera_but_wrong_source_hash",
         reshape(views[0], lambda data: select(data, "portrait_preview").update(
             evaluated_geometry_sha256="wrong-source")), views[1], False, {"target_angle_preview"}),
        ("camera_changed_same_bytes",
         views[0], reshape(views[1], lambda data: select(data, "portrait_preview")["camera"].update(
             check="different-camera")), False, {"target_angle_preview"}),
        ("different_scope", *views, True, set()),
        ("tool_error_never_signed", dict(views[0], isError=True), views[1], False, set()),
    )

    output = {}
    for name, before_wire, after_wire, other_scope, wanted in names:
        result = exercise(before_wire, after_wire, other_scope)
        assert set(result) == PAIR_ROLES
        assert {role for role, values in result.items() if values["status"] == "paired"} == wanted
        for role, values in result.items():
            if role in wanted:
                for prefix, evidence in zip(("previous", "current"), views, strict=True):
                    recorded = select(json.loads(evidence["content"][0]["text"]), role)
                    for key in ("preview_ref", "evaluated_geometry_sha256", "sha256", "bytes", "width", "height"):
                        assert values[prefix][key] == recorded[key], (name, role, key)
            else:
                assert values == {"status": "unknown", "reason": "both_matching_draft_images_not_published"}
        output[name] = {role: values["status"] for role, values in result.items()}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--plugin-checkout", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=ROOT / "engineering/stock_001")
    args = parser.parse_args()
    plugin = args.plugin_checkout.resolve(strict=True)
    sys.path.insert(0, str(plugin))
    from human_eye_plugin import local_refine

    module = Path(local_refine.__file__).resolve(strict=True)
    assert module.is_relative_to(plugin)
    paths = {name: case_controls(local_refine.LocalRefinement, args.source / name)
             for name in ("forward", "reverse")}
    output = {"status": "pass", "native_host_started": False, "module": stamp(module),
              "source": "A actual wire photographs; deliberately incomplete or mutated receipt controls",
              "lanes": paths}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(output, stream, indent=2)
        stream.write("\n")
    print(f"{sum(map(len, paths.values()))} receipt controls passed")


if __name__ == "__main__":
    main()
