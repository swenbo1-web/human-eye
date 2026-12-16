"""Perturb one owner binding at a time. No writes to registered assets."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import pin, verified, save, need


def run(root, install, target):
    sys.path.insert(0, str(install.resolve()))
    from human_eye_plugin import registered_strip as api
    need(Path(api.__file__).resolve().is_relative_to(install.resolve()), "wrong_module")
    request = json.loads((root/"CONTRACT.json").read_bytes())["request"]
    reg = pin(root/"nasal"/"REGISTRATION.json")
    meta = json.loads(verified(reg).read_bytes())
    info = json.loads(verified(meta["input"]).read_bytes())
    cap = json.loads(verified(meta["capture"]["current"]).read_bytes())
    alt = json.loads((root/"g010"/"REGISTRATION.json").read_bytes())
    pair = info["pair"]["sha256"]
    intent = api.ReferenceIntent(pair, "Registered surface", "same_index_from_owned_copy")
    ok = dict(pair_sha256=pair, intent=intent, request=request)
    rejected = []

    def reject(name, bound, reason="registration_mismatch", **kwargs):
        try:
            api.observe_registered(bound, **{**ok, **kwargs})
        except api.Unproved as error:
            need(str(error)==reason, name+" "+str(error))
            rejected.append(dict(name=name, pin=bound, reason=reason, observation_issued=False))
        else:
            raise AssertionError(name)

    reject("wrong_owner_pair", reg, pair_sha256="0"*64)
    reject("missing_intent", reg, intent=None)
    reject("unrelated_intent", reg,
           intent=api.ReferenceIntent(pair,"Registered surface","inferred_from_name"))
    reject("wrong_private_registration",pin(root/"g010"/"REGISTRATION.json"))
    reject("tampered_registration_pin",dict(reg,sha256="1"*64))
    reject("host_input_path_in_request",reg,"unsupported_view",request=dict(request,source=reg["path"]))
    reject("duplicate_station",reg,"unsupported_view",request=dict(request, starts_mm=[0,0]))
    reject("non_unit_direction",reg,"unsupported_view",request=dict(request,direction_xy=[0,2]))
    reject("station_work_limit",reg,"budget_exceeded",request=dict(request,starts_mm=list(range(33))))

    def forged(name, data, **kw):
        return save(target/(name+".json"),dict(data,**kw))

    cases = [
        ("swapped_capture",dict(current=meta["capture"]["historical"],
                                historical=meta["capture"]["current"])),
        ("other_case_capture",dict(meta["capture"], current=alt["capture"]["current"]))
    ]
    for name, values in cases:
        reject(name,forged(name,meta,capture=values))
    for name,edit,reason in [
        ("changed_corners",dict(matches=dict(cap["matches"],triangle_loops=False)),"registration_mismatch"),
        ("overlaid_mesh",dict(rendered_meshes=["Registered surface","foreground"]),"registration_mismatch"),
        ("xray",dict(xray=True),"unsupported_view"),
        ("changed_camera",dict(cameras=cap["cameras"][:1]),"registration_mismatch"),
        ("changed_source_order",dict(edges=dict(cap["edges"],sha256="3"*64)),"topology_mismatch"),
        ("changed_material",dict(materials=[dict(cap["materials"][0],name="Other")]),"material_mismatch"),
        ("stale_generation",dict(pid=cap["pid"]+1),"registration_mismatch")
    ]:
        changed=forged(name+"_capture",cap,**edit)
        reject(name,forged(name,meta,capture=dict(meta["capture"],current=changed)),reason)
    for name in ["new_photo","swapped_native","spoof_view","changed_unit","swapped_case_pair"]:
        edit=deepcopy(info)
        cur=edit["files"]["current"]
        hist=edit["files"]["historical"]
        if name=="new_photo":
            cur["views"]["front"]=hist["views"]["front"]
        if name=="swapped_native":
            cur["native"]=hist["native"]
        if name=="spoof_view":
            edit["sources"]["current"]["views"]["front"]["world_camera"][0][3] += .0001
        if name=="changed_unit":
            edit["sources"]["current"]["units_m"]=.001
        if name=="swapped_case_pair":
            edit["pair"]=json.loads(verified(alt["input"]).read_bytes())["pair"]
        changed=save(target/(name+"_input.json"),edit)
        reject(name,forged(name,meta,input=changed))
    timed = api.observe_registered(reg, deadline=time.perf_counter()-1, **ok)
    need(all(s["status"]=="unknown" and s["bounds"] is None and s["reasons"]==["budget_exceeded"]
             for s in timed["segments"]), "timeout_claimed_observed")
    good = api.observe_registered(reg,**ok)
    locked=json.loads((root/"nasal"/"OBSERVATION.json").read_bytes())
    need(all(good[k]==locked[k] for k in locked if k!="work"), "bad_recovery")
    return save(target/"REJECTIONS.json",dict(refused=rejected,count=len(rejected),
                deadline_unknown=len(timed["segments"]),full_recovery=True,source=pin(Path(api.__file__)),
                case_input=reg))


if __name__=="__main__":
    print(json.dumps(run(*(Path(p) for p in sys.argv[1:]))))
