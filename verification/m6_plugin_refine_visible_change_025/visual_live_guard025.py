"""Exercise the fixed 025 organizer through real Face preview reads and a live edit guard."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import traceback

from PIL import Image

import run025 as run


def ask(client, out, name, op, **args):
    start = run.service.now()
    body, envelope = run.service.repair.r1.raw_call(client, op, **args)
    elapsed = run.service.now() - start
    result = {"arguments":{"op":op,**args}, "body":body, "error":envelope["isError"], "tool_wall_ns":elapsed}
    if op == "view_preview" and not envelope["isError"]:
        result["visual"] = run.publication(envelope, out/name, args["preview_ref"])
    run.put(out/(name+".json"), result)
    return result


def good(reply):
    run.need(not reply["error"], str(reply["body"])[:700])
    return reply["body"]


def read_pair(image):
    with Image.open(run.checked(image["file"])) as pic:
        return pic.convert("RGB").size, pic.convert("RGB").tobytes()


def same_render(first, ordinary):
    initial, originals = first["visual"], ordinary["visual"]
    a,b = initial["body"], originals["body"]
    for key in ("preview_ref","scope_ref","base_geometry_sha256","evaluated_geometry_sha256","camera_registration_sha256"):
        run.need(a[key] == b[key], "Different scope, geometry or camera across actual reads")
    states = originals["images"]
    values = []
    for role, image in initial["images"].items():
        if image["view"] == "impact":
            original=states[f"portrait_{image['state']}"]
            pose={**original["camera"],"crop":image["camera"]["crop"]}
            run.need(pose==image["camera"] and original["native_full_render"]==image["native_full_render"],
                     "Impact crop lost the portrait camera or source")
            with Image.open(run.checked(original["file"])) as pic:
                native=pic.convert("RGB").crop(tuple(image["camera"]["crop"]))
                run.need((native.size,native.tobytes())==read_pair(image),"Impact did not preserve original RGB")
        elif image["state"] == "shared":
            for side,pin in image["state_bindings"].items():
                original=states[f"{image['view']}_{side}"]
                run.need(all(original[k]==pin[k] for k in ("sha256","evaluated_geometry_sha256","native_full_render"))
                         and image["camera"]==original["camera"] and read_pair(image)==read_pair(original),
                         "Shared frame lost original endpoint binding")
        else:
            original=states[role]
            run.need(all(original[k]==image[k] for k in ("sha256","native_full_render","camera"))
                     and read_pair(image)==read_pair(original), "Local original changed between reads")
        values.append(role)
    run.need(len(values)>0,"No verified draft images")
    return values


def check(name):
    out = run.ROOT/name
    out.mkdir(exist_ok=False)
    frozen = run.ROOT/"face_engineering_001/FROZEN.json"
    registered = run.read(frozen)
    row = {**registered["row"],"arm":"B","session":"refine-025-live-control"}
    run.select_tree(run.CANDIDATE_DIR)
    source = run.service.product()
    reg = run.read(run.checked(row["registration"]))
    gui = run.service.BASE.load_owner()
    gui.ASSET_SHAS = {row["asset"]["sha256"]:"live_review_face_025"}
    support = gui.prepare()
    owner = None
    begin = run.service.now()
    result = {"status":"fail","mode":"ordinary product live crop guard","frozen_input":run.pin(frozen),
              "product":source["commit"],"model_sessions":0}
    try:
        owner = gui.Owned(out/"native",row["asset"],support,{"cycle_id":run.ROOT.name,
                "status":"available","token":secrets.token_hex(16)})
        run.service.repair.prepare_owner(owner,out,reg["object_name"])
        cfg=run.configure(out,owner,row,source,support)
        with run.service.repair.r1.client(out/"ordinary",cfg,source["identity"]) as client:
            bound=run.last.scope(client,row,reg)["bound"]
            original=bound["base_geometry_sha256"]
            scope=bound["scope_ref"]
            runs={}
            first_token=None
            for strength in ("light","moderate"):
                trial=good(ask(client,out,strength+"_PREVIEW","preview",edit="repair_measured",
                              strength=strength,scope_ref=scope))
                run.need(trial["base_geometry_sha256"]==original,"Stroke accumulated beyond same base")
                if first_token:
                    expired=ask(client,out,"EXPIRED_LIGHT","view_preview",preview_ref=first_token)
                    run.need(expired["error"] and "preview_reference_expired" in str(expired["body"]),
                             "Superseded light still viewable")
                before=good(ask(client,out,strength+"_MEASURE_BEFORE","measure",scope_ref=scope,
                                preview_ref=trial["preview_ref"],measurement_detail="points"))
                first=ask(client,out,strength+"_FIRST_VIEW","view_preview",preview_ref=trial["preview_ref"])
                run.need(good(first)["view_set"]=="visible_change" and first["body"]["initial_view"],
                         "No candidate organization on fresh actual preview")
                ordinary=ask(client,out,strength+"_COMPLETE","view_preview",preview_ref=trial["preview_ref"],view_set="complete")
                run.need(len(good(ordinary)["images"])==6 and not ordinary["body"]["initial_view"],"Explicit originals missing")
                proven=same_render(first,ordinary)
                impact=ask(client,out,strength+"_IMPACT","view_preview",preview_ref=trial["preview_ref"],view_set="impact")
                good(impact)
                impact_roles=same_render(impact,ordinary) if impact["body"]["images"] else []
                after=good(ask(client,out,strength+"_MEASURE_AFTER","measure",scope_ref=scope,
                               preview_ref=trial["preview_ref"],measurement_detail="points"))
                run.need(before==after and before["evaluated_geometry_sha256"]==trial["evaluated_geometry_sha256"],
                         "Read-only images altered the live Face measurement")
                ready=good(ask(client,out,strength+"_REVIEW","review",preview_ref=trial["preview_ref"]))
                run.need(ready["checks"]["status"]=="pass","Authorized active draft review refused")
                runs[strength] = {"preview":trial,"checked_roles":proven,"impact_roles":impact_roles,
                                  "first_view_work":first["body"]["work"],"re_view_work":ordinary["body"]["work"],
                                  "first_view_transmission":first["body"]["image_transmission"],
                                  "measurement_exact_after_views":True}
                first_token=trial["preview_ref"]
            code=("import bpy, json\n"
                  f"o=bpy.context.scene.objects[{reg['object_name']!r}]\n"
                  "before=list(o.location)\n"
                  "o.location.z+=0.0001\n"
                  "bpy.context.view_layer.update()\n"
                  "print('ACTUAL_EDIT='+json.dumps({'before':before,'after':list(o.location)}))\n")
            raw=run.service.BASE.gui_qa(owner,"EXTERNAL_EDIT",code,out)
            moved=json.loads(next(line.partition("=")[2] for line in raw.splitlines() if line.startswith("ACTUAL_EDIT=")))
            run.need(moved["after"][2]>moved["before"][2],"Could not verify deliberate native edit")
            for op, kwargs in (("view_preview",{"preview_ref":trial["preview_ref"]}),
                               ("review",{"preview_ref":trial["preview_ref"]}),
                               ("commit",run.service.BASE.commit_request(trial,ready,"refuse-external-025"))):
                failed=ask(client,out,"DENIED_"+op,op,**kwargs)
                run.need(failed["error"] and "external_edit" in str(failed["body"]),
                         "Legitimate guard did not reject true later Blender change")
            run.need(not list((out/"delivery").glob("*.blend")),"Guard failed to block actual disk write")
            result.update(status="pass",drafts=runs,actual_external_edit=moved,formal_model_slots_consumed=0)
    except Exception:
        result["failure"]=traceback.format_exc()
        print(result["failure"],flush=True)
    finally:
        if owner is not None:
            try:
                result["owner_close"]=run.service.repair.r1.closed_owner(owner)
            except Exception:
                result.update(status="fail_cleanup",cleanup=traceback.format_exc())
        result["full_wall_ns"]=run.service.now()-begin
        run.put(out/"RESULT.json",result)
    print(result["status"],flush=True)
    return result["status"]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("generation")
    raise SystemExit(0 if check(p.parse_args().generation)=="pass" else 1)
