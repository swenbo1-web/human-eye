"""Freeze 055 geometry from original Blender storage and independent raw rays."""
from __future__ import annotations

import argparse
from pathlib import Path
from struct import unpack
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_bilateral_change_evidence_053"))

from audit053 import (AREA_REQUIRED, CHANGE_INTERVAL_PAD_MM, THRESHOLD_MM, OLD,
                      ROOT as PAIR_ARCHIVE, BALANCE, Registration, assets, pin,
                      put, read, require, run_pair, stage_folders)

ROOT = PAIR_ARCHIVE.with_name("M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055")
CONTRACT = "2f8743b33cbd36712f49f6eb7ea681728c0c25e9"
CONTRACT_BLOB = "e5c5a6f590cad87f10b6cc359c774c3bae4bb515"
PAIRS = (
    ("numbers", "base", "subtle", ("s01:A", "s02:B")),
    ("numbers_and_photos", "base", "light", ("s03:B", "s04:A")),
    ("photos", "base", "balanced", ("s05:A", "s06:B")),
)
VIEWS = ("target_angle", "portrait")


def check_pin(record):
    path = Path(record["path"])
    require(pin(path) == record, f"changed archive bytes: {path}")
    return path


def png_evidence(row):
    identity = {key: row[key] for key in ("path", "sha256", "bytes")}
    with check_pin(identity).open("rb") as source:
        header = source.read(24)
    require(header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR",
            "archived source is not a PNG")
    dimensions = unpack(">II", header[16:])
    require(dimensions == (row["width"], row["height"]), "archived PNG dimensions differ")
    return {**identity, "pixels": list(dimensions)}


def photo_archive(stage, original_sources):
    path = BALANCE / "presentation/verified_001" / stage / "RENDER.json"
    receipt = read(path)
    check_pin(receipt["source"])
    require(all(receipt["source"][field] == original_sources[stage]["source"][field]
                for field in ("bytes", "sha256"))
            and receipt["frame"] == original_sources[stage]["frame"],
            f"archived reference images have different source: {stage}")
    return {"render": pin(path), "original_blend": receipt["source"], "frame": receipt["frame"],
            "historical_views": {name: {"camera": receipt["images"][name]["camera"],
                                        "picture": png_evidence(receipt["images"][name]),
                                        "render_grid": png_evidence(receipt["images"][name]["source_image"])}
                                 for name in VIEWS}}


def intake(fixed):
    older_intake = PAIR_ARCHIVE / "intake"
    inputs = read(older_intake / "INPUTS.json")
    dossier_binding = read(older_intake / "DOSSIER_SOURCE.json")
    dossier_path = check_pin(dossier_binding["dossier"])
    dossier = read(dossier_path)
    require(dossier["schema"] == 3 and set(dossier["stages"]) == set(fixed),
            "unexpected trusted registration stage table")
    registration = read(check_pin(inputs["registration"]))
    visual = read(check_pin(inputs["visual"]))
    stages = {}
    for stage, (_, arrays, metadata, _) in fixed.items():
        triple = inputs["inputs"][stage]
        source = check_pin(triple["source"])
        native = check_pin(triple["native"])
        array = check_pin(triple["array"])
        require(native == stage_folders()[stage] / "NATIVE.json" and array.parent == native.parent,
                f"wrong native archive directory for {stage}")
        require(triple["source"] == metadata["source"]
                and triple["array"] == metadata["array_file"]
                and dossier["stages"][stage]["input_sha256"] == triple["source"]["sha256"],
                f"native capture and trusted registration disagree: {source}")
        require(registration["frame"] == dossier["frame"] == metadata["frame"]
                and registration["source_triangle"] == dossier["target_registered_triangle"]
                == metadata["registered_triangle"]
                and registration["object_name"] == dossier["object_name"] == metadata["object"]
                and dossier["scene"] == metadata["scene"]
                and dossier["view_layer"] == metadata["view_layer"]
                and dossier["units_m"] == metadata["units_m"], f"pose identity differs for {stage}")
        require(registration["source_polygon"] == metadata["registered_polygon"]
                and registration["source_vertices"] == arrays["triangles"][metadata["registered_triangle"]].tolist(),
                f"registered native face differs for {stage}")
        identity_fields = ("pid", "scene", "frame", "view_layer", "object", "mesh",
                           "units_m", "registered_triangle", "registered_polygon", "registered_material_slot",
                           "material_binding", "shape_keys_relative", "shape_keys")
        stages[stage] = {**triple, **{field: metadata[field] for field in identity_fields},
                         "registered_input_identity": dossier["stages"][stage],
                         "triangle_count": len(arrays["triangles"]),
                         "vertex_count": len(arrays["world"])}
    return {
        "contract": CONTRACT, "contract_blob": CONTRACT_BLOB,
        "baseline": "31328f50b13f30ff464726351d26d045155843db",
        "archive_intake": pin(older_intake / "INPUTS.json"),
        "archive_dossier_source": pin(older_intake / "DOSSIER_SOURCE.json"),
        "dossier": pin(dossier_path), "profile_registration": inputs["registration"],
        "camera_config": inputs["visual"],
        "original_geometric_registration": pin(OLD / "registration/FROZEN.json"),
        "registered_pose": {
            "frame": dossier["frame"], "target_registered_face": dossier["target_registered_triangle"],
            "reference_registered_face": dossier["reference_registered_triangle"],
            "reference_coarse_face": dossier["reference_coarse_triangle"],
            "target_material_slot": dossier["target_material_slot"],
            "reference_material_slot": dossier["reference_material_slot"],
            "barycentric_target": registration["barycentric"],
            "source_corner_loops": registration["source_corner_loops"],
        },
        "pairs": [{"task": task, "baseline": original, "current": current, "slots_in_order": list(slots)}
                  for task, original, current, slots in PAIRS],
        "stages": stages, "optics": visual,
        "historical_photo_context": {stage: photo_archive(stage, stages) for stage in ("light", "balanced")},
        "photo_acceptance": {
            "current_roles": {"numbers_and_photos": "light", "photos": "balanced"},
            "ordinary_views": list(VIEWS),
            "proof": "The fresh 055 image must match the ordinary render, service payload, model receipt and user-openable original for the registered current file. The archived camera and photographs provide source context.",
        },
    }


def derive(out, sources, fixed, began_ns):
    reg = Registration(OLD)
    require(pin(OLD / "registration/FROZEN.json") == sources["original_geometric_registration"],
            "changed independent anatomical registration")
    output = {
        "contract": CONTRACT, "sources": pin(out / "INPUTS.json"),
        "score_method": {
            "nominal_scope": 377, "required_common_fraction": AREA_REQUIRED,
            "nominal_resolution_mm": THRESHOLD_MM, "variant_change_interval_pad_mm": CHANGE_INTERVAL_PAD_MM,
            "reference_offsets": "256 registered landmark corners plus 25 spacing checks",
            "meaning": "Each signed sag is relative to that side's row chord. Absolute gap uses the same verified contralateral native locus for both drafts. Positive decrease in absolute gap means nearer to the comparator on this line.",
            "limits": "The finite correspondence samples report valid points and reasons for missing evidence. They cannot establish an ideal target, undisclosed fine anatomy, or a whole-eye aesthetic result.",
        },
        "cases": {},
    }
    for task, original, current, _ in PAIRS:
        if task == "photos":
            output["cases"][task] = {"geometry_status": "outside_requested_task", "before": original,
                                     "current": current, "expected_current_views": list(VIEWS)}
            continue
        pair_began = perf_counter_ns()
        measured = run_pair(reg, fixed[original], fixed[current])
        output["cases"][task] = {"before": original, "current": current, **measured,
                                 "independent_compute_ns": perf_counter_ns() - pair_began}
    output["elapsed_including_intake_ns"] = perf_counter_ns() - began_ns
    put(out / "TRUTH.json", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "geometry")
    args = parser.parse_args()
    began_ns = perf_counter_ns()
    fixed = assets()
    sources = intake(fixed)
    args.out.mkdir(parents=True, exist_ok=False)
    put(args.out / "INPUTS.json", sources)
    derive(args.out, sources, fixed, began_ns)


if __name__ == "__main__":
    main()
