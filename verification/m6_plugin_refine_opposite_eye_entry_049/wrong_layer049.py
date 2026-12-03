"""Use a real different material row as a negative ordinary registration."""
from __future__ import annotations

from pathlib import Path
import shutil
import traceback
from time import perf_counter_ns

import numpy as np

import run049 as run

COMMIT = "b7ff0f0a969aab2808e74184d69d66af17938d96"
SOURCE = run.ROOT / "candidate_b7ff0f0a_002/src"
DOSSIER = run.ROOT / "registration/DOSSIER.json"
GENERATION = "wrong_layer_001"
TRIANGLE = 1780


def main():
    started = perf_counter_ns()
    source = run.select(SOURCE, COMMIT)
    location, registration, cases = run.setup_directory(GENERATION, "B", source, DOSSIER)
    leaf, row, endpoints = cases["base"]
    clean = run.read(DOSSIER)
    native_read = run.read(endpoints[0] / "NATIVE.json")
    array_file = run.checked(native_read["array_file"])
    with np.load(array_file) as arrays:
        slots, triangles, polygons = (arrays[key] for key in ("material_slots", "triangles", "polygons"))
        wrong_slot = int(slots[TRIANGLE])
        run.need(wrong_slot != clean["reference_material_slot"] and TRIANGLE != run.TARGET_FACE,
                 "The selected native triangle must actually belong to another material")
        native_witness = {"source": run.pin(array_file), "triangle": TRIANGLE,
            "polygon": int(polygons[TRIANGLE]), "vertices": triangles[TRIANGLE].tolist(),
            "wrong_slot": wrong_slot, "registered_slot": clean["reference_material_slot"],
            "original_registered_triangle": clean["reference_registered_triangle"]}
    dossier = location / "WRONG_LAYER_DOSSIER.json"
    run.put(dossier, {**clean, "reference_registered_triangle": TRIANGLE})
    run.put(location / "NATIVE_WRONG_LAYER_WITNESS.json", native_witness)
    owner = None
    proof = {"status": "failed", "dossier": run.pin(dossier), "native_witness": native_witness,
             "unchanged_source": row["asset"], "writes": 0, "models": 0}
    try:
        gui = run.product.BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]: "base_wrong_layer_049"}
        support = gui.prepare()
        owner = run.ordinary.PREV.STD.boot(leaf, row, source, support, gui)
        run.product.repair.prepare_owner(owner, leaf, registration["object_name"])
        config = run.product.make_config(leaf, owner, row, source, support)
        info = {"leaf": leaf, "owner": owner, "registration": registration, "row": row, "session": run.SESSION}
        before = run.ordinary.snapshot(info, "before")
        live_dossier = leaf / dossier.name
        shutil.copyfile(dossier, live_dossier)
        settings = run.read(config)
        settings["local_refine"]["opposite_eye"] = {
            "dossier_path": str(live_dossier), "dossier_sha256": run.pin(dossier)["sha256"]}
        live_config = leaf / "LIVE_WRONG_LAYER_OPPOSITE_049.json"
        run.put(live_config, settings)
        with run.product.repair.r1.client(leaf / "production", live_config, source["identity"]) as rpc:
            tools = rpc.rpc("tools/list", {})["tools"]
            run.put(leaf / "TOOLS_PRODUCTION.json", tools)
            entry, = [tool for tool in tools if tool["name"] == run.TOOL]
            reference = entry["inputSchema"]["properties"]["reference_ref"]["const"]
            call = run.ReadOnly(rpc, leaf, "production")
            body, is_error, timer = call.call("WRONG_LAYER", run.TOOL, {
                "op": "review", "session_id": run.SESSION, "preview_ref": "current",
                "profile_detail": "opposite_eye", "reference_ref": reference})
        after = run.ordinary.snapshot(info, "after")
        run.ordinary.assert_same(before, after)
        compare = body.get("opposite_eye_comparison", {})
        proof.update(reason=compare.get("reason"), is_error=is_error, timer=timer, unchanged_before=before,
                     unchanged_after=after, wire=run.wire_identity(leaf / "production", source))
        run.need(is_error is True and body.get("status") == compare.get("status") == "unknown"
                 and compare.get("reason") == "native_registered_skin_material_mismatch"
                 and "target_excess_sag_mm" not in compare.get("section", {})
                 and body.get("writes") == compare.get("writes") == 0,
                 "A registered different-material triangle did not stop the ordinary numeric comparison")
        proof["status"] = "pass"
    except Exception:
        proof["exception"] = traceback.format_exc()
    finally:
        if owner is not None:
            try:
                closed = run.product.repair.r1.closed_owner(owner)
                run.put(leaf / "OWNER_EXIT.json", closed)
                proof["owner_exit"] = run.pin(leaf / "OWNER_EXIT.json")
                run.need(closed["status"] == "pass" and closed["process_reaped"]
                         and not closed["released_port"]["any_listener"], "Owned GUI did not close")
            except Exception:
                proof.update(status="failed_custody", cleanup_error=traceback.format_exc())
        run.checked(row["asset"])
        proof["wall_ns"] = perf_counter_ns() - started
        run.put(location / "RESULT.json", proof)
    return proof["status"] == "pass"


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
