"""Distinguish the consumed fixture's stale paths from actual recorded model tool evidence."""

import json

from make016 import FIXTURE, ORIGINAL, ORIGINAL_SHA, PRIVATE, ROOT, pin, read, save


def tags(value, terms):
    text=json.dumps(value,ensure_ascii=False).lower()
    return [word for word in terms if word in text]


def rows(file):
    return [json.loads(line) for line in file.read_bytes().splitlines()]


def inspect():
    source=pin(ORIGINAL)
    assert source["sha256"]==ORIGINAL_SHA
    original=read(PRIVATE/"reopened/RECEIPT.json")
    corrected=read(PRIVATE/"reopened_002/RECEIPT.json")
    stale_paths={i["name"]:i["file"] for i in original["survey"]["images"]
                 if "fps-blender-models" in i["file"].lower()}
    fresh=[(i["file"],i["packed_file_hints"]) for i in corrected["survey"]["images"] if i["source"]=="FILE"]
    assert len(stale_paths)==len(fresh)==4
    formal=ROOT/"runtime/formal_001/RESULT.json"
    terminal=read(formal)
    assert terminal["model_turns_submitted"]==1
    path=ROOT/"runtime/formal_001/s01/attempt_001"
    tx,rx=[path/"app_protocol"/f"{gate}.jsonl" for gate in ("TX","RX")]
    dispatch={r["id"]:r["method"] for r in rows(tx) if "id" in r and "method" in r}
    needles=("fps-blender-models","character_orbit_refined_v23","codex-clipboard","outputs\\\\textures")
    emitted=[]
    for row in rows(rx):
        hit=tags(row,needles)
        if hit:
            emitted.append(dict(frame_id=row.get("id"),method=dispatch.get(row.get("id")) or row.get("method"),matches=hit))
    tool_path=path/"turn_1/TURN.json"
    actual=read(tool_path)
    events=[entry["item"] for entry in actual["tools"]]
    calls=[dict(name=t["tool"],status=t["status"],request_matches=tags(t.get("arguments"),needles),
                response_matches=tags(t.get("result"),needles)) for t in events]
    probes=[f for t in events if isinstance(t.get("arguments"),dict) and (f:=t["arguments"].get("code"))]
    introspection=("bpy.data.images","packed_files","os.listdir","os.scandir","open_mainfile","open(","pathlib.path")
    record=dict(status="original_fallback_reachable_but_no_observed_tool_exposure",
        present_in_consumed_blend=stale_paths,corrected_reopened_image_and_packed_paths=fresh,
        original_asset_unchanged=source,revision=pin(FIXTURE/"PUBLIC_002.json"),formal=pin(formal),
        actual_app_tx=pin(tx),actual_app_rx=pin(rx),actual_turn=pin(tool_path),
        matches_in_app_frames=emitted,actual_model_tool_items=calls,
        native_python_reference_count=len(probes),actual_native_introspection_matches=[tags(flag,introspection) for flag in probes],
        note="A normal native Python read could inspect image paths. In the consumed slot no recorded tool argument or response exposed them. The only old project directory in the raw app frames is a controller config/read admin response; the provider's internal context is not observed.")
    return save(PRIVATE/"PATH_HINT_AUDIT.json",record)


if __name__=="__main__":
    print(inspect())
