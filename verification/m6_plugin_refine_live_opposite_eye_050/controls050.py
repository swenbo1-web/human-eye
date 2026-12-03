"""Exercise real external invalidation and original saved reads."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

import run050 as run
from foreground049 import native_script


def remove_foreground(info, proof):
    scene_object = proof["foregound"]
    code = ("import bpy\n"
            f"p=bpy.context.scene.objects[{scene_object!r}]\n"
            "m=p.data\nbpy.data.objects.remove(p,do_unlink=True)\n"
            "assert m.users==0\nbpy.data.meshes.remove(m)\nbpy.context.view_layer.update()\n"
            "print('050_TEST_FOREGROUND_REMOVED')\n")
    text = run.product.BASE.gui_qa(info["owner"], "REMOVE_TEST_FOREGROUND", code, info["leaf"])
    run.need("050_TEST_FOREGROUND_REMOVED" in text, "Temporary private foreground was not removed")


def external(source, generation):
    leaf = run.ROOT / "ordinary" / generation
    row, reg, freeze = run.sources(leaf.with_name(generation + "_plan"))
    begin = run.now()
    answer = {"status": "failed"}
    try:
        with run.owned(leaf, row, reg, source, dossier=run.DOSSIER) as info:
            with run.product.repair.r1.client(leaf / "production", info["cfg"], source["identity"]) as rpc:
                schema = run.catalog(rpc, leaf)
                ref = schema["reference_ref"]["const"]
                business = run.Business(rpc, leaf, "production")
                scope = run.bind(business, info)
                source_geometry = run.native(info, "base", "before_read", "base")
                subtle = run.preview(business, scope, "subtle")["preview_ref"]
                prior = run.native(info, "subtle", "before_read", subtle)
                witness = leaf / "PHYSICAL_WITNESS.json"
                code = native_script(run.read(run.DOSSIER), reg, "reference", witness)
                result = run.product.BASE.gui_qa(info["owner"], "INSERT_REFERENCE_FOREGROUND", code, leaf)
                run.need("049_FOREGROUND_VERIFIED" in result, "Independent actual Blender first hit was not proved")
                physical = run.read(witness)
                try:
                    observed = run.native(info, "subtle", "with_foreground", subtle)
                    response, error = run.opposite(business, "EXTERNAL_FOREGROUND_REFUSED", subtle, scope["scope_ref"], ref)
                    reason = run.rejected(response, error)
                    bilateral = response["opposite_eye_comparison"]
                    run.need((response["preview_ref"] is None and reason in {
                              "local_refine_external_edit_reobserve_or_revert",
                              "opposite_eye_current_scene_visibility_or_native_mapping_changed"})
                             or bilateral.get("section", {}).get("reference", {}).get("reason") == "foreign_first_layer",
                             f"Foreground control reached a different refusal: {reason}")
                finally:
                    remove_foreground(info, physical)
                active = run.native(info, "subtle", "after_read", subtle)
                run.invariant(prior, active)
                check = run.checked_geometry(source_geometry, active, reg, freeze, "subtle")
                business.refine("RETURN_CONTROL_TO_ORIGINAL", "revert", status="reverted", preview_ref=subtle)
                answer.update(status="passed", tested_scope=scope["scope_ref"], actual_preview=subtle,
                              reason=reason, reply=run.call_proof(leaf, "EXTERNAL_FOREGROUND_REFUSED"),
                              before=prior, after=active, trial_geometry=check, during_foreground=observed,
                              native_foreground=run.pin(witness))
        run.need(not list((leaf / "delivery").glob("*.blend*")), "External control wrote a file")
    except Exception:
        answer.update(status="failed", error=traceback.format_exc())
        print(answer["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        answer.update(wall_ns=run.now()-begin, models=0, saves=0, product=source,
                      plan=run.pin(leaf.with_name(generation + "_plan") / "PLAN.json"),
                      close=run.pin(leaf / "OWNER_EXIT.json") if (leaf / "OWNER_EXIT.json").exists() else None)
        run.put(leaf / "RESULT.json", answer)
    return answer["status"] == "passed"


def archived(source, generation):
    old = run.old
    directory, reg, cases = old.setup_directory(generation, "B", source, run.OLD_DOSSIER)
    leaf, row, endpoints = cases["light"]
    answer = {"status": "failed"}
    started = run.now()
    owner = None
    try:
        gui = run.product.BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]: "light_saved_050"}
        support = gui.prepare()
        owner = run.ordinary.PREV.STD.boot(leaf, row, source, support, gui)
        run.product.repair.prepare_owner(owner, leaf, reg["object_name"])
        cfg = run.product.make_config(leaf, owner, row, source, support)
        profiled = old.ordinary037.append_setting(leaf, cfg, endpoints)
        previous = run.read(profiled)
        live_dossier = leaf / "ARCHIVED_OPPOSITE_EYE_DOSSIER.json"
        run.product.own_copy(run.pin(run.OLD_DOSSIER), live_dossier)
        stamped = run.pin(live_dossier)
        previous["local_refine"]["opposite_eye"] = {"dossier_path": stamped["path"], "dossier_sha256": stamped["sha256"]}
        saved = leaf / "LIVE_ARCHIVED_OPPOSITE_EYE.json"
        run.put(saved, previous)
        info = {"leaf": leaf, "owner": owner, "registration": reg, "row": row, "session": run.SESSION}
        before = run.ordinary.snapshot(info, "before")
        with run.product.repair.r1.client(leaf / "production", saved, source["identity"]) as rpc:
            schema = run.catalog(rpc, leaf)
            reference = schema["reference_ref"]["const"]
            client = run.Business(rpc, leaf, "production")
            body, error = client.refine("SAVED_049_REGRESSION", "review", preview_ref="current",
                                        profile_detail="opposite_eye", reference_ref=reference)
            independent = run.read(run.ARCHIVE / "ordinary/candidate_001/light/OPPOSITE_EYE.json")["body"]
            actual_compare = body["opposite_eye_comparison"]
            expected_compare = independent["opposite_eye_comparison"]
            run.need(not error and body["status"] == "reviewed" and body["writes"] == 0 and
                     all(actual_compare[k] == expected_compare[k] for k in
                         ("status", "registration", "section", "patch", "registration_uncertainty")),
                     "Candidate legacy saved measurement is not exactly 049")
            answer["saved"] = run.call_proof(leaf, "SAVED_049_REGRESSION")

        clean = run.read(profiled)
        clean["state_file"], clean["audit_file"] = str(leaf/"unregistered.json"), str(leaf/"unregistered.jsonl")
        unregistered = leaf / "LIVE_ARCHIVED_UNREGISTERED.json"
        run.put(unregistered, clean)
        with run.product.repair.r1.client(leaf/"unregistered", unregistered, source["identity"]) as rpc:
            schema = run.catalog(rpc, leaf, name="unregistered")
            run.need(schema["profile_detail"]["const"] == "summary" and "reference_ref" not in schema,
                     "Unregistered B began advertising this held reference")
            client = run.Business(rpc, leaf, "unregistered")
            summary, error = client.refine("UNREGISTERED_ORIGINAL_SUMMARY", "review", preview_ref="current",
                                            profile_detail="summary", status="reviewed")
            verified = old.verify_single((summary, error, run.call_proof(leaf, "UNREGISTERED_ORIGINAL_SUMMARY")),
                                         row, "light")
            run.need(verified["profile_status"] == "measured", "Unregistered B original profile failed")
            run.observe(client, reg, old.COARSE_FACE, "UNREGISTERED_ORDINARY_OBSERVE")
            answer["unregistered"] = {label: run.call_proof(leaf, label) for label in
                                      ("UNREGISTERED_ORIGINAL_SUMMARY", "UNREGISTERED_ORDINARY_OBSERVE")}
        after = run.ordinary.snapshot(info, "after")
        run.ordinary.assert_same(before, after)
        answer.update(status="passed", before=before, after=after, same_049=True,
                      wire={phase: old.wire_identity(leaf / phase, source) for phase in ("production", "unregistered")})
    except Exception:
        answer.update(status="failed", error=traceback.format_exc())
        print(answer["error"], flush=True)
    finally:
        if owner is not None:
            closed = run.product.repair.r1.closed_owner(owner)
            run.put(leaf / "OWNER_EXIT.json", closed)
            if closed["status"] != "pass" or closed["released_port"]["any_listener"]:
                answer["status"] = "failed_custody"
            answer["close"] = run.pin(leaf / "OWNER_EXIT.json")
        answer.update(wall_ns=run.now()-started, models=0, saves=0, product=source)
        leaf.mkdir(parents=True, exist_ok=True)
        run.put(leaf / "RESULT.json", answer)
    return answer["status"] == "passed"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["external", "archived"])
    parser.add_argument("generation")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    options = parser.parse_args()
    product = run.select(options.source, options.commit)
    completed = (external if options.kind == "external" else archived)(product, options.generation)
    raise SystemExit(0 if completed else 1)
