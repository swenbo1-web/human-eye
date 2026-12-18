"""Post-selection receipt checks at A and B. No old photo or operation ticket is accepted."""
import json
import sys
from pathlib import Path
from time import perf_counter
from math import dist
import base64

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import (AMB, HERE, HARNESS, BOX, ensure_isolated, need, pin, read, loaded, save, verify, hashed,
                   verify_sources, sources_lock)
import lab

ROLES = ("current","base","split")


def new_plan(tablefile,dest):
    rows = loaded(tablefile)
    dest.mkdir()
    index = rows["index"]
    plan = loaded(index["lock"])
    verify_sources(plan["files"])
    requests,missing = {},{}
    for k in plan["order"]:
        if not k.endswith("2"):
            continue
        data = loaded(rows["issued"][k])
        pair = data["pairs"].get("split")
        if not pair or not pair["issued"]:
            missing[k] = data.get("reason", (pair or {}).get("prior",{}).get("status","unavailable"))
            continue
        reg = loaded(loaded(data["measurement"])["plans"])
        requests[k] = dict(registrations={v:reg["current"][v] for v in ROLES}, result=rows["issued"][k],
                    marks={a:pair["window"]["centres"][a] for a in ("A","B")})
    need(len(missing)+len(requests)==6)
    return save(dest/"LOCK.json",dict(root=tablefile,missing=missing,selected=requests,
               method=sources_lock([HERE/"reissue.py"]), deployment=index["deployment"],
               rounds=ROLES, extra="integer rounding is an independent sensitivity control"))


def wire_check(folder):
    wire = read(folder/"WIRE.json")
    need(wire["eof"])
    for j,line in enumerate(wire["records"],1):
        need(j==line["id"])
        source = folder/("rpc-%02d"%j)
        tx,rx = (source/"TX.bin").read_bytes(),(source/"RX.bin").read_bytes()
        if line.get("png"):
            rx = rx.replace(b"<ORIGINAL_PNG_BASE64>",base64.b64encode(verify(line["png"]).read_bytes()))
        need(hashed(tx)==line["tx"] and hashed(rx)==line["rx"] and len(tx)==line["tx_size"]
             and len(rx)==line["rx_size"] and read(source/"TX.bin")["id"]==json.loads(rx)["id"]==j)
    return wire


def one(lockfile,key,role,root):
    begin = perf_counter()
    manifest = loaded(lockfile)
    verify_sources(manifest["method"])
    dep = loaded(manifest["deployment"])
    entry = manifest["selected"][key]
    reg = loaded(entry["registrations"][role])
    current = reg["current"]
    chosen = loaded(entry["result"])["pairs"]["split"]["window"]["centres"]
    need(entry["marks"]=={k:chosen[k] for k in ("A","B")})
    sys.path[:0] = [str(HARNESS),str(AMB)]
    from kit_acceptance import templates,check_kit,MEASURE
    from host_lab import KIT_INDEX
    kit = Path(dep["kit"]).resolve(strict=True)
    meta,_,_ = check_kit(kit,KIT_INDEX)
    install = loaded(dep["installation"])
    site = Path(install["installation"]).resolve(strict=True)
    need(install["kit_sha256"]==KIT_INDEX and install["source_sha256"]==meta["source_sha256"])
    sys.path[:0] = [str(kit),str(site)]
    import commission_current
    import owner_session
    import joint
    import joint_acceptance as ja
    for m in (commission_current,owner_session,joint):
        need(Path(m.__file__).resolve().parent==kit)
    root.mkdir()
    binding = commission_current.commission(root/"registration",current,capture=reg["capture"],
            closed=reg["closed"], installation=dep["installation"],
            focus_policy="assisted_horizontal",region_xyxy_px=BOX)
    spec,actual = owner_session._inputs(binding)
    owner_session._site(spec)
    need(actual==current)
    original = ja.copy_pin(current["source"],root/"input.blend")
    (root/"delivery").mkdir()
    for k,view in current["views"].items():
        ja.copy_pin(view["file"], root/(k+".png"))
    settings = owner_session._configuration(root,current,install,BOX,12345,ja.SESSION)
    item = dict(session_id=ja.SESSION, registration={}, output_root=str(root/"delivery"),
                armed_input=original["path"],expected_input_sha256=original["sha256"],op=MEASURE,
                current_reference=settings["local_refine"]["current_reference"])
    fixture = pin(HARNESS/"joint_fixture.py")
    plan = dict(current=original,owner=binding,spec=item,fixture=fixture,source=lockfile,
                launcher=pin(Path(__file__).resolve()),installation=dep["installation"],
                templates=templates(site,root,original,item))
    save(root/"PLAN.json",plan)

    def choose(menu,png):
        need(png==verify(current["views"]["front"]["file"]).read_bytes())
        return {"menu_id":menu["menu_id"],"choice":menu["rows"][1][1]}

    results = {}
    with ja.blender(root,dep["blender"],fixture) as port, ja.stdio(root,install,plan,port) as call:
        primary = joint.review_current(binding_pin=binding,current_file=Path(original["path"]),
                  host_port=port,session_id=ja.SESSION,call_tool=call,out=root/"m4_actual",
                  region_xyxy_px=BOX,include_profile=False,choose=choose)
        save(root/"ANCHOR.json",primary)
        need(not primary["writes"])
        if (primary.get("point") or {}).get("pixel")==[320.,320.]:
            for mode in ("exact","rounded"):
                for label in ("A","B"):
                    mark = entry["marks"][label]
                    p = mark["xy"] if mode=="exact" else list(map(round,mark["xy"]))
                    op = dict(op=MEASURE,session_id=ja.SESSION)
                    start = perf_counter()
                    photo = json.loads(call(owner_session.TOOL,op)["content"][0]["text"])
                    need(photo["status"]=="photo_ready" and not photo["writes"],"no photo")
                    reply = call(owner_session.TOOL,dict(op,photo_ref=photo["photo_ref"],pixel=p))
                    pt = json.loads(reply["content"][0]["text"])
                    observed = (pt.get("status")=="observed")
                    if observed:
                        need(pt["pixel"]==p and pt["source_sha256"]==current["source"]["sha256"]
                             and pt["binding_sha256"]==photo["binding_sha256"] and pt["region_xyxy_px"]==BOX
                             and not pt["writes"] and pt["read_only"] and not pt["geometry_edit_authorized"]
                             and pt["repair_direction"]==pt["historical_correspondence"]=="unknown")
                    results[label+"_"+mode] = dict(measured=observed,query=p,reply=pt,
                                                  elapsed_s=perf_counter()-start)
    verify(original)
    verify(current["source"])
    wire = wire_check(root)
    before,after = [read(root/(k+".json")) for k in ("BEFORE","AFTER")]
    calls = len(wire["records"])-2
    need(calls<=10 and after==dict(before,requests=5+calls) and not any((root/"delivery").iterdir())
         and not (root/"STATE.json").exists(), "session mismatch")
    for k in ("BLENDER_CLOSED","M6_CLOSED"):
        stop = read(root/(k+".json"))
        need(not stop["forced"] and stop["exit_code"]==0)
    return save(root/"RESULT.json",dict(key=key, role=role, anchor=primary,queries=results,
                              calls=dict(m4=2,m6=calls), elapsed_s=perf_counter()-begin,
                              writes=0,authorized=False))


def run(plan):
    folder = verify(plan).parent
    items = {}
    for k in loaded(plan)["selected"]:
        items[k] = {}
        d = folder/k
        d.mkdir()
        for role in ROLES:
            result = lab.python(d,role,HERE/"reissue.py","one",folder,plan["sha256"],k,role)
            p = d/role/"RESULT.json"
            items[k][role] = dict(start=result,result=pin(p) if p.is_file() else None)
            print(k,role,result["returncode"],round(result["elapsed_s"],2),flush=True)
    return save(folder/"RUN.json",dict(plan=plan,issued=items))


if __name__=="__main__":
    ensure_isolated()
    mode,path,*other = sys.argv[1:]
    folder = Path(path).resolve()
    if mode=="lock":
        print(new_plan(pin(Path(other[0])),folder))
    else:
        proof = pin(folder/"LOCK.json")
        need(proof["sha256"]==other[0])
        if mode=="run":
            print(run(proof))
        elif mode=="one":
            key,role = other[1:]
            need(role in ROLES and key in loaded(proof)["selected"])
            print(one(proof,key,role,folder/key/role))
        else:
            raise ValueError(mode)
