"""Create the 003 display-only alternate while preserving the consumed 016 matrix."""

from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from make016 import (FIXTURE,ORIGINAL,ORIGINAL_SHA,PRIVATE,ROOT,STUDIO_ROLES,VIEWS,
                     checked,pin,pixel_parity,read,run,same_native,save)

TURN=ROOT/"runtime/formal_001/s01/attempt_001/turn_1/TURN.json"
FORMAL=ROOT/"runtime/formal_001/RESULT.json"
ADDON=ROOT/"runtime/gui_support/blender_mcp.py"
ADDON_SHA="c836e1e7f9a7177e0101abeb9b34d80103e194dcdec8d086deb0bd9251451767"
OBSERVED_NATIVE_CODE_SHA="4d6881bc85f99e52cae410fc2d168010688fac2eb8bab592a6e29fc9ea06e7eb"


def render_inputs():
    old=read(TURN)["tools"]
    code,=[entry["item"]["arguments"]["code"] for entry in old if entry["item"]["tool"]=="execute_blender_code"]
    if sha256(code.encode()).hexdigest()!=OBSERVED_NATIVE_CODE_SHA:
        raise ValueError("Only the reviewed historical read-only mesh inventory may execute")
    addon=pin(ADDON)
    if addon["sha256"]!=ADDON_SHA:
        raise ValueError("Ordinary Blender handler identity changed")
    return dict(metadata_audit=True,addon=addon,known_readonly_code=code),old


def normalize_state(state):
    shaped=dict(state)
    shaped["object_labels"]=[pair[:2] for pair in shaped["object_labels"]]
    shaped["material_slots"]=[{k:v for k,v in x.items() if k!="name"} for x in shaped["material_slots"]]
    shaped["texture_datablocks"]=sorted((v["path"],v["pack"]) for v in shaped["texture_datablocks"])
    return shaped


def observed_hit(items,term):
    return [entry["item"]["tool"] for entry in items if term in
            json.dumps(entry["item"].get("result"),ensure_ascii=False)]


def evidence(before,after,mapping,old):
    before_labels={m["before"]:m["after"] for m in mapping}
    old_reply=before["ordinary_offline_handlers"]
    new_reply=after["ordinary_offline_handlers"]
    context=lambda r:json.dumps(r,ensure_ascii=False)
    matches={term:observed_hit(old,term) for term in before_labels}
    before_names=sorted(label for label in before_labels if label in context(old_reply))
    after_names=sorted(label for label in before_labels if label in context(new_reply))
    assert matches["Face_EyeSymmetry_v18"] and matches["OrbitSkin_SeamMatched_v21"]
    assert set(before_names)>={"Face_EyeSymmetry_v18","OrbitSkin_SeamMatched_v21"} and not after_names
    wanted=[f"Material {i:02}" for i in range(1,6)]
    assert after["survey"]["materials"]==wanted
    for displayed in wanted:
        assert displayed in context(new_reply["native_world_state"]) and displayed in context(new_reply["native_object"])
        assert displayed in new_reply["native_python"]["result"]
    assert after["survey"]["mesh"]=="Character mesh"
    assert after["survey"]["object"]==before["survey"]["object"]
    assert not after["survey"]["texts"] and not any(row["properties"] for row in after["survey"]["scene_objects"])
    return dict(actual_consumed_slot_matches=matches,matches_before_offline=before_names,
                legacy_id_matches_after_offline=after_names,material_names=after["survey"]["materials"],
                mesh_name=after["survey"]["mesh"],functional_uv_names_unchanged=after["survey"]["uv_layers"])


def main():
    began=perf_counter_ns()
    early=[pin(FORMAL),pin(FIXTURE/"PUBLIC.json"),pin(FIXTURE/"PUBLIC_002.json"),pin(ORIGINAL)]
    assert early[-1]["sha256"]==ORIGINAL_SHA
    prev=read(FIXTURE/"PUBLIC_002.json")
    first=read(FIXTURE/"PUBLIC.json")
    earlier_inputs=[first["current_blend"],prev["current_blend"]]
    old=checked(prev["current_blend"])
    artifact=FIXTURE/"input_003/current.blend"
    artifact.parent.mkdir(exist_ok=False)
    internals,tool_items=render_inputs()
    old_job,old_process=run(old,PRIVATE/"names_before_003",**internals)
    changed,prepare_process=run(old,PRIVATE/"prepare_003",operation="neutral_display_names",
                                destination=str(artifact),output_directory=str(artifact.parent))
    fresh,fresh_process=run(artifact,PRIVATE/"reopened_003",views=VIEWS,**internals)
    studio,studio_process=run(artifact,PRIVATE/"studio_reopened_003",studio_roles=STUDIO_ROLES)
    assert len({x["pid"] for x in (old_job,changed,fresh,studio)})==4
    assert [pin(i["path"]) for i in early]==early
    assert [pin(i["path"]) for i in earlier_inputs]==earlier_inputs
    assert normalize_state(old_job["graph_and_uv_selectors"])==normalize_state(fresh["graph_and_uv_selectors"])
    assert fresh["input"]==studio["input"]==changed["prepared"]==pin(artifact)
    before=read(PRIVATE/"original_frames/RECEIPT.json")
    original_studio=read(PRIVATE/"studio_original/RECEIPT.json")
    native=fresh["survey"]["native"]
    assert all(same_native(native,x) for x in (before["survey"]["native"],old_job["survey"]["native"],studio["survey"]["native"]))
    workbook=pixel_parity(before,fresh,"frames")
    previews=pixel_parity(original_studio,studio,"studio_frames")
    assert all(workbook.values()) and all(previews.values())
    name_audit=evidence(old_job,fresh,changed["display_only_mapping"],tool_items)
    cfg=read(checked(prev["view_config"]))
    for k in STUDIO_ROLES:
        frame={i:v for i,v in studio["studio_frames"][k].items() if i not in ("file","image","render_ns")}
        assert frame==cfg["studio_registration"][k]
    scope=read(PRIVATE/"BASELINE_002.json")["protected_domain"]
    public=save(FIXTURE/"PUBLIC_003.json",dict(**{**prev,"current_blend":pin(artifact)}, engineering_only=True))
    return save(PRIVATE/"NEUTRAL_003.json",dict(status="verified_display_names_and_exact_physical_parity",
         alternate_public=public,previous=early,previous_native_inputs=earlier_inputs,original_preserved=pin(ORIGINAL),
         display_only_mapping=changed["display_only_mapping"],name_audit=name_audit,
         independent_reopened_native=native,protected_domain=scope,all_native_arrays_bit_exact=True,
         original_used_packed_texture_bytes_and_links_unchanged=True,
         shader_nodes_links_input_defaults_and_uv_selectors_equal=True,
         all_workbench_rgb_exact=workbook,all_material_studio_rgb_exact=previews,
         offline_ordinary_readbacks=[pin(PRIVATE/leaf/"RECEIPT.json") for leaf in ("names_before_003","reopened_003")],
         processes=[old_process,prepare_process,fresh_process,studio_process],
         end_to_end_preparation_ns=perf_counter_ns()-began,
         formal_slots_restarted=0,new_models=0))


if __name__=="__main__":
    print(main())
