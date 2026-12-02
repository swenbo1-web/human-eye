"""Reopen a model-selected .blend and compare its native arrays with scored geometry."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from run030 import ROOT, CASES, checked, need, pin, put, read
from score030 import details, packet, run


def compare(name, slot, output):
    if not slot.get("delivery"):
        return {"status":"no_model_delivery_receipt"}
    evidence = read(checked(slot["delivery"]))
    if evidence["status"] != "verified":
        return {"status":evidence["status"],"product_receipt":slot["delivery"]}
    source = read(ROOT/"intake"/(name+".json"))
    identity = details(source["old_original_native"])["same_source_identity"]
    verification = evidence["reopen"]
    product = verification["verification"]["readback"]
    assert verification["verified"] and all(product["checks"].values())
    grade = read(ROOT/"scoring"/(name+"_candidate")/"QUALITY.json")
    archived_reopen = read(ROOT/"engineering/candidate_001"/name/"PRODUCT_REOPEN.json")
    approved = archived_reopen["verification"]["readback"]
    final = run(output, evidence["file"], identity)
    geometry = packet(final["arrays"])
    engineered = packet(grade["native"]["arrays"])
    expected_keys = ("native_vertices", "local", "world", "matrix", "triangles", "loops", "polygons")
    matched = {name: (geometry[name].dtype==engineered[name].dtype and
                       geometry[name].tobytes()==engineered[name].tobytes())
               for name in expected_keys if name in geometry or name in engineered}
    native_fields = ("base_geometry_sha256_from_zero_weight", "evaluated_geometry_sha256",
                     "shape_key_coordinate_sha256", "layer", "object", "frame", "units_m")
    identical_product = all(product[name]==approved[name] for name in native_fields)
    independent = details(final)
    need(independent["pid"] not in (verification["save_receipt"]["saved_host_pid"],product["pid"]),
         "Verification reused either owning Blender process")
    need(pin(Path(evidence["file"]["path"]))==evidence["file"],"Model-selected file changed during independent read")
    return {"status":"same_scored_geometry" if identical_product and all(matched.values()) else "different_geometry",
            "delivery":evidence["file"],"new_native":final,"same_native_array_bytes":matched,
            "matches_ordinary_product_digests":identical_product,"product_receipt":slot["delivery"]}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("batch", type=Path)
    cli.add_argument("output", type=Path)
    args=cli.parse_args()
    row=read(args.batch)
    args.output.mkdir(parents=True,exist_ok=False)
    evidence={}
    for slot in row["slots"]:
        name=slot["case"]
        need(name in CASES and name not in evidence,"Model case differs from the fixed denominator")
        evidence[name]=compare(name,slot,args.output/name)
    put(args.output/"READBACK.json",{"batch":pin(args.batch),"per_case":evidence})
