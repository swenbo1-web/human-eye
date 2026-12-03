"""Ask the ordinary assessor to keep the same skin under healthy and altered light."""
from copy import deepcopy

from trial import OLD, ROOT, need, old, production, put, read


def drive(case,leaf,owner,client,lane,result):
    reg=lane["registration"]
    subject=reg["object_name"]
    before=old.base.probe(owner,leaf,"NATIVE_BEFORE_CONTROL",subject)
    slot=old.Slot(leaf,client)
    found,envelope=production.call_assess(slot,"ASSESS_072_LIGHT_CONTROL",reg,reg["source_triangle"])
    result["assessed"]=found
    need(not envelope["isError"] and found.get("status")=="kept"
         and found.get("reason")=="registered_shading_already_matches_reference"
         and "next_requests" not in found and found["writes"]==0,
         "Uninjured direction control must be kept regardless of light")
    after=old.base.probe(owner,leaf,"NATIVE_AFTER_CONTROL",subject)
    need(after==before and not list((leaf/"delivery").glob("*.blend")),"Read-only control wrote or changed a pose")
    result["status"]="healthy_control_kept"


if __name__=="__main__":
    initial=read(ROOT/"permission_001/INPUTS.json")["cases"]["face_independent"]
    negative=ROOT/"negative_001"
    scope={}
    for name,file in (("face_healthy","HEALTHY_APPROVED.json"),("face_light_only","LIGHT_APPROVED.json")):
        scope[name]={**deepcopy(initial),"asset":read(negative/file)["asset"]}
    input_path=ROOT/"CONTROL_INPUTS.json"
    put(input_path,{"cases":scope,"intent":"read-only ordinary deny check, no preview or save"})
    production.ROOT,production.SESSION,production.drive=ROOT,"visible-seam-controls-072",drive
    for case in scope:
        production.launch("controls_001",OLD,input_path,case)
