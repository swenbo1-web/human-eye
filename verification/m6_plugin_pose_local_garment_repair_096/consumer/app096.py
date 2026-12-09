"""Bind the actual ordinary App and one-shot natural lanes to the 096 owned sources."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_posed_garment_contact_095/consumer"))
from app095 import checked, need, pin, png, put, read
import app095 as carrier
import audit_app095 as audit


CYCLE = "M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096"
ROOT = carrier.ROOT.with_name(CYCLE)
CONS = ROOT / "consumer"
SOURCE = ROOT / "fixture/release_001/PUBLIC.json"
CONTRACT = "046bf8305dd37139839b7be8054148fd3849aae1:docs/M6_PLUGIN_POSE_LOCAL_GARMENT_REPAIR_096_TASK.md"
TASK_SHA = sha256(subprocess.check_output(["git", "show", CONTRACT], cwd=HERE)).hexdigest()
SLOT = "near"
EXPECTED = 49.34375
OPS = {carrier.INSPECT, carrier.VIEW}
PROMPT = (HERE / "NEAR_PROMPT.txt").read_text(encoding="utf8").rstrip("\n")


def within(proof, parent):
    path = checked(proof)
    need(path.is_relative_to(parent.resolve()), f"Evidence leaves its owned directory {parent}")
    return path


def base(field, fold):
    return read(within(field, fold))


def mount(lane):
    return {**lane, "case": "wind", "specimen": "holdout", "arm": "B", "editable": False,
            "operator_m4": False, "new_strokes": 0, "reviewed_draft_decision": False,
            "session": f"pose-local-096-{SLOT}", "continuation_actions": False,
            "observation_to_trial": False, "reinspection": False, "cap": carrier.CAP, "window_ns": carrier.WINDOW,
            "operations": sorted(OPS), "registration": {"object_name": lane["object_name"]}}


def lane_from(native):
    if isinstance(native, Path):
        native = pin(native)
    result = base(native, ROOT / "engineering")
    selected = read(SOURCE)["cases"][SLOT]
    need(result["status"] == "near_ordinary_qualified" and result["frame"] == EXPECTED
         and result["native_unchanged"] and result["asset_unchanged"] and result["asset"] == selected["blend"]
         and result["owned_close"]["process_reaped"] and not result["owned_close"]["released_port"]["any_listener"],
         "Physical pose is not the confirmed closed ordinary case")
    photographs = next(iter(selected["photos"].values()))
    photos = {view: {k: photographs[view][k] for k in ("path", "sha256", "bytes")}
              for view in ("front", "oblique")}
    for photo in photos.values():
        png(photo)
    return {"task_sha": TASK_SHA, "prompt_sha": pin(HERE / "NEAR_PROMPT.txt"),
            "slot": SLOT, "case_key": SLOT, "object_name": selected["object_name"],
            "rig_name": selected["rig"], "asset": selected["blend"], "photos": photos,
            "product": result["product"], "configuration": result["configuration"], "ordinary_result": native,
            "reads": [result["contact"], result["originals"]]}


def qualify(leaf, lane, ask):
    observations = []
    token = None
    for index, receipt in enumerate(lane["reads"], 1):
        within(receipt, ROOT / "engineering")
        args, error, expected, media = carrier.real_receipt(receipt)
        need(not error and args["op"] in OPS, "Operation must be a genuine allowed read")
        args = {**args, "session_id": lane["session"]}
        if args["op"] == carrier.VIEW:
            need(bool(token), "Photo request must be on the actual App observation")
            args["observation_ref"] = token
        tag = f"ACTUAL_APP_READ_{index:02d}"
        raw, body = ask(tag, carrier.TOOL, args)
        need(not raw.get("isError", True) and body["status"] == expected["status"]
             and body["writes"] == 0 and body["read_only"] is True
             and body["scene_restoration"]["exact_state_verified"] is True
             and body["coverage"] == expected["coverage"] and body["limitations"] == expected["limitations"]
             and carrier.sample_identity(body) == carrier.sample_identity(expected),
             "Actual App and ordinary native contact evidence differ")
        files, fetched = carrier.originals(body, raw)
        need(len(files) == 2 and {row["view"] for row in files} == {"front", "oblique"}
             and [item["sha256"] for item in fetched] == [item["sha256"] for item in media],
             "Actual App originals do not match both native photographs")
        text = raw["content"][0]["text"]
        early = {key: text.find(f'"{key}"') for key in ("sample_findings", "originals_delivery", "coverage")}
        need(all(0 <= offset < 16_000 for offset in early.values()), "App evidence too late in the carrier")
        token = body["observation_ref"]
        observations.append({"receipt": pin(leaf / f"{tag}.json"), "expected_stdio": receipt, "request": args,
                             "sample_findings": body["sample_findings"], "originals": files,
                             "evidence_positions": early, "actual_text_chars": len(text)})
    return {"reads": observations, "model_turns": 0}


def preflight_for(path, lane):
    result = base(path, CONS)
    leaf = Path(path["path"]).parent
    spec = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
    need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0
         and not result.get("submission_audit_failed") and result["native_before"] == result["native_after"]
         and carrier.prior.was_closed(leaf, result) and spec == mount(lane),
         "Exact lane lacks passed actual ordinary App evidence")
    for entry in result["preflight"]["reads"]:
        for file in entry["originals"]:
            png(file)
    return result


def app(generation, lane, preflight=None, decision=None):
    leaf = CONS / generation / SLOT
    with (patch.multiple(carrier, ROOT=ROOT, CONS=CONS, CYCLE=CYCLE, PROMPT=PROMPT, mount=mount,
                         qualify=qualify), patch.multiple(carrier.prior, ROOT=ROOT)):
        output = carrier.execute(leaf, lane, decision is not None, preflight, decision)
    return output


def audit_formal(leaf):
    with patch.multiple(audit, ROOT=ROOT, CONS=CONS):
        return audit.formal(leaf / "RESULT.json")


def authorize(lane, preflight, independent, reverse, out):
    preflight_for(preflight, lane)
    native = base(lane["ordinary_result"], ROOT / "engineering")
    second = base(reverse, ROOT / "engineering")
    truth = base(independent, ROOT / "fixture")
    for source, actual in (("near", native), ("reverse_near", second)):
        reference = truth[source]
        row = actual["sample"]
        need(actual["status"] == "near_ordinary_qualified" and actual["asset"] == reference["source"]
             and actual["frame"] == reference["pose_frame"] and row["crossing_pairs"] == 0
             and not reference["observations"]["strict_crossings"]
             and abs(row["clearance"]["distance_mm"] - reference["observations"]["distance_mm"]) <= 1e-8,
             "Ordinary true pose result differs from the separately cold-opened geometry")
    need(out.parent.resolve() == CONS, "The immutable approval must be owned by this 096 run")
    return put(out, {"slot": SLOT, "ordinary_result": lane["ordinary_result"], "prompt_sha": lane["prompt_sha"],
                     "app": preflight, "reverse_ordinary_result": reverse,
                     "independent": independent, "formal_questions": 1})


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "authorize", "formal", "audit"))
    cli.add_argument("generation")
    cli.add_argument("--native", type=Path)
    cli.add_argument("--approval", type=Path)
    cli.add_argument("--approval-sha")
    cli.add_argument("--independent", type=Path)
    cli.add_argument("--reverse", type=Path)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a fresh private App generation")
    leaf = CONS / args.generation / SLOT
    if args.phase == "audit":
        print(put(leaf / "FORMAL_EVIDENCE.json", audit_formal(leaf)))
        return 0
    lane = lane_from(args.native)
    if args.phase == "authorize":
        print(authorize(lane, pin(leaf / "RESULT.json"), pin(args.independent), pin(args.reverse), args.approval))
        return 0
    if args.phase == "preflight":
        result = app(args.generation, lane)
        if result["status"] == "client_preflight_pass":
            preflight_for(pin(leaf / "RESULT.json"), lane)
            return 0
        return 1
    decision = pin(args.approval)
    need(decision["sha256"] == args.approval_sha, "Approval digest differs")
    permit = base(decision, CONS)
    need(permit["slot"] == SLOT and permit["ordinary_result"] == lane["ordinary_result"] and
         permit["prompt_sha"] == lane["prompt_sha"] and permit["formal_questions"] == 1 and
         not (CONS / f"FORMAL_CLAIM_{SLOT}.json").exists(), "Formal slot already consumed or mismatched")
    preflight = preflight_for(permit["app"], lane)
    result = app(args.generation, lane, preflight, decision)
    print(put(leaf / "FORMAL_EVIDENCE.json", audit_formal(leaf)))
    return int(result["status"] != "turns_completed")


if __name__ == "__main__":
    raise SystemExit(main())
