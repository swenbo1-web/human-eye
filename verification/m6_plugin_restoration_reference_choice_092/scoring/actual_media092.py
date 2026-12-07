"""Verify the real Lee save and image wire against the isolated ordinary output."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from freeze092 import ROOT, PRIVATE, exact, pin, read, save, assert_that
from score092 import read_geometry


ROLES = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}


def verify_slot(leaf):
    leaf = leaf.resolve(strict=True)
    assert_that(leaf.is_relative_to(ROOT) and leaf.is_dir(), "Use the real isolated slot only")
    result = read(leaf/"RESULT.json")
    assert_that(result["status"] == "trial_saved" and result["source_unchanged"] and result["closed"]["process_reaped"],
                "Not a completed native ordinary trial")
    original = exact(result["delivery"])
    independent = result["independent_native"]
    preview_info, retain_info, view = (read(leaf/f"{tag}.json") for tag in
        ("ORDINARY_MEDIUM_PREVIEW", "ACTUAL_RETAIN_AND_VERIFY", "SAME_DRAFT_NEUTRAL_ORIGINALS"))
    preview = preview_info["value"]
    finish, images = retain_info["value"], view["value"]
    assert_that(finish["verified"] and finish["saved"] and finish["preview_ref"] == images["preview_ref"] == preview["preview_ref"],
                "Chosen file and current views do not bind to the same ordinary draft")
    independent_process = read(exact(result["independent_native_process"]))
    assert_that(independent_process["exit_code"] == 0 and independent["pid"] == independent_process["child_pid"] and
                independent["pid"] != result["closed"]["pid"], "Independent Blender old process was not an actual cold reopen")
    source = exact(independent["native"])
    saved = read_geometry(source)
    base, active = (read_geometry(leaf/f"ACTUAL_NATIVE_{label}.npz") for label in ("BEFORE", "PREVIEW"))
    native_same = {
        "all_ordered_faces": np.array_equal(saved["faces"], base["faces"]) and np.array_equal(saved["faces"], active["faces"]),
        "original_when_disabled": np.array_equal(saved["off_world"] * 1000., base["world_mm"]),
        "selected_world_when_enabled": np.array_equal(saved["world"] * 1000., active["world_mm"]),
        "base_coordinates_equal": np.array_equal(saved["off_points"], saved["base"]),
    }
    assert_that(all(native_same.values()), "Physical cold arrays differ from the real ordinary trial")
    wire = leaf/"stdio/RX.jsonl"
    with wire.open("rb") as stream:
        raw_line, real = next((line, j) for line in stream if (j := __import__("json").loads(line)).get("id") == view["rpc_id"])
    image_blocks = real["result"]["content"]
    pictures = {p["role"]: p for p in images["images"] if p["role"] in ROLES}
    assert_that(set(pictures) == ROLES == set(result["images"]), "Expected all four genuine roles")
    widths, files = {}, {}
    for role, image in pictures.items():
        path = exact(result["images"][role])
        sample = image_blocks[image["content_index"]]
        raw = b64decode(sample["data"], validate=True)
        assert_that(sample["type"] == "image" and sample["mimeType"] == "image/png" and path.read_bytes() == raw and
                    sha256(raw).hexdigest() == image["sha256"] and image["preview_ref"] == preview["preview_ref"],
                    f"PNG and the same ordinary preview differ, {role}")
        with Image.open(path) as pic:
            data = np.asarray(pic.convert("RGB"), dtype=np.int16)
        assert_that(data.shape == (1440, 1440, 3), "Original geometry PNG dimensions changed")
        widths[role], files[role] = data, pin(path)
    optical = {}
    for role in ("closeup", "portrait"):
        pre, post = role + "_before", role + "_preview"
        assert_that(pictures[pre]["camera"] == pictures[post]["camera"], "Before/after optics did not agree")
        diff = np.abs(widths[post] - widths[pre]).max(axis=2)
        optical[role] = {"changed_rgb_pixels": int(np.count_nonzero(diff)), "peak_8bit_channel_delta": int(diff.max()),
                         "pixels_ge_4": int(np.count_nonzero(diff >= 4)), "same_camera_exact": True}
    checked = read(leaf/"ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION.json")["value"]["checks"]
    contact = checked["contact_and_face_orientation"]
    study = {"actual_new_unchanged_position_normal_corner_count": checked["unchanged_position_changed_corner_normals"],
             "maximum_degrees": checked["max_evaluated_normal_delta_deg_on_fixed_positions"],
             "authored_corner_normals_unchanged": checked["authored_corner_normals_unchanged"]}
    return {"slot": pin(leaf/"RESULT.json"), "actual_file": pin(original), "independent_active_off_sources": pin(source),
            "actual_native_matches": native_same, "same_draft_wire": {"path": pin(wire), "sha256": sha256(raw_line.rstrip(b"\r\n")).hexdigest()},
            "actual_four_originals": files, "optical_differences": optical,
            "normal_read": study, "ordinary_contacts_and_flips": contact}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("slot", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    save(args.output, verify_slot(args.slot))
    print(pin(args.output))
