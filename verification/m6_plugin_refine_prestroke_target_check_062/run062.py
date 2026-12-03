"""Exercise the frozen two pre-stroke cases through an owned ordinary plugin connection."""
from pathlib import Path
import argparse
import re
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_yanyite_patch_060"))
import source060 as intake
from foreground062 import native_script


ROOT = intake.ROOT.with_name("M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062")
CONTRACT = "188119675996c1e5d71d4256e38aedb4fd8d5260:docs/M6_PLUGIN_REFINE_PRESTROKE_TARGET_CHECK_062_TASK.md"
BLOB = "f16742d456822fa6f87aa1d07d7d778afa612e43"
SESSION = "local-refine-062"
YANYITE = intake.ROOT/"annotation_001/frozen_public/INPUTS.json"
YUNHEX = ROOT.with_name("M6-PLUGIN-JOINT-REFINE-TARGET-027")/"intake/holdout.json"
old = intake.old
need, read, put, pin, checked = intake.need, intake.read, intake.put, intake.pin, intake.checked


def case_input(name):
    source = YANYITE if name.startswith("yanyite") else YUNHEX
    row = old.public_only(read(source))
    row["id"] = name
    need(row["asset"] == intake.headers()["current"] if source == YANYITE else
         row["asset"]["sha256"] == "7a289d56fb24fd61890619ba7da97fc21bfda266cd54d0b4b3e2c36903b289bf", "Fixture identity changed")
    return row, source


def bound_product(source, expected):
    old.ROOT, old.CONTRACT, old.CONTRACT_BLOB, old.SESSION = ROOT, CONTRACT, BLOB, SESSION
    observed = old.select(source)
    need(observed["commit"] == expected, "Actual ordinary product identity does not match")
    return observed


def configured(leaf, owner, row, source, support, original, *, foreground=False):
    base = original(leaf, owner, row, source, support, "A", None)
    data = read(base)
    local = data["local_refine"]
    need(not local.get("measurement") and not local.get("review_file"), "Only registered targets and current evidence qualify")
    local["guided_actions"] = True
    local["trial_limits"] = {"strengths": ["moderate"], "attempts": 1}
    target = leaf/"LIVE_PRESTROKE_062.json"
    put(target, data)
    if foreground:
        reg, visual = (read(checked(row[key])) for key in ("registration", "visual"))
        bank = row["sparse_targets"]
        bank = bank if "guides" in bank else read(checked(bank))
        selected, = [item for item in bank["guides"] if item["target_id"]==row["target_id"]]
        witness = leaf/"PHYSICAL_FOREGROUND.json"
        setup = old.BASE.gui_qa(owner, "062_NONCENTER_FOREGROUND", native_script(reg,visual,selected["points"],witness), leaf)
        need("062_PHYSICAL_DISTINCT_MARK_READY" in setup and read(witness)["status"]=="pass", "The real narrow foreground did not preserve binding")
    return target


def open_scope(rpc, leaf, row, registration):
    base = old.prior.OLD.service.BASE
    region = base.observe(rpc, registration)
    request = {**base.scope_request(region, registration), "goal": row["goal"]}
    body, wire = old.product_call(rpc, leaf, "ORDINARY_BIND", "bind", **request)
    put(leaf/"SCOPE.json", {"region": region, "arguments": request, "body": body, "is_error": wire["isError"]})
    return body, wire


def unchanged(leaf, owner, registration, before, before_probe, stage):
    native = old.native.capture_native(owner, leaf, stage, registration)
    need(old.equality(old.digested_geometry(native), old.digested_geometry(before))
         and old.BASE.probe(owner, leaf, stage.upper(), registration["object_name"]) == before_probe
         and not list((leaf/"delivery").glob("*.blend*")), "A pre-stroke read altered the actual isolated source")
    return pin(native)


def read_baseline(rpc, leaf, owner, row, registration, before, before_probe, *, mode, audit, external_change=False):
    need(mode == "read_only" and not external_change, "Bad baseline authorization")
    bound, wire = open_scope(rpc, leaf, row, registration)
    need(not wire["isError"] and bound["status"] == "bound", "Baseline must be the unchanged originally legal binding")
    scope = bound["scope_ref"]
    sparse, sparse_wire = old.product_call(rpc, leaf, "ORDINARY_SPARSE", "measure_sparse", scope_ref=scope, target_id=row["target_id"])
    regular, regular_wire = old.product_call(rpc, leaf, "ORDINARY_MEASURE", "measure", scope_ref=scope)
    audit.update(status="baseline_read_closed", bound=bound, sparse=sparse, sparse_is_error=sparse_wire["isError"],
                 other_current_read=regular, other_current_read_is_error=regular_wire["isError"],
                 exact_native_after=unchanged(leaf, owner, registration, before, before_probe, "after_all_reads"),
                 models=0, preview_requests=0)


def baseline(generation, name):
    row, source = case_input(name)
    path = ROOT/"ordinary"/generation
    path.mkdir(exist_ok=False,parents=True)
    source_identity = intake.selected_source()
    old.ROOT, old.CONTRACT, old.CONTRACT_BLOB, old.SESSION = ROOT, CONTRACT, BLOB, SESSION
    put(path/"PLAN.json", {"contract":CONTRACT, "case":pin(source), "exact_product":source_identity,
                          "historical_yanyite":pin(intake.ROOT/"engineering/diagnostic_001/A/STAGE.json"),
                          "operations":["source_region","bind","measure_sparse","measure"],"preview_attempts":0})
    with patch.object(old,"stage",read_baseline):
        actual = old.run_case(path/"A",row,arm="A",source_dir=intake.SOURCE,expected_commit=intake.COMMIT,mode="read_only")
    stage = read(path/"A/STAGE.json")
    ok = actual["status"]=="baseline_read_closed" and actual.get("gui_close",{}).get("status")=="pass"
    put(path/"RESULT.json", {"status":"pass" if ok else "failed", "raw":pin(path/"A/RESULT.json"),
                            "actual_old_sparse_status":stage.get("sparse",{}).get("status"),
                            "actual_old_regular_status":stage.get("other_current_read",{}).get("status")})
    return ok


def evaluate_candidate(generation, name, source, commit, *, variant):
    row, original = case_input(name)
    path = ROOT/"ordinary"/generation
    path.mkdir(parents=True,exist_ok=False)
    product = bound_product(source, commit)
    put(path/"PLAN.json", {"contract":CONTRACT,"case":pin(original),"product":product,"variant":variant,
                          "original_authorized_strength":"moderate","original_max_trials":1,
                          "model_sessions":0,"mesh_trial_allowed":variant=="preview_revert"})
    config = old.scope_config

    def serve(leaf,owner,row,source,support,arm,guide):
        return configured(leaf,owner,row,source,support,config,foreground=variant=="foreground")

    def stage(rpc, leaf, owner, row, registration, before, before_probe, *, mode, audit, external_change=False):
        need(mode=="read_only" and not external_change, "Unexpected candidate fixture operation")
        bound, reply = open_scope(rpc,leaf,row,registration)
        need(not reply["isError"] and bound["status"]=="bound", "Registered source no longer binds")
        args={"scope_ref":bound["scope_ref"],"target_id":row["target_id"]}
        standard,standard_wire=old.product_call(rpc,leaf,"DEFAULT_SPARSE","measure_sparse", **args)
        result,wire=old.product_call(rpc,leaf,"EXPLICIT_PRESTROKE","measure_sparse",**args,strength="moderate")
        audit.update(bound=bound, legacy_sparse=standard, legacy_sparse_is_error=standard_wire["isError"],
                     opt_in=result,opt_in_is_error=wire["isError"])
        need("prestroke_check" in result, "Actual ordinary B returned no pre-stroke diagnostic")
        audit["exact_after_reads"] = unchanged(leaf,owner,registration,before,before_probe,"after_qualified_reads")
        if variant == "preview_revert":
            need(name=="yunhex", "Only the independent previously qualified scene permits the one check of real preview")
            preview, preview_wire=old.product_call(rpc,leaf,"TRUE_QUALIFIED_TRIAL","preview",**args,edit="repair_sparse",strength="moderate")
            audit.update(preview=preview,preview_is_error=preview_wire["isError"])
            need(not preview_wire["isError"] and preview["status"]=="previewed", "The matched ordinary solver did not produce a draft")
            audit["native_trial"] = pin(old.native.capture_native(owner,leaf,"actual_qualified_preview",registration))
            reverted, revert_wire=old.product_call(rpc,leaf,"EXACT_REVERT","revert",preview_ref=preview["preview_ref"])
            need(not revert_wire["isError"] and reverted["status"]=="reverted" and reverted["base_evaluated_geometry_exact"],
                 "The single eligible preview was not restored")
            audit.update(revert=reverted,after_revert=unchanged(leaf,owner,registration,before,before_probe,"after_exact_revert"))
        if variant == "reject":
            wrong, denied=old.native.tool(rpc,leaf,"FOREIGN_SESSION",old.tool,
                                          {"session_id":"local-refine-062-foreign","op":"measure_sparse",**args,"strength":"moderate"})
            stale, stale_wire=old.product_call(rpc,leaf,"STALE_SCOPE","measure_sparse",
                                             scope_ref="local-refine-scope:"+("0"*32),target_id=row["target_id"],strength="moderate")
            forbidden, forbidden_wire=old.product_call(rpc,leaf,"FORBIDDEN_STRENGTH","measure_sparse",**args,strength="subtle")
            unsupported, unsupported_wire=old.product_call(rpc,leaf,"UNSUPPORTED_STRENGTH","measure_sparse",**args,strength="maximum")
            prior_scope=read(leaf/"SCOPE.json")["arguments"]
            forged, forged_wire=old.product_call(rpc,leaf,"FORGED_PROTECTION","bind",
                                                 **{**prior_scope,"protect":["unregistered_permissive_protection"]})
            audit["security_controls"]={"wrong_session":wrong,"stale_scope":stale,"forbidden_strength":forbidden,
                                        "unsupported_strength":unsupported,"forged_protection":forged}
            need(all(reply["isError"] and "prestroke_check" not in body for body,reply in (
                     (wrong,denied),(stale,stale_wire),(unsupported,unsupported_wire),(forged,forged_wire))),
                 "A rejected request acquired evidence above its authority")
            refused=forbidden["prestroke_check"]
            need(not forbidden_wire["isError"] and refused["decision"]=="strength_not_authorized"
                 and refused["total_displacement_cap_mm"] is None and refused["peak_displacement_cap_mm"] is None
                 and set(forbidden.get("next_actions",{})).isdisjoint({"preview","preview_full","preview_half","preview_if_selected"}),
                 "A read-only diagnostic of an unauthorized strength offered numerical or mutation authority")
            audit["after_controls"]=unchanged(leaf,owner,registration,before,before_probe,"after_refusals")
        audit["status"]="candidate_real_preflight_closed"

    with patch.object(old,"stage",stage), patch.object(old,"scope_config",serve):
        actual = old.run_case(path/"A",row,arm="A",source_dir=source,expected_commit=commit,mode="read_only")
    ok=actual["status"]=="candidate_real_preflight_closed" and actual.get("gui_close",{}).get("status")=="pass"
    put(path/"RESULT.json",{"status":"pass" if ok else "failed","case":name,"variant":variant,
                            "receipt":pin(path/"A/RESULT.json"),"product":product})
    return ok


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=["baseline","candidate"])
    cli.add_argument("generation")
    cli.add_argument("case",choices=["yanyite","yunhex"])
    cli.add_argument("--source", type=Path)
    cli.add_argument("--commit")
    cli.add_argument("--variant",choices=("read","foreground","preview_revert","reject"),default="read")
    opts=cli.parse_args()
    need(re.fullmatch(r"[a-z][a-z0-9_]+",opts.generation),"Invalid owned generation")
    if opts.phase=="baseline":
        done=baseline(opts.generation,opts.case)
    else:
        need(opts.source is not None and opts.commit, "Fixed candidate source and Git object required")
        done=evaluate_candidate(opts.generation,opts.case,opts.source,opts.commit,variant=opts.variant)
    raise SystemExit(0 if done else 1)
