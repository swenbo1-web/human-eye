"""Verify saved opposite-eye reviews through the isolated ordinary production server."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns as now
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_opposite_eye_entry_049"))
import run049 as old
from foreground049 import native_script

ROOT = old.ROOT.with_name("M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
ARCHIVE049 = old.ROOT
ARCHIVE052 = ROOT.with_name("M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
BASE = "4adf9c9b2f1e20715f9f187529e70c5d8806e86c"
BASE_SRC = ARCHIVE052 / "candidate_4adf9c9b/src"
BASE_SOURCE_SHA = "55eadcb3f3e90746ce4154ea9e480f0164e89513dd70b5a6719745c3776a09d7"
PARENT = "c22a416b743ad8624df2b3c16812ea7ed71aa675"
CONTRACT = "43f68d282aef5c4c8b2a88ca6c95d829c1d640de:docs/M6_PLUGIN_REFINE_BILATERAL_CHANGE_EVIDENCE_053_TASK.md"
CONTRACT_BLOB = "a8bff2abbde378d1b55ed37f07293ed30abd314c"
SESSION = "local-refine-053"
BASE_DOSSIER = ARCHIVE049 / "registration/DOSSIER.json"
DOSSIER = ROOT / "intake/DOSSIER.json"
INPUTS = ROOT / "intake/INPUTS.json"
need, read, put, pin, checked = old.need, old.read, old.put, old.pin, old.checked
product, ordinary, TOOL = old.product, old.ordinary, old.TOOL


def select(src, commit, *, export=False):
    old.ROOT, old.SESSION = ROOT, SESSION
    if export:
        product.ROOT, product.SOURCE, product.SESSION = ROOT, src, SESSION
        product.connect_helpers()
        product.stage_source(commit)
    identity = old.select(src, commit)
    if commit == BASE:
        need(identity["identity"]["source_sha256"] == BASE_SOURCE_SHA, "Fixed 052 runtime source differs")
    return identity


def freeze():
    need(old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         not old.git("diff", "--name-only", BASE, PARENT, "--", "human_eye_plugin"), "Wrong planning or baseline source")
    past_path = old.ARCHIVE / "INPUTS.json"
    past = read(past_path)
    registration = read(checked(past["registration_source"]))
    saved_slot = ARCHIVE052 / "ordinary/candidate_001"
    saved = read(saved_slot / "RESULT.json")
    need(saved["status"] == "saved_verified" and saved["product"]["commit"] == BASE
         and saved["product"]["identity"]["source_sha256"] == BASE_SOURCE_SHA
         and saved["delivery"]["independently_rescored"]["status"] == "pass", "No qualified saved balanced asset")
    sources = dict(past["inputs"], balanced=saved["delivery"]["source"])
    native = {stage: old.ARCHIVE / "native" / stage for stage in past["inputs"]}
    native["balanced"] = saved_slot / "COLD_BALANCED"
    inputs = {}
    for stage, source in sources.items():
        folder = native[stage]
        report = read(folder / "NATIVE.json")
        need(checked(source) and report["source"] == source
             and report["status"] == "captured" and report["registered_triangle"] == 50570
             and report["frame"] == registration["frame"] and report["units_m"] == registration["units_m"]
             and checked(report["array_file"]).parent == folder,
             "The exact saved file lacks a verified independent native record")
        inputs[stage] = {"source": source, "native": pin(folder/"NATIVE.json"), "array": report["array_file"]}
    visual = read(old.ordinary037.run.READBACK)["local_refine"]["visual"]
    INPUTS.parent.mkdir(parents=True, exist_ok=True)
    put(INPUTS.parent / "REGISTRATION.json", registration)
    put(INPUTS.parent / "VISUAL.json", visual)
    result = {"status": "frozen", "contract": CONTRACT, "contract_blob": CONTRACT_BLOB,
        "baseline": BASE, "inputs": inputs, "source_052_saved_receipts": pin(saved_slot / "RESULT.json"),
        "original_dossier": pin(BASE_DOSSIER), "registration": pin(INPUTS.parent / "REGISTRATION.json"),
        "visual": pin(INPUTS.parent / "VISUAL.json"), "closed_media_variant": "read_only_no_images",
        "older_sources": pin(past_path), "no_inference_or_model_session": True}
    put(INPUTS, result)
    return result


class SavedCaller(old.ReadOnly):
    def review(self, tag, view_detail=None, reference=None, *, alternate_session=None):
        params = {"op": "review", "session_id": alternate_session or SESSION, "preview_ref": "current"}
        if view_detail is not None:
            params["profile_detail"] = view_detail
        if reference is not None:
            params["reference_ref"] = reference
        return self.call(tag, TOOL, params, foreign_session=alternate_session is not None)


def catalog(rpc, leaf, name="production"):
    tools = rpc.rpc("tools/list", {})["tools"]
    put(leaf / f"TOOLS_{name.upper()}.json", tools)
    entry, = [tool for tool in tools if tool["name"] == TOOL]
    schema = entry["inputSchema"]["properties"]
    need(set(schema["op"]["enum"]) == {"review", "view_preview", "measure"}, "Saved editor exposes writing operations")
    exposed = dict(schema, op={"type": "string", "enum": ["review"]})
    put(leaf / f"READONLY_CALLER_{name.upper()}.json",
        [{"name": TOOL, "inputSchema": {**entry["inputSchema"], "properties": exposed}}])
    return schema


@contextmanager
def owned(leaf, selected, baseline, source, *, admitted_dossier=None, inlet=None):
    frozen = read(INPUTS)
    entries = frozen["inputs"]
    registered_stamp = frozen["registration"]
    registration = read(checked(registered_stamp))
    row = {"asset": entries[selected]["source"], "before": entries[baseline]["source"],
           "registration": registered_stamp, "visual": frozen["visual"], "id": "wind_053",
           "session": SESSION}
    gui = product.BASE.load_owner()
    gui.ASSET_SHAS = {row["asset"]["sha256"]: row["id"]}
    support = gui.prepare()
    owner = None
    try:
        owner = ordinary.PREV.STD.boot(leaf, row, source, support, gui)
        product.repair.prepare_owner(owner, leaf, registration["object_name"])
        config = product.make_config(leaf, owner, row, source, support)
        endpoints = [checked(entries[name]["native"]).parent for name in (baseline, selected)]
        profiled = old.ordinary037.append_setting(leaf, config, endpoints)
        content = read(profiled)
        need(not content["local_refine"].get("measurement")
             and content["local_refine"]["registration"] == registration, "An unregistered measurement or shape target was admitted")
        if admitted_dossier:
            content["local_refine"]["opposite_eye"] = copy_dossier(admitted_dossier, leaf, "OPPOSITE_EYE_DOSSIER.json")
        if inlet:
            content = inlet(leaf, owner, registration, content)
        actual = leaf / "LIVE_SAVED_053.json"
        put(actual, content)
        yield {"leaf": leaf, "owner": owner, "registration": registration, "row": row, "session": SESSION,
               "ordinary_config": actual, "config": content, "source": source}
    finally:
        if owner is not None:
            closed = product.repair.r1.closed_owner(owner)
            put(leaf / "OWNER_EXIT.json", closed)
            need(closed["status"] == "pass" and closed["process_reaped"] and closed["source_unchanged"]
                 and closed["owned_copy_unchanged"] and not closed["released_port"]["any_listener"],
                 "Owned source/Blender custody unverified")
        checked(row["asset"])
        checked(row["before"])


def copy_dossier(original, leaf, name):
    destination = leaf / name
    with original.open("rb") as d, destination.open("xb") as out:
        shutil.copyfileobj(d, out)
    copied = pin(destination)
    need(copied["sha256"] == pin(original)["sha256"], "Isolated registration changed")
    return {"dossier_path": copied["path"], "dossier_sha256": copied["sha256"]}


def start_rejection(info, dossier, tag, expected):
    leaf = info["leaf"]
    content = read(info["ordinary_config"])
    content["local_refine"]["opposite_eye"] = copy_dossier(dossier, leaf, tag + "_DOSSIER.json")
    pinned = leaf / (tag + "_CONFIG.json")
    put(pinned, content)
    command = [str(product.BASE.PYTHON), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server",
               "--config", str(pinned)]
    packet = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26",
              "capabilities": {}, "clientInfo": {"name": "M6-053-read-only-QA", "version": "1"}}}
    message = (json.dumps(packet) + "\n").encode("utf8")
    clock = now()
    actual = subprocess.run(command, cwd=product.SOURCE, input=message, capture_output=True,
                            timeout=45, check=False, creationflags=subprocess.CREATE_NO_WINDOW)
    with (leaf / (tag + "_TX.jsonl")).open("xb") as stream:
        stream.write(message)
    with (leaf / (tag + "_RX.jsonl")).open("xb") as stream:
        stream.write(actual.stdout)
    with (leaf / (tag + "_STDERR.txt")).open("xb") as stream:
        stream.write(actual.stderr)
    proof = {"argv": command, "exit_code": actual.returncode, "wall_ns": now()-clock,
             "rx_bytes": len(actual.stdout), "stderr": pin(leaf/(tag+"_STDERR.txt")), "tx": pin(leaf/(tag+"_TX.jsonl")),
             "expected_reason": expected}
    put(leaf / (tag + ".json"), proof)
    need(actual.returncode == 2 and not actual.stdout and expected.encode() in actual.stderr,
         f"Trusted wrong source admission reached unexpected state for {tag}")
    return proof


def native(info, label):
    return ordinary.snapshot(info, label)


def baseline_case(location, stage, source):
    leaf = location / stage
    begun = now()
    result = {"status": "failed", "stage": stage}
    try:
        with owned(leaf, stage, "base", source, admitted_dossier=BASE_DOSSIER if stage != "balanced" else None) as info:
            initial = native(info, "before")
            if stage == "balanced":
                result["unsupported_joint_registration"] = start_rejection(info, BASE_DOSSIER,
                    "ORIGINAL_DOSSIER_REJECTS_JOINT", "registration_input_not_supported")
            with product.repair.r1.client(leaf/"production", info["ordinary_config"], source["identity"]) as rpc:
                schema = catalog(rpc, leaf)
                client = SavedCaller(rpc, leaf, "production")
                summary, error, clock = client.review("ORDINARY_OLD_SUMMARY", "summary")
                need(not error and summary["status"] == "reviewed" and
                     summary.get("local_profile", {}).get("status") == "measured", "Old one-side saved review unavailable")
                result["original_single_side"] = clock
                reference = schema.get("reference_ref", {}).get("const")
                body, error, clock = client.review("ORDINARY_OLD_BILATERAL", "opposite_eye", reference)
                if stage == "balanced":
                    need(error and body["status"] == "unknown" and
                         body["opposite_eye_comparison"]["reason"] == "opposite_eye_reference_not_registered",
                         "Original registered option reported unsupported joint as an ordinary success")
                else:
                    facts = body["opposite_eye_comparison"]
                    need(not error and body["status"] == "reviewed" and facts["section"]["status"] == "measured"
                         and facts["binding"]["stage"] == stage and "opposite_eye_change" not in schema["profile_detail"]["enum"]
                         and "comparison" not in facts, "Ordinary old two-sided data already gives explicit change evidence")
                    result["current_excess_mm"] = facts["section"]["target_excess_sag_mm"]
                    result["current_patch"] = {key: facts["patch"][key] for key in ("status", "valid", "total")}
                result["old_bilateral"] = clock
            end = native(info, "after")
            ordinary.assert_same(initial, end)
            need(initial["scope"] is None, "A saved-read test unexpectedly found an editable scope")
            result.update(status="pass", unchanged_before=initial, unchanged_after=end,
                          wire=old.wire_identity(leaf/"production", source))
    except Exception:
        result.update(error=traceback.format_exc())
        print(result["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        result.update(wall_ns=now()-begun, product=source, models=0, wrote_scene=0,
                      owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        put(leaf / "RESULT.json", result)
    return result


def baseline(generation):
    frozen = read(INPUTS) if INPUTS.exists() else freeze()
    source = select(BASE_SRC, BASE)
    location = ROOT / "ordinary" / generation
    location.mkdir(parents=True, exist_ok=False)
    out = {}
    start = now()
    for stage in ("balanced", "base", "light"):
        result = baseline_case(location, stage, source)
        out[stage] = {"status": result["status"], "artifact": pin(location/stage/"RESULT.json")}
        if not result["owner_exit"]:
            break
    passed = len(out) == 3 and all(slot["status"] == "pass" for slot in out.values())
    put(location / "RESULT.json", {"status": "pass" if passed else "failed", "product": source,
                                 "inputs": pin(INPUTS), "cases": out, "wall_ns": now()-start, "models": 0})
    return passed


CANDIDATE_CASES = {
    "balanced": ("balanced", "base"),
    "same": ("balanced", "balanced"),
    "light_over_subtle": ("light", "subtle"),
    "foreground": ("balanced", "base"),
    "wrong_layer": ("base", "base"),
    "wrong_source": ("balanced", "base"),
}


def fixture_for(label, dossier, inputs):
    if label not in {"foreground", "wrong_layer", "wrong_source"}:
        return None

    def setup(leaf, owner, registration, content):
        if label == "foreground":
            raw = leaf / "ACTUAL_FOREGROUND.json"
            code = native_script(read(dossier), registration, "reference", raw)
            result = product.BASE.gui_qa(owner, "ACTUAL_OCCLUSION_053", code, leaf)
            need("049_FOREGROUND_VERIFIED" in result and read(raw)["status"] == "pass",
                 "Private foreground did not obscure the exact current reference ray")
        if label == "wrong_layer":
            original = read(dossier)
            checked(inputs["inputs"]["base"]["native"])
            array = checked(inputs["inputs"]["base"]["array"])
            with np.load(array, allow_pickle=False) as inputs_npz:
                slot = int(inputs_npz["material_slots"][1780])
                need(slot != original["reference_material_slot"], "Alternate native row is not wrong-layer")
                details = {"separate_native_material_row": 1780, "alternative_slot": slot,
                           "registered_slot": original["reference_material_slot"],
                           "polygon": int(inputs_npz["polygons"][1780]), "actual_archive": pin(array)}
            altered = leaf / "WRONG_LAYER_DOSSIER.json"
            put(altered, {**original, "reference_registered_triangle": 1780})
            content["local_refine"]["opposite_eye"] = {"dossier_path": str(altered),
                                                       "dossier_sha256": pin(altered)["sha256"]}
            put(leaf / "WRONG_LAYER_ACTUAL_NATIVE.json", details)
        if label == "wrong_source":
            pins = content["local_refine"]["local_profile"]
            valid = inputs["inputs"]["light"]
            receipt = old.ordinary037.local_copy(checked(valid["native"]), leaf/"ACTUAL_WRONG_BASELINE.json")
            data = old.ordinary037.local_copy(checked(valid["array"]), leaf/"ACTUAL_WRONG_BASELINE.npz")
            pins["before"] = {"receipt_path": receipt["path"], "receipt_sha256": receipt["sha256"],
                              "array_path": data["path"], "array_sha256": data["sha256"]}
            put(leaf / "WRONG_PROFILE_PROVENANCE.json", {"before_blend_stays": content["local_refine"]["review_file"],
                "before_profile_is_legitimate_other_source": valid["source"], "controlled_only_native_prior_pin": True})
        return content

    return setup


def references_are_readonly(reply, comparison):
    need(reply.get("read_only") is True and reply.get("writes") == comparison.get("writes") == 0,
         "Saved bilateral comparison did not retain the original read-only authority")


def verdict(label, before, current, reply, error, frozen):
    packet = reply.get("bilateral_change", {})
    references_are_readonly(reply, packet)
    if label in {"wrong_layer", "wrong_source"}:
        need(error and reply["status"] == packet["status"] == "unknown" and packet.get("reason"),
             f"{label} produced a factual comparative result from the wrong source")
        return {"negative_control": True, "unknown_reason": packet["reason"]}
    if label == "foreground":
        center = packet.get("representatives", {}).get("center", {})
        nom = center.get("nominal") or {}
        disrupted = (packet.get("status") == "unknown" or center.get("status") == "unknown" or
                     nom.get("status") == "unknown" or center.get("perturbations", {}).get("status") == "unknown")
        need(disrupted and "change_toward_reference_mm" not in nom,
             "Real reference-center obstruction still produced numeric center change")
        return {"negative_control": True, "center_unknown": True,
                "unknown_reason": packet.get("reason") or center.get("reason") or nom.get("reason")}

    need(not error and reply.get("status") == "reviewed" and packet.get("status") == "sampled", "No usable comparison")
    binding = packet["binding"]
    stamps = frozen["inputs"]
    need(binding["before_stage"] == before and binding["current_stage"] == current and
         binding["before_file_sha256"] == stamps[before]["source"]["sha256"] and
         binding["current_file_sha256"] == stamps[current]["source"]["sha256"], "Comparative endpoints not genuinely bound")
    common = packet["patch"]["common"]
    nominal = packet["patch"]["nominal"]
    center = packet["representatives"]["center"]
    need(common["total"] == 377 and common["valid"] > 0 and
         common["valid"]+common["missing_same_layer_or_visibility"]+common["missing_same_row_endpoints"] == 377,
         "Frozen denominator or coverage taxonomy changed")
    center_nominal = center["nominal"]["change_toward_reference_mm"]
    if label == "same":
        need(abs(center_nominal) < 1e-10,
             "Two exact copies of the same saved geometry reported a nonzero center change")
    else:
        need(center_nominal > .008, "Known actual positive control lacks a measurable center improvement")
    return {"before": before, "current": current, "common_patch": common, "nominal": nominal,
            "center": center, "largest_nominal_decline": packet["representatives"]["largest_nominal_decline"]}


def refuses(args_packet):
    reply, error, clock = args_packet
    detail = reply.get("bilateral_change", {})
    references_are_readonly(reply, detail)
    need(error and reply["status"] == detail["status"] == "unknown" and detail.get("reason")
         and "representatives" not in detail, "Wrong or stale reference published a comparison")
    return {"reason": detail["reason"], "clock": clock}


def candidate_case(location, label, source, dossier, frozen, prior_ref):
    current, before = CANDIDATE_CASES[label]
    leaf = location / label
    begun = now()
    result = {"status": "failed", "case": label, "selected": current, "baseline": before}
    setup = fixture_for(label, dossier, frozen)
    try:
        with owned(leaf, current, before, source, admitted_dossier=dossier, inlet=setup) as info:
            initial = native(info, "before")
            with product.repair.r1.client(leaf/"production", info["ordinary_config"], source["identity"]) as rpc:
                schema = catalog(rpc, leaf)
                client = SavedCaller(rpc, leaf, "production")
                registered = schema["reference_ref"]["const"]
                result["reference"] = registered
                need({"opposite_eye_change", "opposite_eye"} <= set(schema["profile_detail"]["enum"]),
                     "Native product catalog did not offer the intended saved reading")
                if label in {"balanced", "light_over_subtle"}:
                    old_body, error, call = client.review("DEFAULT_BILATERAL", "opposite_eye", registered)
                    current_values = old_body["opposite_eye_comparison"]
                    need(not error and current_values["section"]["status"] == "measured" and
                         "bilateral_change" not in old_body, "Default ordinary review changed shape or injected comparison")
                    result["legacy_default"] = call
                    if label == "light_over_subtle":
                        known = read(ROOT/"ordinary/baseline_001/light/ORDINARY_OLD_BILATERAL.json")["body"]
                        expected = known["opposite_eye_comparison"]
                        need(all(current_values[key] == expected[key] for key in
                             ("section", "patch", "registration", "registration_uncertainty")),
                             "Existing default on the archived light endpoint differs after the opt-in addition")
                body, error, elapsed = client.review("CHANGE_EVIDENCE", "opposite_eye_change", registered)
                result["change"] = elapsed
                result["evidence"] = verdict(label, before, current, body, error, frozen)
                if label == "balanced":
                    result["missing_reference"] = refuses(client.review("MISSING_REFERENCE", "opposite_eye_change"))
                    result["foreign_session"] = refuses(client.review("WRONG_SESSION", "opposite_eye_change",
                                                                        registered, alternate_session=SESSION+"-else"))
                if label == "light_over_subtle":
                    need(prior_ref and prior_ref != registered, "Cross-file reference control is not distinct")
                    result["stale_earlier_reference"] = refuses(client.review("WRONG_FILE_REFERENCE",
                                                                                "opposite_eye_change", prior_ref))
            after = native(info, "after")
            ordinary.assert_same(initial, after)
            need(initial["scope"] is None and not list((leaf/"delivery").rglob("*.*")),
                 "Read-only candidate wrote a delivery, opened scope or rendered an image")
            result.update(status="pass", unchanged_before=initial, unchanged_after=after,
                          wire=old.wire_identity(leaf/"production", source))
    except Exception:
        result.update(error=traceback.format_exc())
        print(result["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        result.update(wall_ns=now()-begun, product=source, models=0,
                      owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        put(leaf / "RESULT.json", result)
    return result


def candidate(generation, src, commit, dossier, *, export=False, cases=None):
    frozen = read(INPUTS)
    source = select(src, commit, export=export)
    location = ROOT / "ordinary" / generation
    location.mkdir(parents=True, exist_ok=False)
    cases = list(CANDIDATE_CASES) if cases is None else cases
    put(location/"PLAN.json", {"product": source, "input_pins": pin(INPUTS), "case_order": cases,
        "cases": {name: CANDIDATE_CASES[name] for name in cases}, "dossier": pin(dossier), "runner": pin(Path(__file__))})
    out = {}
    first = None
    start = now()
    for label in cases:
        result = candidate_case(location, label, source, dossier, frozen, first)
        if label == "balanced":
            first = result.get("reference")
        out[label] = {"status": result["status"], "artifact": pin(location/label/"RESULT.json")}
        if not result["owner_exit"]:
            break
    passed = len(out) == len(cases) and all(slot["status"] == "pass" for slot in out.values())
    put(location / "RESULT.json", {"status": "pass" if passed else "failed", "product": source,
                                  "inputs": pin(INPUTS), "cases": out, "wall_ns": now()-start, "models": 0})
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--generation", default="baseline_001")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--dossier", type=Path, default=DOSSIER)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--cases", nargs="+", choices=tuple(CANDIDATE_CASES))
    args = parser.parse_args()
    if args.mode == "freeze":
        freeze()
    elif args.mode == "baseline":
        raise SystemExit(0 if baseline(args.generation) else 1)
    else:
        need(args.source and args.commit and args.dossier, "Isolate the exact frozen candidate and dossier")
        raise SystemExit(0 if candidate(args.generation, args.source, args.commit, args.dossier,
                                        export=args.export, cases=args.cases) else 1)
