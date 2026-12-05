"""Bind model-received preview PNG roles by actual geometry, not by publication."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_m4_guided_refine_082/scoring"))
from nomination082 import pin,read,save,wire
from transport082 import app_basis,combined_service


PRIOR_ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082")
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083")
REQUIRED = {"closeup_before","closeup_preview","portrait_before","portrait_preview"}


def checked_roles(call):
    body=call["body"]
    photos=body.get("images")
    if call["operation"] != "view_preview" or call["status"] != "preview_view" or not isinstance(photos,list):
        return []
    native=body["preview_ref"]
    stages={"before":body["base_geometry_sha256"],"preview":body["evaluated_geometry_sha256"]}
    returned={item["content_index"]:item for item in call["images"]}
    public=body.get("originals_delivery") or {}
    file_matches=[]
    for role in photos:
        if role.get("role") not in REQUIRED or not isinstance(role.get("content_index"),int):
            continue
        picture=returned.get(role["content_index"])
        if (not picture or role["preview_ref"]!=native or role["evaluated_geometry_sha256"]!=stages[role["state"]] or
                role["sha256"]!=picture["sha256"] or role["bytes"]!=picture["bytes"] or
                [role["width"],role["height"]]!=list(picture["size"])):
            raise ValueError("A required role lost its native PNG, geometry, or resolved index")
        links=[value for value in public.get("files",[]) if value["role"]==role["role"] and value["sha256"]==role["sha256"]]
        file_matches.append({"role":role["role"],"state":role["state"],"draft":native,"content_index":role["content_index"],
                             "geometry_sha256":role["evaluated_geometry_sha256"],"sha256":picture["sha256"],
                             "bytes":picture["bytes"],"size":list(picture["size"]),"camera":role["camera"],
                             "published_same_role":pin(wire.checked(links[0])) if len(links)==1 else None})
    return file_matches


def picture_gate(calls,events):
    receipts=[]
    for call in calls:
        roles=checked_roles(call)
        if not roles or not call["execution_id"]:
            continue
        dedup=defaultdict(set)
        for event in events["model_images"]:
            for known in event["match"]:
                if known["execution_id"] == call["execution_id"]:
                    key=(known["content_index"],event["sha256"],tuple(event["size"]))
                    dedup[key].add((event["at_ns"],event["rx_offset"]))
        for picture in roles:
            seen=sorted(dedup[picture["content_index"],picture["sha256"],tuple(picture["size"])])
            picture["model_receipts"]= [{"at_ns":when,"rx_offset":offset} for when,offset in seen]
        disposition=[]
        for other in calls:
            if other["operation"] in {"commit","revert"} and other["arguments"].get("preview_ref")==roles[0]["draft"]:
                identity=other["execution_id"]
                when=events["execution_starts"].get(identity,{}).get("at_ns")
                first={r["role"]:r["model_receipts"][0]["at_ns"] for r in roles if r["model_receipts"]}
                disposition.append({"execution_id":identity,"status":other["status"],"operation":other["operation"],
                                    "started_ns":when,"all_four_before_decision":when is not None and REQUIRED<=first.keys()
                                    and all(at<=when for at in first.values())})
        by_role={row["role"]:row for row in roles}
        receipts.append({"view_execution_id":call["execution_id"],"draft":roles[0]["draft"],"roles":roles,"decisions":disposition,
                         "all_four_distinct_pngs_received":REQUIRED<=by_role.keys() and len({row["sha256"] for row in roles
                             if row["model_receipts"]})==4,
                         "closeup_same_camera":all(role in by_role for role in ("closeup_before","closeup_preview")) and
                             by_role["closeup_before"]["camera"]==by_role["closeup_preview"]["camera"],
                         "portrait_same_camera":all(role in by_role for role in ("portrait_before","portrait_preview")) and
                             by_role["portrait_before"]["camera"]==by_role["portrait_preview"]["camera"]})
    return receipts


def replay_082():
    prior=PRIOR_ROOT / "consumer/formal_001"
    gates={}
    with patch.object(wire,"ROOT",PRIOR_ROOT):
        for name in ("artec_A","artec_B"):
            leaf=prior / name
            calls,pngs,_=combined_service(leaf,wire.gallery("artec"))
            events=app_basis.client_trace(leaf,calls,pngs,app_basis.legacy.turns(leaf))
            got=picture_gate(calls,events)
            if not (len(got)==1 and got[0]["all_four_distinct_pngs_received"] and
                    all(row["all_four_before_decision"] for row in got[0]["decisions"])):
                raise ValueError(f"Frozen actual 082 comparison failed replay: {name}")
            gates[name]={"prior_raw_app_input":pin(leaf/"app_protocol/RX.jsonl"),"actual_model_role_gate":got}
    return {"case":"082 historical actual model input, no additional service or model execution",
            "prior_original_audit":pin(prior / "AUDITED.json"),"corrected_before_portrait_matches":gates}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--replay-082-out",type=Path,required=True)
    args=cli.parse_args()
    save(args.replay_082_out,replay_082())
