"""Offline gate from the real App records, including the two initial verifier errors."""
from app101 import (CONSUMER, ROOT, PLAN, HERE, ordinary, frozen, need, stock,
                    attest, carrier101, read, put, checked, pin, mount, lane)


def close_proof(leaf):
    check = stock.prior.inherited.production.host.prior.earlier.APP.clean_relay
    data = read(leaf / "RESULT.json")
    return {file.parent.name: check(file.parent, data["app_close"])
            for file in (leaf / "service_wire").glob("*/SPAWN.json")}


def revised_save(leaf):
    result = read(leaf / "RESULT.json")
    need(result["status"] == "failed" and result["failure"].endswith(
        "ValueError: The colour-only App changed actual coordinates, keys, or normals\n"),
        "Unexpected App failure")
    detail = result["preflight"]["ordinary_draft_lifecycle"]
    need(result["texture_after"] == detail["active_native"] and detail["verified"] and
         carrier101.same_geometry(result) and detail["original_native"] == result["texture_before"],
         "The actual saved colour trial did not preserve its evaluation")
    cold = ROOT / "fixture/APP_001/COLD_CHECK.json"
    fresh = read(cold)
    need(fresh["actual_ordinary_result"] == pin(leaf/"RESULT.json") and
         fresh["active_or_saved_file"] == detail["save"] and fresh["preview_ref"] == detail["preview_ref"]
         and fresh["all_actual_owners_inside"] and fresh["same_state_and_active_layer_pixels_exact"]
         and not any(fresh["zero_bounce_and_base_only_outside"].values()) and
         fresh["native_changed"] > 0 and [checked(detail["save"])] == list((leaf/"delivery").glob("*.blend")),
         "Independent result not qualified")
    diff = sorted(k for k,v in result["native_before"].items() if v != result["native_after"][k])
    need(diff == ["state_sha256", "static_sha256"], "Additional native changes")
    return {"original_failure":result["failure"], "cold":pin(cold), "changed_hashes":diff,
            "reason":"static and state include local slot names and face assignments. Independent saved layer, "
                     "same-geometry native hashes and both original rendered views were checked separately."}


def verify():
    plan = frozen()
    slots = plan["slots"]
    primary = CONSUMER/"p001"/slots[0]
    failure = CONSUMER/"p001"/slots[1]
    strict_prior = read(failure/"RESULT.json")
    need("is still present" in strict_prior["failure"] and
         strict_prior["preflight"]["ordinary_draft_lifecycle"]["strict"] and
         not strict_prior["count_actual_turns"], "Unexpected first strict preflight")
    close = close_proof(failure)
    verified, evidence, permissions = [], [], []
    change = revised_save(primary)
    for i, path in enumerate([primary, CONSUMER/"p002"/slots[1], CONSUMER/"p002"/slots[2]]):
        result = read(path/"RESULT.json")
        item = lane(i, result["plan"]["native"], plan)
        need(read(path/"OWNED_INPUT.json")["cases"]["holdout"] == mount(item), "Lane differs from frozen")
        report = attest(path, item, result)
        receipt = path/"APP_ZERO_MODEL_ATTESTATION.json"
        if not i:
            report["actual_recheck"] = change
            if not receipt.exists():
                put(receipt,report)
            need(read(receipt)["actual_recheck"] == change, "Original check differs")
        else:
            need(result["status"]=="client_preflight_pass" and result["native_before"] == result["native_after"]
                 and result["texture_before"] == result["texture_after"] and not list((path/"delivery").glob("*.blend"))
                 and read(receipt)["strict_selected"], "A strict control changed the original")
        wire, protocol = read(path/"SERVICE_WIRE.json"), read(path/"THREAD_START.json")
        need(wire["read_only_operations"] == item["operations"] and
             protocol["sandbox"] == {"type":"readOnly","networkAccess":False} and
             not protocol["instructionSources"], "Sandbox or permissions differ")
        import json
        visible = json.dumps(read(path/"VISIBLE_CATALOG.json"), sort_keys=True).replace(
            "appearance-"+item["slot"], "appearance-<session>")
        if i==0:
            catalogue = visible
        need(catalogue == visible, "Real App catalogue varies by lane")
        verified.append(pin(path/"RESULT.json"))
        evidence.append(pin(receipt))
        permissions.append(dict(app_sandbox=protocol["sandbox"], real_ops=wire["read_only_operations"],
                                permission_file=pin(path/"SERVICE_WIRE.json"), thread=pin(path/"THREAD_START.json"),
                                visible=pin(path/"VISIBLE_CATALOG.json"), explicit_strict=report["strict_selected"]))
    evidence_100 = {}
    for slot in ("s01", "s02"):
        original = ordinary.PRIOR_FORMAL/slot/"SERVICE_WIRE.json"
        prior = read(original)["read_only_operations"]
        need(prior == permissions[len(evidence_100)]["real_ops"], "Original relay grant differs")
        evidence_100[slot] = {"receipt":pin(original),"ops":prior}
    report = {"manifest":pin(PLAN), "verified":verified, "independent_cold":change, "app_evidence":evidence,
              "permissions":permissions, "unchanged_original_grants":evidence_100,
              "identical_visible_catalogue_except_opaque_session_id":True,
              "first_strict_attempt":pin(failure/"RESULT.json"),"first_strict_relay_exit_rechecked":close,
              "scripts":[pin(HERE/name) for name in ("app101.py","qualify101.py","carrier101.py")]}
    print(put(CONSUMER/"QUALIFICATION.json",report))


if __name__ == "__main__":
    verify()
