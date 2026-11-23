"""Check archive replay against real publications and pin the final evidence."""
from collections import Counter
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from entry import CYCLE,HERE,PRIVATE,artifact,fresh,module,read,verify
from summarize import semantics
import replay


def decode_measurement():
    existing=PRIVATE/"ARCHIVED_DECODE.json"
    if existing.is_file():
        return artifact(existing)
    decoder=module("decoded_024_timing",PRIVATE/"runtime/A/repo/human_eye_plugin/scene_residency.py")
    records={}
    archive=PRIVATE/"replay_inputs"
    for name in ("m3","assembly","rail"):
        current=decoder.SceneDeltaDecoder()
        folder=PRIVATE/"diagnostic"/name/"native/WIRE"
        rows=[]
        for wire in sorted(folder.iterdir()):
            if not wire.is_dir() or not (wire/"REQUEST.bin").is_file() or not (wire/"RESPONSE.bin").is_file():
                continue
            try:
                req=replay.request_envelope(replay.load_json(wire/"REQUEST.bin"))
            except (ValueError,KeyError,TypeError,SyntaxError):
                continue
            if req["command"] not in ("capture","capture_task"):
                continue
            start=time.perf_counter_ns()
            raw=replay.response_envelope(replay.load_json(wire/"RESPONSE.bin"),req)
            parsed=time.perf_counter_ns()
            full=current.apply(raw)
            ended=time.perf_counter_ns()
            expected=archive/(name+"_packets")/(wire.name+"_"+req["command"]+".json")
            if replay.encode(full)!=replay.encode(replay.load_json(expected)):
                raise ValueError("archived native resource decode differs from frozen packet")
            rows.append(dict(wire=wire.name,command=req["command"],envelope_decode_ns=parsed-start,
                scene_resource_decode_ns=ended-parsed,had_resource_payload=bool(raw.get("resources")),
                response=artifact(wire/"RESPONSE.bin")))
        records[name]=rows
    return fresh(PRIVATE/"ARCHIVED_DECODE.json",dict(cycle_id=CYCLE,timing_scope="archive native response parse and product SceneDeltaDecoder.apply, no socket or Blender",records=records))


def main():
    actual=read(HERE/"RESULTS.json")
    result=read(PRIVATE/"replay/RECEIPT.json")
    comparisons={}
    for scene in result["scenes"].values():
        if scene.get("error"):
            raise ValueError("archived replay scene incomplete")
        for row in scene["results"]:
            key=row["case"]
            observed=semantics(row)
            if not row["valid"] or observed!=actual["actual"][key]["semantic_reference"]:
                raise ValueError("archived replay public semantics drifted: "+key)
            comparisons.setdefault(key,[]).append(dict(arm=row["arm"],path=row["path"],receipt=row["receipt"],
                request_wall_s=row["request_wall_s"],work=row["work"]))
    if set(comparisons)!=set(actual["actual"]) or any(len(rows)!=3 for rows in comparisons.values()):
        raise ValueError("incomplete replay comparisons")
    decoder=decode_measurement()
    records={}
    refs=dict(actual=HERE/"RESULTS.json",inputs=PRIVATE/"inputs/INPUTS.json",entry_preflight=PRIVATE/"preflight_v3/PREFLIGHT.json",
        preflight_guard_failure=PRIVATE/"preflight/PREFLIGHT.json",preflight_pid_failure=PRIVATE/"preflight_v2/PREFLIGHT.json",
        input_first_attempt=PRIVATE/"inputs/FREEZE_ATTEMPT_01.json",independent_exhaustive=PRIVATE/"ORACLE.json",
        archive_exact=PRIVATE/"archive_exact/RESULT.json",replay_freeze=PRIVATE/"replay_inputs/FREEZE.json",
        native_lean_warm=PRIVATE/"warm/RECEIPT.json",native_lean_cold=PRIVATE/"cold/RECEIPT.json",
        native_instrumented=PRIVATE/"diagnostic/RECEIPT.json",replay=PRIVATE/"replay/RECEIPT.json")
    for key,path in refs.items():
        records[key]=artifact(path)
    for child in ("runtime","instrumented"):
        for arm in "AOT":
            records[child+"_"+arm]=artifact(PRIVATE/child/arm/"BUILD.json")
    studies={path.relative_to(PRIVATE).as_posix():artifact(path) for path in sorted(PRIVATE.rglob("*DEADLINE*.json"))}
    for folder_name in ("deadline","deadline_control"):
        folder=PRIVATE/folder_name
        if folder.is_dir():
            studies.update({path.relative_to(PRIVATE).as_posix():artifact(path)
                for path in sorted(folder.glob("*.json"))})
    ref=fresh(HERE/"EVIDENCE.json",dict(cycle_id=CYCLE,records=records,archived_decode=decoder,
        replay_comparisons=comparisons,deadline_studies=studies,
        activity=dict(model_consumers=0,paid_calls=0,training=0,deployment=0),
        source_diff_only=[artifact(path) for path in sorted((HERE/"patches").glob("*.patch"))]))
    print(ref["sha256"])


if __name__=="__main__":
    main()
