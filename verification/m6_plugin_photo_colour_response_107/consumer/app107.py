"""Zero inference. Re-use the existing read-only App workspace and explicit plugin permissions."""
from pathlib import Path
import re
import secrets
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_colour_protection_choice_101/consumer"))
from app101 import carrier101, mount, decision, stock, old, attest, read, pin, need, checked, put

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107")
PUBLIC=ROOT.with_name("M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")/"source/NEW.json"
CONSUMER=ROOT/"consumer"


def lane():
    need(pin(PUBLIC)["sha256"]=="005b9cfd6eabf0d44603b4af0d80ef69969420975c3f32188b5e88c50d2d29c3","Source")
    entry=read(ROOT/"B_LOCK.json")["outputs"]["new"]
    step=checked(entry["forecast"])
    src=read(PUBLIC)["cases"]["texture"]
    path=Path(step).parent/"RESULT.json"
    r=read(path)
    need(r["case"]=="texture" and r["asset"]==src["blend"] and r["status"]=="trial_saved_verified"
         and r["source_unchanged"] and r["owned_close"]["process_reaped"]
         and not r["owned_close"]["released_port"]["any_listener"],"Native gate")
    need(read(checked(r["product"]))["product"]["commit"]=="377e361f6f53bdee4d2bacd7945c8c2c16d6537c","Product")
    need(entry["kept_channel"]=="G" and r["assessment"]==entry["forecast"],"Different operator proposal")
    return dict(slot=secrets.token_hex(4),case_key="texture",positive=True,strict=False,
                product=r["product"],preflight_step="retain",gallery=r["gallery"],
                native_receipt=pin(path),configuration=r["actual_config"],asset=src["blend"],
                object_name=src["object_name"],assessment=r["assessment"],native_preview=r["preview"],
                photos={k:src["views"][k]["file"] for k in ("front","oblique")},operations=sorted(stock.OPS))


def replay(leaf, lane, ask, key, tag, gallery=None):
    actual, receipt=old.replay(leaf,lane,ask,key,tag,gallery)
    if key=="assessment":
        prior=stock.real_receipt(lane[key])[2]
        need(prior["footprint"]["proposed"]==actual["footprint"]["proposed"],"Different texels or steps")
        a,b=[x["surround_reference"] for x in (prior,actual)]
        for stage in (lambda r:r["views"],lambda r:r["uniform_half"]["initial_views"]):
            for role,row in stage(a).items():
                for field in ("regression_counts_rgb","regression_pixels","rgb_sha256"):
                    need(row[field]==stage(b)[role][field],"Changed full-resolution response")
        need(a["uniform_half"]["kept_channel"]==b["uniform_half"]["kept_channel"],"Channel decision")
        receipt["response_checked"]=True
    return actual,receipt


def run(generation):
    need(re.fullmatch("p[0-9]{3}",generation),"New private preflight only")
    item=lane()
    leaf=CONSUMER/generation/item["slot"]
    need(not leaf.parent.exists(),"Previous preflight")
    approval=dict(native=item["native_receipt"],authenticated_input=pin(PUBLIC),gate=pin(ROOT/"B_LOCK.json"))
    with patch.multiple(stock,ROOT=ROOT,CYCLE=ROOT.name,CONSUMER=CONSUMER,PROMPT="",mount=mount,
                        replay=replay,carrier_execute=carrier101.execute,qualify_positive=decision,ROLES=old.ROLES):
        result=stock.execute(leaf,item,False,None,approval)
    print(leaf,result["status"],result.get("count_actual_turns"),flush=True)
    if result["status"]=="client_preflight_pass":
        print(put(leaf/"APP_ZERO_MODEL_ATTESTATION.json",attest(leaf,item,result)))
        return 0
    return 1


if __name__=="__main__":
    raise SystemExit(run(sys.argv[1]))
