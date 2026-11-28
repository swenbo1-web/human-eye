"""Verify the fixed 004 replay from its original wire frames and native geometry."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
from math import gcd, lcm
from pathlib import Path
from struct import pack
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_first_answer_001_review"))
from geometry import certify_assembly, known_mm, triangle_oracle
from recompute import digest, events, lines, read

RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-REDUNDANT-TARGET-004"
FORMAL = RAW / "runtime/formal_001"
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "da5f3d0de7ef66d8358a8d045f2cb0b327370ab8"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
MANIFEST = "902ca916bddcdab356248fddb38ed6b00cfbd2608b2fc7c4468017f4c103bbd9"
OBS = "human_eye_scene_observe"


def integrity():
    def git(*a):
        return subprocess.check_output(["git", "-C", str(REPO), *a])
    assert git("rev-parse", COMMIT+"^").decode().strip() == "528ba16648855b9b04aa6cce124eafd670dd6eed"
    added = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in added:
        assert name.startswith("verification/m6_plugin_redundant_target_004/")
        assert git("show", COMMIT+":"+name) == (REPO/name).read_bytes()
    manifest = RAW/"RAW_INVENTORY.json"
    assert digest(manifest) == MANIFEST
    refs = read(manifest)["files"]
    assert len({ref["relative_path"] for ref in refs}) == len(refs)
    assert {p.relative_to(RAW).as_posix() for p in RAW.rglob("*") if p.is_file()} == {ref["relative_path"] for ref in refs} | {manifest.name}
    for ref in refs:
        f = RAW/ref["relative_path"]
        assert f.stat().st_size == ref["bytes"] and digest(f) == ref["sha256"]
    gate = read(RAW/"RUN_GATE.json")
    for key in ("fixtures","controls","candidate","adapter","runner","schema_boundary","adapter_boundary"):
        ref = gate[key]
        assert digest(ref["path"]) == ref["sha256"]
    return dict(commit=COMMIT, files_in_commit=len(added), raw_files=len(refs),
                bytes=sum(ref["bytes"] for ref in refs), manifest=MANIFEST)


def original_call(case):
    src = case["source"]
    if "historical_slot" in src:
        first = next(e["params"]["item"] for _,e in events(Path(src["historical_slot"]))
                     if e.get("method") == "item/completed" and e["params"]["item"]["type"] == "mcpToolCall")
        assert first["tool"] == OBS and first["status"] == "failed"
        assert first["arguments"] == case["original_arguments"]
    clean = deepcopy(case["original_arguments"])
    q = clean["query"]
    assert set(q) == {"mode","objects","focal_id"} and q["mode"] == "surface_nearest"
    assert q.pop("focal_id") == q["objects"][0]["name"] == case["focal"]
    assert clean == case["valid_arguments"]


def g508_minimum(case, oracle):
    # Use the original engine's native rows. The QA and product matrix arithmetic
    # produced two different world hashes. Check them against their own captures.
    path = RUNS/"M6-R3-PAIR-PARALLEL-001/serial/exports/G508_NEAREST_TASKS.json"
    assert digest(path) == "8af298a58b9f84527852fc2536289507757f53484c9bdce54989c8d109d76b04"
    data, different = {}, set()
    for task in read(path)["tasks"]:
        for side in ["left","right"]:
            obj = task[side]
            name = obj["name"]
            if name in data:
                continue
            v, f = obj["vertices"], obj["faces"]
            actual = sha256(b"".join(pack("<ddd",*p) for p in v)).hexdigest()
            assert actual == obj["vertices_f64_sha256"]
            native = case["geometry"][name]
            assert sha256(b"".join(pack("<iii",*t) for t in f)).hexdigest() == native["triangles_sha256"]
            if actual != native["world_sha256"]:
                different.add(name)
            data[name] = ([tuple(map(Fraction,p)) for p in v],f)
    assert different == {"Peer_000","Target"} and data.keys() == case["geometry"].keys()
    a, b = "Target","Peer_000"
    get_tri = lambda n,i: tuple(data[n][0][k] for k in data[n][1][i])
    upper, va, vb = oracle(get_tri(a,156),get_tri(b,380))
    assert upper == Fraction(case["truth"]["exact_squared_m"])
    vector = [y-x for x,y in zip(va,vb)]
    scale = lcm(*(v.denominator for v in vector))
    axis = [int(v*scale) for v in vector]
    divisor = gcd(*axis)
    axis = [v//divisor for v in axis]
    norm = sum(v*v for v in axis)
    unit = lcm(*(v.denominator for pts,_ in data.values() for p in pts for v in p))
    bounds = {}
    for name,(points,faces) in data.items():
        vertices = [tuple(int(v*unit) for v in p) for p in points]
        projected = [sum(v*k for v,k in zip(p,axis)) for p in vertices]
        blocks = []
        for face in faces:
            coords = [(*vertices[i],projected[i]) for i in face]
            blocks.append(tuple((min(row),max(row)) for row in zip(*coords)))
        bounds[name] = (blocks,tuple((min(z[i][0] for z in blocks),max(z[i][1] for z in blocks)) for i in range(4)))
    right_hand = upper.numerator*unit*unit
    def outside(x,y):
        gaps = [max(0, lo-high, low-hi) for (lo,hi),(low,high) in zip(x,y)]
        return (sum(z*z for z in gaps[:3])*upper.denominator > right_hand
                or gaps[3]**2*upper.denominator > right_hand*norm)
    winners, objects_excluded, pairs, exact = [],0,0,0
    for name,(boxes,root) in bounds.items():
        if name == a:
            continue
        if outside(root,bounds[a][1]):
            objects_excluded += 1
            continue
        equal = False
        for i,x in enumerate(bounds[a][0]):
            first = get_tri(a,i)
            for j,y in enumerate(boxes):
                pairs += 1
                if outside(x,y):
                    continue
                value = oracle(first,get_tri(name,j))[0]
                exact += 1
                assert value >= upper
                equal |= value == upper
        if equal:
            winners.append(name)
    assert winners == [b]
    return upper,winners,dict(objects_excluded=objects_excluded,face_pairs=pairs,exact=exact,
                               qa_other_world_hashes=sorted(different))


def fixture_truth(case, oracle):
    truth = case["truth"]
    for ref in [case["asset"],case["native"],*truth["oracle_refs"]]:
        assert digest(ref["path"]) == ref["sha256"]
    value = Fraction(truth["exact_squared_m"])
    key = case["case_id"]
    if key.startswith("G508"):
        actual,winners,checks = g508_minimum(case,oracle)
        assert actual == value
    else:
        snap = read(truth["oracle_refs"][0]["path"])["objects"]
        pts = {n:[tuple(map(Fraction,p)) for p in row["vertices_world"]] for n,row in snap.items()}
        focal = case["focal"]
        if key == "C2_partial":
            levels = {}
            footprint = {(x-y,z) for x,y,z in pts[focal]}
            for n,vertices in pts.items():
                level, = {x+y for x,y,_ in vertices}
                levels[n] = level
                assert any({(vertices[i][0]-vertices[i][1],vertices[i][2]) for i in face} == footprint
                           for face in snap[n]["triangles"])
            gaps = {n:(h-levels[focal])**2/2 for n,h in levels.items() if n!=focal}
            assert gaps["Miku_686"] < value == gaps["Avo_392"]
            assert min(v for n,v in gaps.items() if n!="Miku_686") == value
            assert len(snap["Miku_686"]["triangles"])+len(snap[focal]["triangles"]) > 4096
            winners,checks = ["Avo_392"],dict(unknown_with_smaller_true_squared=str(gaps["Miku_686"]))
        else:
            meshes = {n:[tuple(pts[n][i] for i in tri) for tri in o["triangles"]] for n,o in snap.items()}
            winners,checks = certify_assembly(meshes,focal,value,oracle)
    assert winners == sorted(truth["best_known_all"])
    return dict(winners=winners, m=known_mm(value)[0],mm=known_mm(value)[1], checks=checks)


def semantic(b):
    same = deepcopy(b)
    same.pop("trace_id",None)
    for k in ("scene_revision","scene_fingerprint","document_epoch"):
        same.get("binding",{}).pop(k,None)
    return same


def lane(folder, expected, actual_catalog, geometry=None):
    r = read(folder/"RESULT.json")
    native,service = folder/"native", folder/"service"
    assert r["model_turns"] == 0 and r["identity"]["handshake"]["source_sha256"] == SOURCE
    before = read(folder/"BEFORE.json")
    assert before["geometry"] == read(folder/"AFTER.json")["geometry"]
    if geometry:
        # Blender instance handles are per launch. Compare static source rows and all geometry.
        same = lambda source: {n:{k:v for k,v in o.items() if k!="instance"} for n,o in source.items()}
        assert same(before["geometry"]) == same(geometry)
    ready = read(native/"READY.json")
    assert read(service/"CONFIG.json")["blender"]["port"] == ready["port"]
    queue = (native/"GUI.stdout.txt").read_text("utf8",errors="replace").splitlines()
    commands = Counter(s.removeprefix("Queued command: ") for s in queue if s.startswith("Queued command: "))
    assert sum(commands.values()) == sum(s.startswith("Connected to client:") for s in queue)
    for f in (native/"qa_wire").glob("*.TX.bin"):
        cmd = read(f)["type"]
        assert commands[cmd] > 0 and read(f.with_name(f.name.replace(".TX.",".RX.")))["status"] == "success"
        commands[cmd] -= 1
    captures = commands["execute_code"]
    assert sum(commands.values()) == captures
    path, = (service/"business_relay").glob("relay_*/CLOCKS.jsonl")
    by_dir = {}
    for direction in ("client_tx","service_tx","service_rx","client_rx"):
        blob = (path.parent/(direction.upper()+".bin")).read_bytes()
        cursor = 0
        packets = {}
        for stamp in (k for k in lines(path) if k["direction"]==direction):
            assert stamp["offset"] == cursor
            payload = blob[cursor:cursor+stamp["nbytes"]]
            cursor += len(payload)
            packets[stamp["id"]] = (payload,stamp["at_ns"])
        assert cursor == len(blob)
        by_dir[direction] = packets
    tx,forward,rx,back = by_dir.values()
    assert set(tx)==set(forward) and set(rx)==set(back)
    assert all(rx[i][0] == back[i][0] for i in rx)
    assert read(service/"003_catalog/RX.bin")["result"]["tools"] == actual_catalog
    assert read(next(service.glob("*_ping/RX.bin")))["result"] == {}
    audit = lines(service/"AUDIT.jsonl")
    requests = {i:json.loads(p[0]) for i,p in tx.items()}
    business = {i:q for i,q in requests.items() if q["method"]=="tools/call"}
    assert len(business) == len(expected)
    outputs, costs, traced = [],[],0
    for (i,q),(tool,original,normalized) in zip(business.items(),expected,strict=True):
        assert q["params"]["name"] == tool and q["params"]["arguments"] == original
        effective = deepcopy(q)
        effective["params"]["arguments"] = normalized
        assert json.loads(forward[i][0]) == effective
        if original == normalized:
            assert tx[i][0] == forward[i][0]
        receipt = json.loads(rx[i][0])["result"]
        body = json.loads(receipt["content"][0]["text"])
        clocks = [d[i][1] for d in (tx,forward,rx,back)]
        assert clocks == sorted(clocks)
        costs.append(dict(changed=original!=normalized,pre_forward_ns=clocks[1]-clocks[0],
                          bytes_saved=len(tx[i][0])-len(forward[i][0]),reply_bytes=len(rx[i][0])))
        if receipt.get("isError"):
            assert body["status"]=="error" and not body["executed"]
        else:
            assert body["binding"]["runtime_source_sha256"]==SOURCE and body["execution_authority"] is False
            tr, = [e for e in audit if e.get("trace_id")==body["trace_id"] and e["event"]=="request_trace"]
            ob, = [e for e in audit if e.get("trace_id")==body["trace_id"] and e["event"]=="observe"]
            assert tr["identity_check"]["actual"]["source_sha256"]==SOURCE and tr["pid"]==ob["pid"]
            assert ob["session_id"]==original["session_id"] and ob["scene_revision"]==body["binding"]["scene_revision"]
            assert ob["task_work"]["kernel_calls"]>0 and not ob["task_work"]["result_cache_hit"]
            traced += sum(s["name"]=="host.capture" for s in tr["trace"]["spans"])
        outputs.append(semantic(body))
    assert captures == traced
    close = read(service/"CLOSE.json")
    assert close["clean"] and close["exit_code"]==0 and not close["forced"]
    assert r["GUI_closed"]["process_reaped"] and r["GUI_closed"]["released_port"] and r["GUI_closed"]["exit_code"]==0
    return outputs,dict(reads=captures, forwards=len(expected), costs=costs, wall_ns=r["ended_ns"]-r["before_lane_ns"])


def run():
    files = integrity()
    oracle = triangle_oracle(REPO)
    frozen = read(RAW/"fixtures/FREEZE.json")
    catalog = read(RUNS/"M6-PLUGIN-NEAREST-ENTRY-002/qualify/attempt_001/X3/service/candidate/003_catalog/RX.bin")["result"]["tools"]
    schema = next(t["inputSchema"]["properties"]["query"] for t in catalog if t["name"] == OBS)
    clause, = [x["then"] for x in schema["allOf"] if x.get("if",{}).get("properties",{}).get("mode",{}).get("const")=="surface_nearest"]
    assert clause["additionalProperties"] is False and set(clause["properties"])=={"mode","objects"}
    cases,all_lanes = {},[]
    for c in frozen["cases"]:
        original_call(c)
        truth = fixture_truth(c,oracle)
        raw,legal = c["original_arguments"],c["valid_arguments"]
        bodies,records = {},{}
        for label,original,effective in [("stock_original",raw,raw),("stock_legal",legal,legal),("adapter_original",raw,legal)]:
            folder = FORMAL/c["case_id"]/label
            assert digest(folder/"native/input.blend") == c["asset"]["sha256"]
            values,record = lane(folder,[(OBS,original,effective)],catalog,c["geometry"])
            bodies[label],records[label] = values[0],record
            all_lanes.append(record)
        assert bodies["stock_original"]["status"]=="error" and records["stock_original"]["reads"]==0
        b = bodies["adapter_original"]
        assert b == bodies["stock_legal"] and records["stock_legal"]["reads"]==records["adapter_original"]["reads"]==1
        assert b["unit"]=="m" and b["best_known_distance_m"]==truth["m"] and b["focal"]["name"]==c["focal"]
        assert sorted(o["name"] for o in b["best_known_objects"])==truth["winners"]
        assert sorted(o["name"] for o in b["unresolved"])==c["truth"]["unknown_names"]
        cover=b["coverage"]
        assert cover["distance_valid"]+cover["strictly_excluded"]+cover["unresolved"]==cover["targets_excluding_focal"]==len(c["geometry"])-1
        if b["unresolved"]:
            assert b["status"]=="partial" and b["distance_m"] is None
            assert b["unresolved"][0]["reason"]=="surface_geometry_work_limit"
        else:
            assert b["status"]=="complete" and b["distance_m"]==truth["m"]
            assert sorted(o["name"] for o in b["nearest_objects"])==truth["winners"]
        cases[c["case_id"]]=dict(truth=truth,coverage=cover,lanes=records)
    controls=read(RAW/"CONTROLS.json")
    requests=[(c["tool"],c["arguments"],c["arguments"]) for c in controls["historical"]+controls["minimal"]]
    assert len(requests)==18 and len(controls["historical"])==13
    results=[]
    for arm in "AB":
        values,rec=lane(FORMAL/"protected_controls"/arm,requests,catalog)
        all_lanes.append(rec)
        results.append(values)
        assert rec["reads"]==1 and not any(x["changed"] for x in rec["costs"])
    assert results[0]==results[1] and all(row["status"]=="error" for row in results[1][:13])
    costs=[x for lane_cost in all_lanes for x in lane_cost["costs"] if x["changed"]]
    formal=read(FORMAL/"RESULT.json")
    return dict(files=files,cases=cases,control_requests_per_arm=len(requests),lanes=len(all_lanes),
                forwards=sum(r["forwards"] for r in all_lanes),native_reads=sum(r["reads"] for r in all_lanes),
                forward_processing_ns=[min(x["pre_forward_ns"] for x in costs),max(x["pre_forward_ns"] for x in costs)],
                bytes_saved=[min(x["bytes_saved"] for x in costs),max(x["bytes_saved"] for x in costs)],
                total_lane_wall_ns=sum(r["wall_ns"] for r in all_lanes),
                formal_wall_ns=formal["ended_ns"]-read(formal["opening"]["path"])["began_ns"])


if __name__=="__main__":
    print(json.dumps(run(),indent=2,ensure_ascii=False))
