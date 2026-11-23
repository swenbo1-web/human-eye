"""029 immutable native source bindings; no Blender or candidate execution."""
from __future__ import annotations

import argparse
import copy
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private/inputs"
DEFAULT = PRIVATE / "INPUTS.json"
CONTRACT = "ee04be7a1fddfcbeee98e95adefa3aef031be79e"
OLD_MANIFEST = ROOT / "verification/m6_bvh_entry_qualification_024/private/inputs/INPUTS.json"
OLD_INPUTS = ROOT / "verification/m6_bvh_entry_qualification_024/inputs.py"
OLD_SHA = "e743c8eab6fde6e5d9c53056805a7bf983945b0b9d44cbdd772f5d23862cb4b3"
M4_DIR = ROOT / "verification/m6_bounded_surface_scan_live_028/private/runs/measure_01/wave_01/A"
M4_PINS = {
    "slot": (M4_DIR / "SLOT.json", "4911e53aa0b1620c6190a0a56a41124d8641c2e7e04c2dc71e2d16af32c3ca53"),
    "snapshot": (M4_DIR / "BASE_ACTUAL_SNAPSHOT.json", "7caf71a71d66e1576c069bdc47a60f8e7ab6dd680c29eaf8f9375415bb255436"),
    "blend": (ROOT / "verification/m4_surface_scan_001/qualification/assembly.blend", "7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66"),
    "truth": (ROOT / "verification/m4_surface_scan_001/qualification/BASE_TRUTH.json", "a0f14b1a48601590445ce5e2d13bb34f56647caa2acedf3eeac97b32e8a656c7"),
}
M4_SQUARED = Q(712465322006677547697286704489, 909856526336129705155387084242944)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,separators=(",", ":")).encode()


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}


def verify_ref(ref):
    now = artifact(ref["path"])
    if any(now[k]!=ref[k] for k in ("bytes","sha256")):
        raise ValueError("frozen_native_source_changed:"+ref["path"])


def _fresh(path, raw):
    if path.exists():
        if path.read_bytes()!=raw:
            raise ValueError("refuse_to_replace_frozen_input:"+str(path))
    else:
        with path.open("xb") as stream:
            stream.write(raw)


def _old_reader():
    name = "_bvh029_frozen024_inputs"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name,OLD_INPUTS)
        value = importlib.util.module_from_spec(spec)
        sys.modules[name]=value
        spec.loader.exec_module(value)
    return sys.modules[name]


def _id(name):
    return "blender:"+hashlib.sha256(canonical(["",name])).hexdigest()


def scene_objects(scene):
    source = json.loads(Path(scene["snapshot"]["path"]).read_bytes())
    result = []
    for row in source["objects"]:
        faces = row.get("triangles",row.get("faces"))
        matrix = row["matrix_world"]
        world = row.get("vertices_world")
        derived = world is None
        if derived:
            world = [[((m[0]*p[0]+m[1]*p[1])+m[2]*p[2])+m[3] for m in matrix[:3]]
                     for p in row["vertices_local"]]
        polygon_map = None
        polygons = row.get("polygons")
        if isinstance(polygons,list) and len(polygons)==len(faces):
            native = [p["vertices"] if isinstance(p,dict) else p for p in polygons]
            if native == faces:
                polygon_map = list(range(len(faces)))
        result.append({"name":row["name"],"object_id":row.get("object_id",_id(row["name"])),
            "vertices_local":row["vertices_local"],"vertices_world":world,"matrix_world":matrix,
            "triangles":faces,"native_polygon_ids":polygon_map,
            "coordinate_provenance":"derived_from_sealed_actual_local_and_matrix_binary64" if derived else "sealed_actual_world_binary64"})
    return result


def _mesh_ref(vertices,faces):
    raw_v = b"".join(struct.pack("<3d",*p) for p in vertices)
    raw_f = b"".join(struct.pack("<3q",*f) for f in faces)
    return {"vertices_f64_bytes":len(raw_v),"vertices_f64_sha256":hashlib.sha256(raw_v).hexdigest(),
            "faces_i64_bytes":len(raw_f),"ordered_faces_i64_sha256":hashlib.sha256(raw_f).hexdigest(),
            "vertices":len(vertices),"triangles":len(faces)}


def case_meshes(case_id, manifest=None):
    doc = manifest if isinstance(manifest,dict) else load(manifest)
    case = next(c for c in doc["cases"] if c["id"]==case_id)
    scene = next(s for s in doc["scenes"] if s["id"]==case["scene_id"])
    objects = {o["name"]:o for o in scene_objects(scene)}
    rows = [list(range(len(objects[name]["triangles"]))) for name in case["pair"]]
    if "selected_source_triangle_indices" in case:
        rows[0] = case["selected_source_triangle_indices"]
    meshes,metadata = [],[]
    for name,source_rows in zip(case["pair"],rows):
        obj = objects[name]
        faces = [obj["triangles"][i] for i in source_rows]
        mesh = SimpleNamespace(vertices=obj["vertices_world"],faces=faces)
        meshes.append(mesh)
        metadata.append({"name":name,"object_id":obj["object_id"],"native_source_triangle_rows":source_rows,
            "native_polygon_ids":None if obj["native_polygon_ids"] is None else [obj["native_polygon_ids"][i] for i in source_rows],
            "source_vertex_indices":list(range(len(mesh.vertices))),"coordinate_provenance":obj["coordinate_provenance"],
            "geometry":_mesh_ref(mesh.vertices,mesh.faces),"snapshot":scene["snapshot"],"blend":scene["blend"]})
    if len(meshes[0].faces)*len(meshes[1].faces)!=case["input_triangle_pair_count"]:
        raise ValueError("original_case_triangle_domain_changed:"+case_id)
    return meshes[0],meshes[1],{"case":case,"scene_id":scene["id"],"sources":metadata}


def freeze(output_dir=None):
    started,cpu=time.perf_counter(),time.process_time()
    out=Path(output_dir).resolve() if output_dir else PRIVATE
    if not out.is_relative_to((HERE/"private").resolve()):
        raise ValueError("inputs_must_stay_in_029_private")
    out.mkdir(parents=True,exist_ok=True)
    if (out/"INPUTS.json").exists():
        return load(out/"INPUTS.json")
    if artifact(OLD_MANIFEST)["sha256"]!=OLD_SHA:
        raise ValueError("fixed024_input_manifest_changed")
    old = _old_reader().load(OLD_MANIFEST)
    scenes,cases=[],[]
    for scene in old["scenes"]:
        new = {k:copy.deepcopy(scene[k]) for k in ("id","unit","coordinate_frame","frame","subframe","scale_length","provenance")}
        for kind in ("blend","snapshot"):
            original=scene[kind];verify_ref(original)
            target=out/(scene["id"]+(".blend" if kind=="blend" else "_SNAPSHOT.json"))
            _fresh(target,Path(original["path"]).read_bytes());new[kind]=artifact(target)
        scenes.append(new)
        for case in scene["cases"]:
            item=copy.deepcopy(case);item["scene_id"]=scene["id"];cases.append(item)
    pins={}
    values={}
    for name,(path,expected) in M4_PINS.items():
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:
            raise ValueError("fixed_independent_heavy_pin_changed:"+name)
        target=out/("M4_"+name+(".blend" if name=="blend" else ".json"))
        _fresh(target,raw);pins[name]=artifact(target)
        if name!="blend":values[name]=json.loads(raw)
    slot,snapshot,truth=values["slot"],values["snapshot"],values["truth"]
    record=next(r for r in slot["responses"] if r["label"]=="BASE")
    names={_id(o["name"]):o["name"] for o in snapshot["objects"]}
    distance={tuple(r["object_ids"]):r.get("distance_m") for r in record["work"]["dispositions"]}
    eligible=[]
    for key,pair in record["work"]["pairs"].items():
        ids=tuple(json.loads(key));work=pair["surface_work"];d=distance.get(ids)
        if work.get("node_pair_visits",0)>0 and d is not None and d>0:
            eligible.append((work["narrow_phase_pairs"],ids,work["node_pair_visits"]))
    eligible.sort(key=lambda x:(-x[0],x[1]))
    selected=eligible[0]
    if [names[i] for i in selected[1]]!=["Obj_014","Obj_003"] or selected[0]!=972 or selected[2]!=511:
        raise ValueError("contract_registered_selector_not_reproduced")
    reference=next(r for r in truth["pairs"] if {r["object_a"],r["object_b"]}=={"Obj_014","Obj_003"})
    sq=reference["exact_squared_distance_m2"]
    if Q(int(sq["numerator"]),int(sq["denominator"]))!=M4_SQUARED:
        raise ValueError("contract_independent_rational_reference_differs")
    native=reference["witness"]
    def point(name):return [str(Q(int(x["numerator"]),int(x["denominator"]))) for x in native[name]]
    if (reference["object_a"],reference["object_b"])!=("Obj_003","Obj_014"):
        raise ValueError("historical_reference_endpoint_order_changed")
    _fresh(out/"M4_INDEPENDENT_REFERENCE.json",json.dumps({"distance_squared_m2":str(M4_SQUARED),
        "pair_order":["Obj_014","Obj_003"],"historical_reference_pair_order":["Obj_003","Obj_014"],
        "one_independent_witness_world_m":[point("point_b"),point("point_a")],
        "one_independent_witness_native_triangle_rows":[native["triangle_b"],native["triangle_a"]],
        "canonical_row_claim":False,"full_independent_record":reference},ensure_ascii=False,indent=2).encode()+b"\n")
    scenes.append({"id":"m4_independent","blend":pins["blend"],"snapshot":pins["snapshot"],
        "unit":"m","coordinate_frame":"world","frame":1,"subframe":0.,"scale_length":1.,
        "provenance":"fixed028_actual_BASE_24_object_snapshot_from_independent_assembly"})
    cases.append({"id":"m4_independent_heavy","scene_id":"m4_independent","pair":["Obj_014","Obj_003"],
        "role":"independent_heavy_primary_qualification","input_triangle_pair_count":128*28,
        "query":{"mode":"task","objects":[{"name":"Obj_014"},{"name":"Obj_003"}],"requested_facts":["surface_proximity"]},
        "include_image":False,"historical_independent_reference":artifact(out/"M4_INDEPENDENT_REFERENCE.json")})
    contract=subprocess.check_output(["git","show",CONTRACT+":docs/M6_BVH_WITNESS_PROJECTION_029_TASK.md"],cwd=ROOT)
    _fresh(out/"CONTRACT.md",contract)
    doc={"schema":"m6-bvh-witness-projection-inputs-v1","cycle_id":"M6-BVH-WITNESS-PROJECTION-029",
        "contract":artifact(out/"CONTRACT.md"),"inputs_source":artifact(__file__),"old024_manifest":artifact(OLD_MANIFEST),
        "old024_inputs_source":artifact(OLD_INPUTS),"scenes":scenes,"cases":cases,"case_order":[c["id"] for c in cases],
        "warm_primary_cases":["m3_development","m3_peer","m3_untuned","assembly_holdout","m4_independent_heavy"],
        "pre_registered_light_cases":["m3_untuned","assembly_holdout"],
        "linear_and_source_mapping_controls":["m3_linear","rail_whole","rail_box"],
        "independent_heavy_selector":{"source":pins["slot"],"rule":"positive_distance_and_real_dual_tree_then_largest_narrow_phase_count_then_native_ID_lexicographic",
            "selected_object_IDs":list(selected[1]),"narrow_phase_pairs":selected[0],"node_pair_visits":selected[2],
            "eligible_count":len(eligible),"no_029_performance_or_candidate_result_used":True},
        "independent_heavy_sources":pins,"gate":"source_identities_and_original_query_domains_frozen_before_029_geometry_run",
        "work":{"wall_s":time.perf_counter()-started,"CPU_s":time.process_time()-cpu},"Blender":0,"candidate_solver_calls":0}
    _fresh(out/"INPUTS.json",json.dumps(doc,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False).encode()+b"\n")
    return load(out/"INPUTS.json")


def load(path=None,*,verify_files=True):
    doc=json.loads(Path(path or DEFAULT).read_bytes())
    if verify_files:
        for ref in (doc["inputs_source"],doc["contract"],doc["old024_manifest"],doc["old024_inputs_source"]):verify_ref(ref)
        for scene in doc["scenes"]:
            verify_ref(scene["blend"]);verify_ref(scene["snapshot"])
        for ref in doc["independent_heavy_sources"].values():verify_ref(ref)
        for case in doc["cases"]:
            if "historical_independent_reference" in case:verify_ref(case["historical_independent_reference"])
    return doc


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--verify",action="store_true");args=parser.parse_args()
    doc=load() if args.verify else freeze()
    print(json.dumps({"manifest":artifact(DEFAULT),"cases":doc["case_order"],"work":doc["work"],"gate":doc["gate"]}))
