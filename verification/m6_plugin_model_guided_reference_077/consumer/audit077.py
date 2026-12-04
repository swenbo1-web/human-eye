"""Join original App events to native evidence, files and actual trial geometry."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from os.path import commonprefix
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
from urllib.parse import unquote

import numpy as np
from PIL import Image

from app077 import ARCHIVE, HERE, ORDER, ROOT, TOOL, checked, need, old, pin, put, read


sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_same_side_surface_transfer_076"))
import run076 as scientific


def source_facts(path):
    path=path.resolve(strict=True)
    need(path.is_relative_to(ROOT.resolve()),"A delivered image escaped this cycle's private root")
    with Image.open(path) as picture:
        picture.load()
        return {**pin(path),"size":list(picture.size)}


def originals(request,body,raw):
    if not isinstance(body,dict) or raw.get("isError"):
        return []
    args=request.get("arguments",{})
    op=args.get("op")
    by_role={row["role"]:row["path"] for row in body.get("originals_delivery",{}).get("files",())}
    blocks=[block for block in raw.get("content",()) if block.get("type")=="image"]
    if not blocks:
        return []
    meta=body.get("images",())
    if op=="reference_gallery":
        selected=args.get("image_refs",())
        by_ref={row["image_ref"]:row for row in meta}
        meta=[by_ref[ref] for ref in selected]
    if len(blocks)!=len(meta):
        return []
    output=[]
    for row,block in zip(meta,blocks,strict=True):
        encoded=b64decode(block["data"],validate=True)
        digest=sha256(encoded).hexdigest()
        need(digest==row["sha256"],"Wire image does not match ordinary metadata")
        link=row.get("original_link")
        label=row["role"]
        path=by_role.get(label)
        if not path and isinstance(link,str):
            m=re.fullmatch(r"\[[^\]\n]+\]\(<?([^)>\r\n]+)>?\)",link)
            path=unquote(m.group(1)) if m else link
        if not path and row.get("path"):
            path=row["path"]
        facts=source_facts(Path(path)) if path else None
        with Image.open(BytesIO(encoded)) as picture:
            picture.load()
            size=list(picture.size)
        if facts:
            need(facts["sha256"]==digest and facts["size"]==size,"An ordinary picture link does not reopen the sent image")
        output.append({"op":op,"role":label,"source":row.get("source"),"image_ref":row.get("image_ref"),
                       "preview_ref":body.get("preview_ref"),"sha256":digest,"size":size,"file":facts})
    return output


def same_body(text,message):
    if text==message:
        return "exact"
    if len(text)>=2048:
        front=len(commonprefix((text,message)))
        back=len(commonprefix((text[::-1],message[::-1])))
        marker=text[front:len(text)-back]
        if front>=100 and back>=100 and len(marker)<120 and "tokens truncated" in marker:
            return "clipped"
    return None


def model_timeline(leaf, calls, pics, turn):
    route=leaf/"app_protocol"
    times={row["offset"]:row["at_ns"] for _,row in old.stream(route/"RX_TIMES.jsonl")}
    sent=turn["posted_ns"]
    images=[]
    bodies=[]
    usage=[]
    starts={}
    app_only=[]
    consumed_text=set()
    known_executions={row["execution_id"] for row in calls}
    for offset, frame in old.stream(route/"RX.jsonl"):
        args=frame.get("params") or {}
        item=args.get("item") or {}
        kind=frame.get("method")
        elapsed=times[offset]-sent
        if kind=="thread/tokenUsage/updated":
            usage.append({"at_ns":elapsed,"usage":args.get("tokenUsage"),"turn_id":args.get("turnId")})
        if kind=="item/started" and item.get("type")=="mcpToolCall":
            starts[item["id"]]={"at_ns":elapsed,"tool":item.get("tool"),"arguments":item.get("arguments")}
        if kind=="item/completed" and item.get("type")=="mcpToolCall":
            if item["id"] not in known_executions:
                app_only.append({"execution_id":item["id"],"at_ns":elapsed,"status":item.get("status")})
        if kind!="rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        blocks=item.get("output") or ()
        if not isinstance(blocks,list):
            continue
        for picture in old.host.media_parts(blocks):
            matching=[entry for entry in pics.get(picture["sha256"],())
                      if tuple(entry["size"])==tuple(picture["size"])]
            images.append({"at_ns":elapsed,"match":matching,**picture})
        for block in blocks:
            text=block.get("text")
            if not isinstance(text,str):
                continue
            matches=[]
            for row in calls:
                ready=row.get("wire_returned_ns")
                if ready is None or ready<=times[offset]:
                    if row["message"] and (matching:=same_body(text,row["message"])):
                        matches.append((row,matching))
            if not matches:
                continue
            fresh=[m for m in matches if m[0]["execution_id"] not in consumed_text]
            row,matching=max(fresh or matches,key=lambda q:q[0].get("wire_returned_ns") or 0)
            consumed_text.add(row["execution_id"])
            bodies.append({"at_ns":elapsed,"mode":matching,"operation":row["operation"],
                           "execution_id":row["execution_id"],"status":row["status"],
                           "comparison_ref":row.get("comparison_ref"),"preview_ref":row.get("preview_ref"),
                           "other_eligible_identical_receipts":[m[0]["execution_id"] for m in matches if m[0] is not row]})
    return {"image_blocks":images,"native_reply_text":bodies,"usage_frames":usage,
            "tool_starts":starts,"app_only":app_only}


def assets_and_source(leaf,calls,result):
    selected=result.get("model_saved")
    if selected:
        return checked(selected),"model_saved"
    active=next((r["body"] for r in calls if r["operation"]=="preview" and r["status"]=="previewed"),None)
    if active is None:
        return None,"no_model_preview"
    geometry=active["evaluated_geometry_sha256"]
    deliver=leaf/"delivery"
    for receipt in sorted((deliver/".local_refine_views").rglob("RENDER_REQUEST.json")):
        work=read(receipt)
        snapshot=Path(work["snapshot_path"]).resolve()
        if (snapshot.is_file() and work.get("expected_geometry_sha256")==geometry and snapshot.is_relative_to(deliver.resolve())
                and work["snapshot"]["sha256"]==pin(snapshot)["sha256"]):
            return snapshot,"actual_preview_render_snapshot"
    return None,"preview_returned_but_no_reopenable_snapshot"


def outside_fraction(depth):
    """Fraction of a native triangle where a linear depth is positive."""
    bary=list(np.eye(3))
    clipped=[]
    for a,b in zip(bary,bary[1:]+bary[:1]):
        da,db=float(depth@a),float(depth@b)
        if da>=0.:
            clipped.append(a)
        if (da>=0.)!=(db>=0.):
            clipped.append(a+(b-a)*(da/(da-db)))
    if len(clipped)<3:
        return 0.
    u,v=np.asarray(clipped)[:,1:].T
    return float(abs((u*np.roll(v,-1)-v*np.roll(u,-1)).sum()))


def score_area(baseline,actual,historical,faces,settings,anchor,tolerance):
    injured=np.any(baseline!=historical,axis=1)
    allowed=np.zeros(len(baseline),dtype=bool)
    allowed[settings["licensed"]]=True
    mask=injured[faces].any(axis=1)&allowed[faces].all(axis=1)&~np.isin(faces,anchor).any(axis=1)
    indices=faces[mask]
    u,v,w=historical[indices].transpose(1,0,2)
    areas=.5*np.linalg.norm(np.cross(v-u,w-u),axis=1)
    direction=np.asarray(settings["direction"])
    result={}
    for key,array in (("before",baseline),("actual",actual)):
        depth=((array-historical)@direction)[indices]
        positive=sum(float(area)*outside_fraction(row-tolerance) for area,row in zip(areas,depth))
        negative=sum(float(area)*outside_fraction(-row-tolerance) for area,row in zip(areas,depth))
        result[key]={"overrun_mm2":positive,"remaining_dent_mm2":negative,"outside_tolerance_mm2":positive+negative}
    return result


def score_artec(leaf,calls,result,subject):
    source,mode=assets_and_source(leaf,calls,result)
    if source is None:
        if mode=="no_model_preview" and result.get("native_before")==result.get("native_after") and result.get("native_before"):
            old_score=read(ARCHIVE/"p/c02/continuous/ACTUAL_SCORE.json")
            old_area=read(ARCHIVE/"ARTEC_REOPENED_SECTIONS.json")["errors"]["over_tolerance_before_mm2"]
            return {"status":"retained_actual_no_trial","unmarked_faces":old_score["unmarked_faces"],
                    "rms_mm":old_score["unchanged_rms_mm"],"threshold_area_mm2":old_area,
                    "actual_total_mm":0.,"hard_boundary_preserved":True}
        return {"status":mode}
    scope=next((row["body"] for row in calls if row["operation"]=="bind" and row["status"]=="bound"),None)
    need(scope is not None,"No actual runtime scope for the selected geometry")
    native=leaf/"independent_actual_score"
    native.mkdir(exist_ok=False)
    job={"source":pin(source),"object":subject,"layer":scope["layer"]}
    put(native/"JOB.json",job)
    argv=["D:/Tools/blender5.2/blender.exe","--factory-startup","--background","--disable-autoexec",str(source),
          "--python-exit-code","1","--python",str(HERE/"snapshot077.py"),"--",str(native/"JOB.json")]
    start=perf_counter_ns()
    with (native/"BLENDER.log").open("xb") as output:
        child=subprocess.run(argv,stdout=output,stderr=subprocess.STDOUT,timeout=45)
    need(child.returncode==0,"Actual model geometry did not reopen")
    frozen=read(ARCHIVE/"artec_input/INPUT.json")
    b0=read(checked(frozen["input_details"]))["real_arrays"]
    # Match the originally frozen 524 unmarked faces even when a model
    # selects another original native triangle inside the authorized patch.
    bind=read(ARCHIVE/"p/c02/continuous/CURRENT_BIND.json")["value"]
    score=scientific.score(native,frozen,native/"NATIVE.npz",bind["source_vertices"])
    need(score["unmarked_faces"]==524,"Original masked score denominator changed")
    reference=frozen["expression_repair"]["references"][0]
    archive=checked({k:reference[k] for k in ("path","sha256","bytes")})
    with np.load(checked(b0),allow_pickle=False) as before, np.load(native/"NATIVE.npz",allow_pickle=False) as after, \
         np.load(archive,allow_pickle=False) as old_points:
        actual,zero=after["world_mm"],after["zero_mm"]
        need(np.array_equal(before["current_mesh_xyz"]*1000.,zero),
             "Disabling the delivered layer does not restore the exact current input")
        for label,vertices in scope["hard_protected_vertices"].items():
            need(np.array_equal(zero[vertices],actual[vertices]),"Actual save or trial moved a hard-protected vertex: "+label)
        areas=score_area(zero,actual,old_points["world_mm"],after["faces"],frozen["expression_repair"],
                         bind["source_vertices"],frozen["metric"]["repeat_mm"])
    return {"status":mode,"score":score,"threshold_areas":areas,"native_reopen":pin(native/"REOPENED.json"),
            "source":pin(source),"wall_ns":perf_counter_ns()-start}


def summarize(leaf,plan):
    result=read(leaf/"RESULT.json")
    calls=[]
    pics=defaultdict(list)
    for request,body,raw in old.native_calls(leaf):
        args=request.get("arguments",{})
        meta=request.get("_meta") or {}
        call={"tool":request["name"],"operation":args.get("op"),"arguments":args,"execution_id":meta.get("callId"),
              "status":(body or {}).get("status"),"is_error":raw.get("isError"),"body":body,
              "message":next((part["text"] for part in raw.get("content",()) if part.get("type")=="text"),None)}
        if isinstance(body,dict):
            call["comparison_ref"]=body.get("comparison_ref")
            call["preview_ref"]=body.get("preview_ref")
        calls.append(call)
        for image in originals(request,body,raw):
            pics[image["sha256"]].append(image)
    output={"result":pin(leaf/"RESULT.json"),"slot":result["slot"],
            "native_tools":[{k:v for k,v in row.items() if k not in {"body","message"}} for row in calls]}
    budget=leaf/"COMBINED_BUSINESS_ATTEMPTS.json"
    if budget.exists():
        measured=read(budget)
        output["business"]=measured
        end={row["execution_id"]:(row.get("provider") or {}).get("wire_returned_ns") for row in measured["attempts"]}
        for call in calls:
            call["wire_returned_ns"]=end.get(call["execution_id"])
    turn_path=leaf/"turn_1/TURN.json"
    if turn_path.exists() and (turn:=read(turn_path)).get("posted_ns"):
        output["model"]=model_timeline(leaf,calls,pics,turn)
        output["terminal_ns"]=turn.get("turn_terminal_ns")
        output["terminal_relative_ns"]=(turn["turn_terminal_ns"]-turn["posted_ns"]) if turn.get("turn_terminal_ns") else None
        final=leaf/"turn_1/FINAL.txt"
        if final.exists():
            known={Path(row["file"]["path"]).resolve().as_posix().casefold():row
                   for candidate in pics.values() for row in candidate if row["file"]}
            if result.get("model_saved"):
                saved=result["model_saved"]
                known[Path(saved["path"]).resolve().as_posix().casefold()]={"actual_delivery":saved}
            links=[]
            pattern=r"\[[^\]\n]+\]\(<?([^)>\r\n]+)>?\)"
            for match in re.finditer(pattern,final.read_text(encoding="utf8")):
                declared=unquote(match.group(1)).replace("\\","/").casefold()
                if declared in known:
                    links.append({"as_written":match.group(0),**known[declared]})
            output["final_openable_originals"]=links
        first_image={}
        for image in output["model"]["image_blocks"]:
            for match in image["match"]:
                if match["image_ref"]:
                    first_image.setdefault(match["image_ref"],image["at_ns"])
        exact_visible={row["execution_id"]:row for row in output["model"]["native_reply_text"] if row["mode"]=="exact"}
        selected=[]
        for call in calls:
            if call["operation"]!="compare_reference" or "target" not in call["arguments"]:
                continue
            seen={role:first_image.get(call["arguments"].get(role,{}).get("image_ref"))
                  for role in ("target","reference")}
            attempt=output["model"]["tool_starts"].get(call["execution_id"],{})
            stamp=attempt.get("at_ns")
            prior_pixels=[]
            for old_call in calls:
                evidence=exact_visible.get(old_call["execution_id"])
                old_body=old_call["body"] or {}
                if evidence and stamp is not None and evidence["at_ns"]<=stamp and "source_pixel" in old_body:
                    prior_pixels.append({"at_ns":evidence["at_ns"],"source_pixel":old_body["source_pixel"],
                                         "operation":old_call["operation"],"execution_id":old_call["execution_id"]})
            target_pixel=call["arguments"]["target"].get("pixel")
            selected.append({"arrival_before_selection":stamp is not None and all(x is not None and x<=stamp for x in seen.values()),
                             "request_relative_ns":stamp,"first_input_by_image":seen,"arguments":call["arguments"],
                             "prior_visible_suggested_pixels":prior_pixels,
                             "target_matches_prior_visible_suggestion":any(
                                old["source_pixel"]==target_pixel for old in prior_pixels),
                             "reported":call["body"]})
        output["explicit_model_selections"]=selected
    if result["case"]=="artec" and result["count_actual_turns"]:
        try:
            output["actual_geometry"]=score_artec(leaf,calls,result,plan["cases"][result["slot"]]["registration"]["object_name"])
        except (ValueError,RuntimeError,AssertionError,KeyError,subprocess.SubprocessError,OSError) as exc:
            output["actual_geometry"]={"status":"unverified","error":str(exc)}
    put(leaf/"INDEPENDENT_AUDIT.json",output)
    return pin(leaf/"INDEPENDENT_AUDIT.json")


def panel(audited, formal):
    compact = {}
    for slot,row in audited.items():
        audit=read(checked(row))
        result=read(checked(audit["result"]))
        model=audit.get("model",{})
        pictures=model.get("image_blocks",[])
        first_image=next((image["at_ns"] for image in pictures if image["match"]),None)
        exact=[x for x in model.get("native_reply_text",[]) if x["mode"]=="exact"]
        comparators=[x for x in exact if x["operation"]=="compare_reference"]
        calls=audit.get("native_tools",[])
        measured=audit.get("business",{})
        close=result.get("app_close",{})
        owner_path=checked(audit["result"]).parent/"OWNER_EXIT.json"
        compact[slot]={"phase":result["status"],"turn_status":result.get("turn_status"),
                       "turn_submissions":result["count_actual_turns"],"effective_permissions":pin(owner_path.parent/"EFFECTIVE_READONLY.json")
                       if (owner_path.parent/"EFFECTIVE_READONLY.json").exists() else None,
                       "model_attempts":measured.get("unique_combined_attempts"),"real_forwarded":measured.get("forwarded"),
                       "returned":measured.get("returned"),"errors":sum(bool(c["is_error"]) for c in calls if c["execution_id"]),
                       "wall_ns":result["wall_ns"],"first_known_source_image_ns":first_image,
                       "exact_comparison_receipts":comparators,"terminal_ns":audit.get("terminal_relative_ns"),
                       "actual_selections":audit.get("explicit_model_selections"),
                       "current_native_preserved":bool(result.get("native_before") and
                           result.get("native_before")==result.get("native_after")),
                       "actual_geometry":audit.get("actual_geometry"),"save":result.get("model_saved"),
                       "explicit_revert":bool(result.get("model_explicit_revert")),
                       "operator_revert":bool(result.get("unselected_model_trial_withdrawn_by_operator")),
                       "openable_final_links":audit.get("final_openable_originals"),"app_exit":close,
                       "blender_exit":pin(owner_path) if owner_path.is_file() else None,
                       "last_usage":model.get("usage_frames",[None])[-1] if model.get("usage_frames") else None}
    return {"schedule":list(ORDER),"actual_turns":formal["actual_turns"],"slots":compact,
            "unlaunched":formal["unlaunched"],"wall_includes_owned_open_and_close":True}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    args=cli.parse_args()
    summary=read(args.generation/"SUMMARY.json")
    plan=read(checked(summary["plan"]))
    audited={}
    for slot in ORDER:
        if slot in summary["slots"]:
            audited[slot]=summarize(checked(summary["slots"][slot]).parent,plan)
    print(put(args.generation/"AUDITED.json",{"formal":pin(args.generation/"SUMMARY.json"),"audits":audited,
                                            "panel":panel(audited,summary)}))
