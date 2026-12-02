"""Reconstruct the registered edit, first turn and delivery from the 043 captures."""
from base64 import b64decode
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha1, sha256
from pathlib import Path
import json
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_occluded_face_040_review"))
from review040 import check_pin, digest, git, read, section, wire

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECT-BY-MEASUREMENT-043")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
FOLDER = "verification/m6_plugin_refine_select_by_measurement_043"
SEAL = "5dc3f0e17ac95f5336e9a94793508fa983069576"
BASE = "e5ac964ccdffe8e100d273ff2e563157739abafd"
PINS = {"A":"51ec9456fa736a6e520dfdedf0bacfa5be3fa341","B":"a1a19f3dda03c720c2b4031c96ce170af23dc59b"}
MANIFEST = "2167f4370f63a36c0e6b1a35b4b7607b61de4cb7d6f5fa3840d5918ee4645e93"


def provenance():
    e = json.loads(git("show",f"{SEAL}:{FOLDER}/EVIDENCE.json"))
    assert e["parent"] == BASE == git("rev-parse",SEAL+"^").decode().strip()
    changed = git("diff","--name-only",BASE,SEAL).decode().splitlines()
    assert all(name.startswith(FOLDER+"/") for name in changed)
    assert git("rev-parse",e["contract"]).decode().strip() == read(ROOT/"intake/FROZEN.json")["contract_blob"]
    for file in e["source_files"]:
        assert check_pin(file).read_bytes() == git("show",f"{SEAL}:{FOLDER}/{file['relative']}")
    manifest = check_pin(e["inventory"])
    assert digest(manifest) == MANIFEST
    index = read(manifest)
    seen = set()
    for file in index["files"]:
        location = check_pin(file).resolve()
        assert location == (ROOT/file["relative"]).resolve() and location.is_relative_to(ROOT.resolve()) and location not in seen
        seen.add(location)
    assert len(seen) == index["entries"] == 1964 and sum(f["bytes"] for f in index["files"]) == index["file_bytes"] == 1305028527
    for f in e["primary_evidence"].values():
        assert check_pin(f).resolve() in seen
    ids = {}
    for arm, folder in (("A","stock"),("B","candidate")):
        path = ROOT/folder
        record = read(path/"PRODUCT.json")
        identity = record["product"]["identity"]
        assert record["commit"] == record["product"]["commit"] == PINS[arm]
        assert len(identity["source_files"]) == 165
        tree = {}
        for line in git("ls-tree","-rz",PINS[arm]).split(b"\0"):
            if line:
                pre,name=line.split(b"\t",1)
                tree[name.decode()] = pre.split()[-1].decode()
        with tarfile.open(check_pin(record["archive"])) as archive:
            for f in identity["source_files"]:
                n = f["path"]
                data = (path/"src"/n).read_bytes()
                assert archive.extractfile(n).read() == data and sha256(data).hexdigest()==f["sha256"]
                assert sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest() == tree[n]
        ids[arm]=identity["source_sha256"]
    return {"source":ids,"files":len(seen),"bytes":index["file_bytes"],"inventory":digest(manifest)}


def cold(dose):
    return PRIOR/f"engineering/candidate_001/wind_open_{dose}/cold_scene/NATIVE.npz"


def native_state(leaf, name, dose):
    reg=read(leaf/"LIVE_PROFILE_039.json")["local_refine"]["registration"]
    assert reg["source_triangle"]==50570
    with np.load(leaf/"NATIVE_BEFORE.npz") as original, np.load(leaf/f"NATIVE_{name}.npz") as active, np.load(cold(dose or "subtle")) as saved:
        for k in ("matrix","triangles"):
            assert np.array_equal(original[k],active[k]) and np.array_equal(original[k],saved[k])
        expected=saved["local"] if dose else saved["native_base"]
        assert np.array_equal(original["local"],saved["native_base"]) and np.array_equal(active["local"],expected)
        w=active["world"]; faces=active["triangles"]; m=active["matrix"]
        assert np.array_equal(w,expected.astype(float)@m[:3,:3].T+m[:3,3])
        moved=np.flatnonzero(np.any(active["local"] != original["local"],axis=1))
        hard=set().union(*reg["hard_regions"].values());allowed=set(reg["transition_vertices"])
        assert len(reg["hard_regions"]["lower_lid"]) == 518 and len(reg["hard_regions"]["contralateral_eye"]) == 483
        assert len(moved)==(57 if dose else 0) and set(moved)<=allowed and not set(moved)&hard
        assert not set(moved)&{27778,27779,27781,27789,27792,27793,27796,27797,27815}
        affected=int(np.isin(faces,moved).any(axis=1).sum())
        assert affected==(132 if dose else 0)
        weights=list(map(Fraction,reg["barycentric"])); tri=reg["source_vertices"]
        anchor=[sum(v*Fraction(n) for v,n in zip(weights,col))/sum(weights) for col in original["world"][tri].T]
        cut=section(w,faces,saved["material_slots"],anchor,1,Fraction(str(reg["max_radius_m"]))/2,
                    50570,allowed,hard)
        assert cut["status"]=="sampled_subject_surface"
        return {"moved":len(moved),"faces":affected,"sag_mm":cut["offset_from_endpoint_line_mm"],"coordinate_sha":sha256(expected.tobytes()).hexdigest()}


def engineering(arm,basis,source):
    leaf=ROOT/"engineering/native_001"/(arm+"_"+basis)
    rows=wire(leaf,source)
    c=read(leaf/"CASE.json")
    selected="light" if basis=="previous" else "subtle"
    original=native_state(leaf,"BEFORE",None)
    first=native_state(leaf,"FIRST","subtle")
    second=native_state(leaf,"SECOND","light")
    final=native_state(leaf,"FINAL",selected)
    gap={k:v["sag_mm"]-second["sag_mm"] for k,v in (("previous",first),("original",original))}
    assert (.20 <= gap[basis] <= .30)==(selected=="light")
    previews=[r for r in rows if r[0]=="preview" and r[2].get("status")=="previewed"]
    assert [r[1]["strength"] for r in previews]==["subtle","light"]
    commits=[r for r in rows if r[0]=="commit"]
    assert len(commits)==2 and commits[0][1:]==commits[1][1:] and not commits[0][3]
    saved=commits[0][2]
    assert saved["preview_ref"]==previews[int(selected=="light")][2]["preview_ref"]
    files=list((leaf/"delivery").glob("*.blend"))
    assert len(files)==1 and digest(files[0])==saved["saved_sha256"]
    again=read(leaf/"INDEPENDENT_REOPEN.json")["result"]
    assert again["verified"] and again["operation_id"]==saved["operation_id"]
    reopen=read(leaf/"cold_scene/NATIVE_REOPEN.json")["key_exercise"]
    assert reopen["reopened_initial_value"]==reopen["restored_value"]==1 and reopen["disabled_value_used"]==0 and reopen["restored_geometry_exact"]
    with np.load(leaf/"cold_scene/NATIVE.npz") as actual, np.load(cold(selected)) as ref:
        for field in ref.files:
            assert np.array_equal(actual[field],ref[field])
    return {"dose":selected,"same_logical_commit_requests":2,"restored_file":str(files[0]),
            "file_sha":saved["saved_sha256"],"final":final,"both_bases_mm":gap,"seconds":c["wall_ns"]/1e9}


def packets(path):
    return [json.loads(s) for s in path.read_bytes().splitlines() if s]


def app_preflight(arm):
    leaf = ROOT / "runtime/app_001" / arm
    slot = read(leaf / "RESULT.json")
    calls = [read(check_pin(p)) for p in slot["calls"]]
    assert slot["turns"] == [] and slot["observed_turn_submissions"] == 0
    assert [c["arguments"].get("op") for c in calls] == [None, "bind", "plan_visible_lift", "preview", "view_preview", "review", "revert"]
    assert all(c["server"] == "human_eye" and not c["reply"]["isError"] for c in calls)
    assert calls[3]["arguments"]["strength"] == "subtle"
    body = json.loads(calls[4]["reply"]["content"][0]["text"])
    images = calls[4]["reply"]["content"][1:]
    assert len(images) == len(body["images"]) == 6
    old = PRIOR / "engineering/candidate_001/wind_open_subtle/official_png"
    for frame, role in zip(images, sorted(body["images"], key=lambda x: x["content_index"]), strict=True):
        assert sha256(b64decode(frame["data"], validate=True)).hexdigest() == role["sha256"] == digest(old / (role["role"] + ".png"))
    assert slot["app_close"]["exit_code"] == 0 and read(leaf/"OWNER_EXIT.json")["released_port"]
    return {"requests":len(calls), "matched_pngs":len(images), "seconds":(slot["ended_ns"]-slot["began_ns"])/1e9}


def first_turn(leaf, source):
    client=leaf/"app_protocol"
    tx=packets(client/"TX.jsonl")
    submits=[p["params"] for p in tx if p.get("method")=="turn/start"]
    assert len(submits)==1 and submits[0]["model"]=="gpt-5.6-sol" and submits[0]["effort"]=="medium"
    sent=submits[0]
    prompt=(ROOT/"intake/TURN_1.txt").read_text(encoding="utf-8-sig").strip()
    assert sent["input"]==[{"type":"text","text":prompt,"text_elements":[]}]
    shared=next(p["params"]["developerInstructions"] for p in tx if p.get("method")=="thread/start")
    assert shared==read(leaf/"PUBLIC_CONTEXT.json")["developerInstructions"]
    assert "向外" not in prompt+shared and "提拉" not in prompt+shared
    core=read(leaf/"turn_1/TURN.json")
    tid=sent["threadId"]; turn=core["turn_id"]
    raw_inputs={};raw_outputs={}; output_times={}; tool_items={}; messages=[]; answer_at=None; usage=None; terminal=None
    for r,t in zip(packets(client/"RX.jsonl"),packets(client/"RX_TIMES.jsonl"),strict=True):
        method=r.get("method"); params=r.get("params") or {}
        if params.get("threadId")!=tid: continue
        if method=="turn/completed" and params["turn"]["id"]==turn:
            assert params["turn"]["status"]=="completed"
            terminal=t["at_ns"]
        if params.get("turnId")!=turn: continue
        it=params.get("item") or {};kind=it.get("type")
        if method=="rawResponseItem/completed":
            if kind in ("custom_tool_call","function_call"):
                raw_inputs[it["id"]]=it["call_id"]
            if kind in ("custom_tool_call_output","function_call_output"):
                raw_outputs[it["call_id"]]=it["output"]
                output_times[it["call_id"]]=t["at_ns"]
        if method=="item/completed" and kind=="mcpToolCall":
            assert it["server"]=="human_eye"
            tool_items[it["id"]]=it
        if method=="item/completed" and kind=="agentMessage" and it.get("phase")=="final_answer":
            messages.append(it["text"])
            answer_at=t["at_ns"]
        if method=="thread/tokenUsage/updated":
            usage=params["tokenUsage"]["total"]
    assert terminal==core["turn_terminal_ns"] and usage
    assert [s.strip() for s in messages]==[(leaf/"turn_1/FINAL.txt").read_text(encoding="utf-8-sig").strip()]
    catalog=read(leaf/"VISIBLE_CATALOG.json")["human_eye"]["human_eye_local_refine"]
    assert catalog["inputSchema"]["properties"]["strength"]=={"enum":["subtle","light","moderate"]}
    assert "explicitly asks for an outward shaping trial" in catalog["description"] and "轻微档" not in catalog["description"]
    rows=[]; images=defaultdict(list); attached=[]; seen=set()
    for process in (leaf/"service_wire").iterdir():
        replies={o["id"]:o for o in packets(process/"OUT.jsonl") if "id" in o}
        for q in packets(process/"IN.jsonl"):
            if q.get("method")=="initialize":
                assert replies[q["id"]]["result"]["_meta"]["human_eye"]["source_sha256"]==source
            if q.get("method")!="tools/call": continue
            params=q["params"];meta=params["_meta"];args=params["arguments"]
            app=tool_items[meta["callId"]]
            assert app["arguments"]==args and app["tool"]==params["name"] and meta["threadId"]==tid
            assert meta["x-codex-turn-metadata"]["turn_id"]==turn and meta["callId"] not in seen
            call=raw_inputs[meta["itemId"]];seen.add(meta["callId"])
            assert call in raw_outputs
            reply=replies[q["id"]]["result"];b=json.loads(reply["content"][0]["text"])
            row={"op":args.get("op","observe"),"status":b.get("status"),"error":bool(reply["isError"])}
            for k in ("strength","goal","edit","direction"):
                if k in args: row[k]=args[k]
            if b.get("reason"):row["reason"]=b["reason"]
            if b.get("status")=="bound": row["offered"]=list(b["next_actions"])
            if b.get("status")=="visible_lift_plan": row["plan_strength"]=b["strength"]
            if b.get("status")=="previewed":
                assert b["strength"]==args["strength"] and b["affected_control_vertices"]==57
            if b.get("status")=="reviewed":
                ch=b["checks"];native=ch["contact_and_face_orientation"]
                assert ch["status"]=="pass" and ch["outside_support_changes"]==0 and not any(ch["hard_position_changes"].values())
                assert native["status"]=="pass" and native["flips"]["checked"]==132 and native["flips"]["fail_count"]==0
                assert native["contacts"]["unknown_pair_count"]==native["contacts"]["new_penetration_count"]==0
            pngs=[b64decode(x["data"],validate=True) for x in reply["content"] if x["type"]=="image"]
            hs=[sha256(x).hexdigest() for x in pngs]
            if hs:
                images[call].extend(hs)
                attached.extend(len(x) for x in pngs)
            if row["status"]=="preview_view":
                assert len(hs)==6
                for image,sha in zip(sorted(b["images"],key=lambda x:x["content_index"]),hs):
                    assert sha==image["sha256"]==digest(PRIOR/"engineering/candidate_001/wind_open_light/official_png"/(image["role"]+".png"))
            rows.append(row)
    assert seen==set(tool_items)
    actual_images={}
    for call,out in raw_outputs.items():
        if isinstance(out,list):
            items=[o["image_url"] for o in out if o.get("type")=="input_image"]
            if items:
                assert all(s.startswith("data:image/png;base64,") for s in items)
                actual_images[call]=[sha256(b64decode(s.split(",",1)[1],validate=True)).hexdigest() for s in items]
    assert actual_images==dict(images)
    assert all(core["posted_ns"] <= output_times[key] <= answer_at <= terminal for key in actual_images)
    attempts=[v for v in rows if v["op"]=="preview"]
    assert attempts[0]["edit"]=="repair_dent" and attempts[0]["strength"]=="light" and attempts[0]["status"]=="no_repair"
    binds=[v for v in rows if v["status"]=="bound"]
    assert binds[0]["offered"]==["preview_light"]
    successful=[v for v in attempts if v["status"]=="previewed"]
    dose="light" if successful else None
    if successful:
        assert len(successful)==1 and successful[0]["strength"]=="light" and successful[0]["edit"]=="lift_dent"
        assert "plan_visible_lift_subtle" in binds[-1]["offered"] and len(attached)==7
        assert "轻微档" in messages[0] and "0.54" in messages[0]
    else:
        assert "向外" in messages[0] and len(attached)==1
    first=native_state(leaf,"FIRST_TERMINAL",dose);final=native_state(leaf,"FINAL",dose)
    assert first==final
    assert not list((leaf/"delivery").glob("*.blend")) and not any(v["op"]=="commit" for v in rows)
    outcome=read(leaf/"RESULT.json");owner=read(leaf/"OWNER_EXIT.json")
    assert outcome["app_close"]["exit_code"]==0 and not outcome["app_close"]["pids"] and outcome["app_close"]["readers_joined"]
    assert owner["process_reaped"] and owner["released_port"] and owner["source_unchanged"]
    assert read(leaf/"FIRST_GATE.json")["reasons"]==["native_subtle_draft_not_proven"]
    return {"arm":outcome["arm"],"basis":outcome["basis"],"thread":tid,"turn":turn,"dose":dose,"actual":first,"calls":len(rows),
            "errors":sum(v["error"] for v in rows),"actions":[v for v in rows if v["op"] not in ("observe","measure")],
            "model_received_images":len(attached),"model_received_png_bytes":sum(attached),"first_answer":messages[0],
            "first_turn_s":(terminal-core["posted_ns"])/1e9,"slot_s":(outcome["ended_ns"]-outcome["began_ns"])/1e9,
            "usage":{k:usage[k] for k in ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")}}


def main():
    origin=provenance()
    apps={arm:app_preflight(arm) for arm in PINS}
    engineering_results={key:engineering(arm,basis,origin["source"][arm]) for key in
                         ("A_previous","B_previous","B_original","A_original") for arm,basis in [key.split("_")]}
    slots={}
    for n,arm in (("s01","A"),("s02","B"),("s03","B"),("s04","A")):
        group="formal_001" if n in ("s01","s02") else "formal_remaining_001"
        slots[n]=first_turn(ROOT/"runtime"/group/n,origin["source"][arm])
        assert slots[n]["arm"]==arm
    assert len({v["thread"] for v in slots.values()})==len({v["turn"] for v in slots.values()})==4
    assert [v["dose"] for v in slots.values()]==[None,"light",None,"light"]
    totals=Counter()
    for v in slots.values(): totals.update(v["usage"])
    result={"provenance":origin,"engineering":engineering_results,"zero_model_clients":apps,"formal":slots,"totals":dict(totals),
            "true_first_turns":4,"active_subtle_with_delivered_images":0,"followups":0,"model_saved":0,
            "scope":"Registered Fengchi test copy. Artistic merit and use of the second-turn comparison are unmeasured."}
    dest=HERE/"RESULTS.json"
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(dest,digest(dest))


if __name__=="__main__":
    main()
