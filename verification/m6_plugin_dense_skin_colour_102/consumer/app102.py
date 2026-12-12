"""Frozen ordinary App path. Two subscribed prompts. Third preflight is never a model turn."""
from argparse import ArgumentParser
from pathlib import Path
import json
import re
import secrets
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_colour_protection_choice_101/consumer"))
import app101 as prior
from app101 import carrier101, mount, decision, stock, old, attest, read, pin, need, checked, put, digest

CYCLE = "M6-PLUGIN-DENSE-SKIN-COLOUR-102"
ROOT = Path("D:/HumanEye/runs") / CYCLE
CONSUMER = ROOT / "consumer"
PUBLIC = ROOT / "source/primary_001/PUBLIC.json"
PLAN = CONSUMER / "INPUT_FROZEN.json"
PLANNING = "a2fcc65b8cd81d639a759a651850b043c786b65e"
PRODUCT = "d7d28cba91a62028533f7d145571360552fa2724"
CONTRACT = "docs/M6_PLUGIN_DENSE_SKIN_COLOUR_102_TASK.md"


def material():
    task = subprocess.check_output(["git", "show", f"{PLANNING}:{CONTRACT}"], cwd=HERE)
    path = prior.ROOT / "intake/FORMAL_FRAMES.json"
    prompts = [read(path)[k]["original_user"] for k in ("s01", "s02")]
    source = read(PUBLIC)["cases"]["texture"]
    photos = [source["views"][k]["file"] for k in ("front", "oblique")]
    for p in photos:
        stock.prior.png(p)
    baseline = read(prior.PLAN)["manifest"]
    need(prompts == baseline["prompts"][:2] and baseline["authorities"] ==
         [sorted(stock.OPS),sorted(stock.OPS-{"commit"}),sorted(stock.OPS)], "Different historical task")
    return dict(task=CONTRACT, sha256=digest(task.decode("utf8")), planning=PLANNING,
                original=pin(path), prompts=prompts, user_utf8_sha256=[digest(t) for t in prompts],
                photos=photos, model="gpt-5.6-sol", effort="medium", cap=18, seconds=480, trials=1,
                authorities=baseline["authorities"], preflight_actions=["retain","strict","strict"],
                formal_count=2, candidate=PRODUCT)


def frozen():
    data = read(PLAN)
    need(data["manifest"] == material() and len(set(data["slots"])) == 3, "Changed input")
    return data


def lane(idx, native, plan):
    r = read(old.owned(native, ROOT/"engineering"))
    src = read(PUBLIC)["cases"]["texture"]
    expected = "strict_pretrial_refusal" if idx else "trial_saved_verified"
    need(r["status"] == expected and r["case"] == "texture" and r["asset"] == src["blend"]
         and r["source_unchanged"] and r["owned_close"]["process_reaped"]
         and not r["owned_close"]["released_port"]["any_listener"], "Unqualified engineering")
    need(read(checked(r["product"]))["product"]["commit"] == PRODUCT, "Other product")
    req, err, received, _ = stock.real_receipt(r["assessment"])
    need(req["box"] == r["actual_box"] and not err and req["compare_surround_reference"] is True
         and not req.get("preserve_outside_photo_pixels") and received["protection_choice"]["selected"] is None,
         "Missing ordinary neutral forecast")
    return dict(slot=plan["slots"][idx],case_key="texture",positive=True,strict=bool(idx),
                preflight_step=plan["manifest"]["preflight_actions"][idx],gallery=r["gallery"],
                native_receipt=native,product=r["product"],configuration=r["actual_config"],asset=src["blend"],
                object_name=src["object_name"],assessment=r["assessment"],native_preview=r.get("preview"),
                photos={k:src["views"][k]["file"] for k in ("front","oblique")},
                operations=plan["manifest"]["authorities"][idx])


def verify(path, item):
    result = read(path)
    leaf = path.parent
    need(result["status"]=="client_preflight_pass" and result["candidate"] == item["product"]
         and read(leaf/"OWNED_INPUT.json")["cases"]["holdout"] == mount(item), "Different preflight")
    report = attest(leaf, item, result)
    receipt = leaf/"APP_ZERO_MODEL_ATTESTATION.json"
    need(report["app"] == read(receipt)["app"] and report["strict_selected"] == item["strict"], "Receipt")
    if item["strict"]:
        need(result["native_before"]==result["native_after"] and result["texture_before"]==result["texture_after"]
             and not list((leaf/"delivery").glob("*.blend")),"Strict changed")
    else:
        keep = result["preflight"]["ordinary_draft_lifecycle"]
        need(keep["verified"] and keep["active_native"]==result["texture_after"] and
             [checked(keep["save"])]==list((leaf/"delivery").glob("*.blend")), "Unverified save")
    wire, app = read(leaf/"SERVICE_WIRE.json"), read(leaf/"THREAD_START.json")
    need(wire["read_only_operations"] == item["operations"] and
         app["sandbox"] == {"type":"readOnly","networkAccess":False} and not app["instructionSources"], "Authority")
    return pin(receipt), json.dumps(read(leaf/"VISIBLE_CATALOG.json"),sort_keys=True).replace(
        "appearance-"+item["slot"], "appearance-<session>")


def main():
    cli=ArgumentParser()
    cli.add_argument("phase", choices=["freeze","preflight","qualify","formal"])
    cli.add_argument("index",nargs="?",type=int,choices=[1,2,3])
    cli.add_argument("--native",type=Path)
    cli.add_argument("--ready",nargs=3,type=Path)
    cli.add_argument("--checks",nargs="+",type=Path)
    cli.add_argument("--go")
    cli.add_argument("--generation",default="p001")
    a=cli.parse_args()
    if a.phase=="freeze":
        CONSUMER.mkdir(parents=True,exist_ok=True)
        print(put(PLAN,{"manifest":material(),"slots":[secrets.token_hex(4) for _ in range(3)]}))
        return
    plan=frozen()
    gate=CONSUMER/"QUALIFICATION.json"
    if a.phase=="qualify":
        receipts, catalogs=[],[]
        for idx,path in enumerate(a.ready):
            p=old.owned(pin(path),CONSUMER)
            receipt, catalog=verify(p,lane(idx,read(p)["plan"]["native"],plan))
            receipts.append(receipt)
            catalogs.append(catalog)
        need(len(set(catalogs))==1 and a.checks,"Require real qualification and originals")
        print(put(gate,dict(plan=pin(PLAN),verified=list(map(pin,a.ready)),attestations=receipts,
                            visible_catalogue_equal=True,external_checks=list(map(pin,a.checks)),script=pin(__file__))))
        return
    i=a.index-1
    item=lane(i,pin(a.native),plan)
    formal=a.phase=="formal"
    need(re.fullmatch("m[0-9]+" if formal else "p[0-9]+",a.generation), "New generation required")
    ready=None
    approval={"frozen":pin(PLAN),"native":item["native_receipt"]}
    if formal:
        q=read(gate)
        need(i<2 and a.go==pin(gate)["sha256"] and q["script"]==pin(__file__) and q["plan"]==pin(PLAN),
             "Real qualification or authorized launch missing")
        for proof in q["external_checks"]:
            checked(proof)
        path=old.owned(q["verified"][i],CONSUMER)
        need(verify(path,item)[0]==q["attestations"][i],"Wrong preflight receipts")
        ready=read(path)
        need(not (CONSUMER/("FORMAL_CLAIM_"+item["slot"]+".json")).exists() and all(
            (CONSUMER/("FORMAL_CLAIM_"+slot+".json")).exists() for slot in plan["slots"][:i]), "No retry")
        approval.update(ready=pin(path),qualification=pin(gate))
    leaf=CONSUMER/a.generation/item["slot"]
    with patch.multiple(stock,ROOT=ROOT,CYCLE=CYCLE,CONSUMER=CONSUMER, PROMPT=plan["manifest"]["prompts"][min(i,1)],
                        mount=mount,replay=old.replay,carrier_execute=carrier101.execute,
                        qualify_positive=decision,ROLES=old.ROLES):
        result=stock.execute(leaf,item,formal,ready,approval)
    if not formal and result["status"]=="client_preflight_pass":
        print(put(leaf/"APP_ZERO_MODEL_ATTESTATION.json",attest(leaf,item,result)))
    return int(result["status"]!=("turns_completed" if formal else "client_preflight_pass"))


if __name__=="__main__":
    raise SystemExit(main())
