"""Frozen 033 archived native allocations and ordinary host-boundary replay.

Snapshot decoding, per-request full broad phase and SceneDeltaDecoder are part
of the worker's measured offline replay. This never claims live acquisition.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import hashlib
import importlib.util
from itertools import combinations, product
import json
import math
from pathlib import Path
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private/inputs"
DEFAULT = HERE / "inputs.json"
CONTRACT = "1ed6f6906a4c7b60813fdb8fde23dbc9196dd567"
THRESHOLDS = (.002, .001, .003, .004)
ORDERS = ("ABCD", "BADC", "CDAB", "DCBA", "ACDB", "BDCA")
NEW = {
    "rail21": ("D:/he_m4_rail_source_region_product_native_001/slots/P1/TERMINAL_SOURCE.json", "f2cfa4b64b9525b00ff7c77b4d222ace3676e573687eebb0580ca6efd98bd51a"),
    "assembly28": ("D:/he_m4_assembly_cross_asset_product_native_001/slots/P1/TERMINAL_SOURCE.json", "ad5adb6392a5e3487cb6dba4657a9d743561d2b9dfcb1242e4bb5099f5c839ab"),
}

def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()

def artifact(path):
    p = Path(path).resolve(strict=True); b = p.read_bytes()
    return dict(path=str(p), bytes=len(b), sha256=hashlib.sha256(b).hexdigest())

def verify(ref):
    now = artifact(ref["path"])
    assert all(now[k] == ref[k] for k in ("bytes", "sha256")), ref["path"]

def save(path, doc=None, *, raw=None):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    if raw is None: raw = json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2).encode()+b"\n"
    if p.exists():
        assert p.read_bytes()==raw,"refuse_to_replace_frozen_bytes:"+str(p)
        return artifact(p)
    with p.open("xb") as f: f.write(raw)
    return artifact(p)

def normalize(raw):
    rows = []
    for o in raw["objects"]:
        e = o.get("evaluated", o)
        v = e.get("vertices_local", e.get("vertices"))
        w = e.get("vertices_world_m", e.get("vertices_world"))
        faces = e.get("triangles", e.get("faces"))
        matrix = o["matrix_world"]
        if w is None: w = [[sum(matrix[r][c]*p[c] for c in range(3))+matrix[r][3] for r in range(3)] for p in v]
        oid = o.get("object_id") or "blender:"+hashlib.sha256(canonical(["", o["name"]])).hexdigest()
        edges = e.get("edges")
        if edges is not None:
            # Native 027 QA stores edge index plus vertices; transport carries
            # the identical ordered native endpoint rows without that label.
            edges = [edge["vertices"] if isinstance(edge, dict) else edge for edge in edges]
        if edges is None:
            polygons = e.get("polygons", faces)
            polygons = [p.get("vertices") if isinstance(p, dict) else p for p in polygons]
            edges = [list(edge) for edge in sorted({tuple(sorted((a,b))) for p in polygons for a,b in zip(p,p[1:]+p[:1]) if a!=b})]
        assert len(v) == len(w) and all(len(p)==3 and all(math.isfinite(x) for x in p) for p in w)
        rows.append(dict(name=o["name"], object_id=oid, instance_id=str(o.get("instance_id", oid)),
            vertices_local=v, vertices_world_m=w, triangles=faces, edges=edges, matrix_world=matrix,
            native_polygon_ids=e.get("triangle_polygons"),
            local_axes=[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]], pivot_world=[matrix[r][3] for r in range(3)]))
    return sorted(rows, key=lambda x:x["object_id"])

def freeze():
    import subprocess
    began, cpu = time.perf_counter(), time.process_time()
    old_path = HERE.parent/"m6_bounded_surface_scan_027/inputs.py"
    spec = importlib.util.spec_from_file_location("_frozen033_027", old_path)
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    previous = old.load()
    scenes = {}
    sources = {"old027_inputs": artifact(old_path), "old027_manifest": artifact(old.DEFAULT)}
    for scene in ("base027", "rail21", "assembly28", "edit027"):
        ref = previous["frames"]["EDIT" if scene=="edit027" else "BASE"]["actual_snapshot"] if scene in ("base027","edit027") else artifact(NEW[scene][0])
        verify(ref)
        if scene in NEW: assert ref["sha256"] == NEW[scene][1]
        raw = Path(ref["path"]).read_bytes(); capture = json.loads(raw); meshes = normalize(capture)
        expected = 24 if scene in ("base027","edit027") else 21 if scene=="rail21" else 28
        assert len(meshes)==expected
        raw_ref = save(PRIVATE/(scene+"_SOURCE.json"),raw=raw)
        mesh_ref = save(PRIVATE/(scene+"_MESHES_v2.json"),dict(schema="033-native-world-meshes-v1",scene=scene,
            original_source=ref,objects=meshes,coordinate_frame="world",unit="m",native_triangle_order_unchanged=True))
        scenes[scene] = dict(source=raw_ref, original_source=ref, mesh_file=mesh_ref, objects=len(meshes),
            total_pairs=expected*(expected-1)//2, names={m["object_id"]:m["name"] for m in meshes},
            generation=hashlib.sha256(canonical(["033",scene,ref["sha256"]])).hexdigest())
    contract = save(PRIVATE/"CONTRACT.md",raw=subprocess.check_output(["git","show",CONTRACT+":docs/M6_SCAN_LOWER_BOUND_033_TASK.md"],cwd=ROOT))
    return save(DEFAULT,dict(schema="033-frozen-archive-inputs-v1",contract=contract,source=artifact(__file__),sources=sources,
        scenes=scenes,primary_scenes=["base027","rail21","assembly28"],thresholds=list(THRESHOLDS),orders=list(ORDERS),
        details=["brief","full"],C="original B runtime; ordinary requested4mm first, then2/1/3mm; logical output reorders already-paid4mm body to final; four full broad phases, no fifth request; low unknown remains independent",
        pre_science_registration_revision=dict(manifest=artifact(PRIVATE/"DRAFT_INPUTS_before_C_revision.json"),
            source=artifact(PRIVATE/"DRAFT_inputs_before_C_revision.py"),
            change="C changed before scientific freeze from redundant fifth max request to four paid widths with4mm first; all raw source and mesh array bytes unchanged"),
        preserved_science01_infrastructure_failure=dict(manifest=artifact(PRIVATE/"INPUTS_science01_failed.json"),
            source=artifact(HERE/"private/drafts/science01/inputs.py"),
            source_freeze=artifact(HERE/"private/drafts/science01/SOURCE_FREEZE.json"),
            result=artifact(HERE/"private/runs/science_01/RESULTS.json"),
            correction="preserve ordered native edge vertices rows from 027 index+vertices dictionaries; world vertices/native triangles/candidate D unchanged"),
        cost="raw source read/hash/decode, normalized arrays, full broad phase each request, decoder, reducer, cache, public reply, preparation and close included",
        source_blender_launches=0,models=0,work=dict(wall_s=time.perf_counter()-began,CPU_s=time.process_time()-cpu)))

def load(path=None, *, verify_files=True):
    doc = json.loads(Path(path or DEFAULT).read_bytes())
    if verify_files:
        for ref in [doc["source"],doc["contract"],*doc["sources"].values()]: verify(ref)
        for s in doc["scenes"].values():
            for key in ("source","original_source","mesh_file"): verify(s[key])
    return doc

def packet(raw, scene, threshold, host_sha, bound_module, sent_resources):
    """Same product affine AABB and lower predicate; full pair loop every visit."""
    meshes = normalize(raw)
    coverage=[]
    for m in meshes:
        v=m["vertices_local"]; lo=[min(p[k] for p in v) for k in range(3)]; hi=[max(p[k] for p in v) for k in range(3)]
        bounds=bound_module._acquisition_bounds(list(product(*zip(lo,hi))),m["matrix_world"],1.)
        coverage.append(dict(object_id=m["object_id"],name=m["name"],bounds_world_m=bounds,
            bounds_status="enclosed" if bounds else "unknown",source_status="supported",source_mode="evaluated_static",reason=None))
    pairs=[]; selected=set(); byid={m["object_id"]:m for m in meshes}
    for a,b in combinations(coverage,2):
        lower=bound_module._acquisition_lower(a["bounds_world_m"],b["bounds_world_m"])
        disposition="excluded_strict_bound" if lower>threshold else "retained"
        ids=[a["object_id"],b["object_id"]]
        pairs.append(dict(object_ids=ids,lower_bound_m=lower,disposition=disposition))
        if disposition=="retained": selected.update(ids)
    generation=scene["generation"]
    full=dict(schema_version="1.0",document_epoch=generation,capture_scope="complete_scene_meshes",
              object_instances={m["object_id"]:m["instance_id"] for m in meshes})
    identity=deepcopy(full);identity["capture_scope"]="surface_scan_candidates"
    identity["object_instances"]={oid:full["object_instances"][oid] for oid in sorted(selected)}
    resources=[]; captured=[]; live=[]
    for oid in sorted(selected):
        m=byid[oid];rid="033resource:"+oid;live.append(rid)
        if rid not in sent_resources:
            # The original host transport uses canonical undirected edge rows.
            # Keep native edge order in mesh exports; adapt only wire metadata.
            wire_edges=[list(edge)for edge in sorted({tuple(sorted(edge))for edge in m["edges"]})]
            resources.append(dict(id=rid,revision=1,vertices_local=m["vertices_local"],faces=m["triangles"],edges=wire_edges))
            sent_resources.add(rid)
        captured.append(dict(object_id=oid,name=m["name"],mark_label="#B%04d"%(len(captured)+1),is_focal_target=False,
            color_rgb=[255,255,255],local_axes=m["local_axes"],pivot_world=m["pivot_world"],
            axes_source="host",axes_confidence="explicit",axes_reason="frozen_archive_schema_adaptation",
            _scene_resource=dict(id=rid,revision=1,matrix=m["matrix_world"],scale=1.)))
    directory_sha=hashlib.sha256(canonical(coverage)).hexdigest()
    capture=dict(unit="m",coordinate_frame="world",source="blender",capture_scope="surface_scan_candidates",
        execution_authority=False,host_identity=identity,revision="blender:"+hashlib.sha256(canonical([generation,directory_sha,sorted(selected)])).hexdigest(),
        capture_state=dict(instance_id=generation,epoch=1,revision=1,selection_key=hashlib.sha256(canonical(["surface_scan",threshold])).hexdigest()),meshes=captured)
    acquisition=dict(protocol="single-read-surface-scan-v1",result_kind="acquisition_only_not_surface_scan_result",threshold_m=threshold,
        scope="independent_static_triangle_meshes_current_evaluated_surfaces",scope_issues=[],coverage=coverage,pairs=pairs,
        bound_method="outward_evaluated_local_box_affine_linf",M3_qualification_performed=False,execution_authority=False,
        binding=dict(host_source_sha256=host_sha,host_identity=full,directory_sha256=directory_sha,frame=1,scale_length=1.,
            coordinate_frame="world",unit="m",same_main_thread_read=True,external_edit_history_proven=False),capture=capture,
        work=dict(directory_objects=len(meshes),broad_pairs=len(pairs),retained_pairs=sum(p["disposition"]=="retained" for p in pairs),
            expanded_objects=len(selected),source_vertices=sum(len(m["vertices_local"])for m in meshes),
            source_faces=sum(len(m["triangles"])for m in meshes),cache_hit=False))
    return dict(schema="human-eye-scene-delta-v1",capture=acquisition,resources=resources,
        live_resources=["033resource:"+m["object_id"] for m in meshes])

class ReplayTransport:
    def __init__(self,host,path,scene,manifest_sha256):
        began=time.perf_counter_ns();raw=Path(path).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==manifest_sha256
        self.doc=json.loads(raw);self.scene=self.doc["scenes"][scene];self.host=host
        self.original=host._request;self.request=self._request;host._request=self.request
        self.records=[];self.sent=set();self.installation=dict(wall_ns=time.perf_counter_ns()-began,scene=scene,manifest_sha256=manifest_sha256)
    def _request(self,command,payload):
        begin=time.perf_counter_ns();cpu=time.process_time_ns()
        assert command=="capture_surface_scan" and time.perf_counter_ns()<payload["deadline_ns"]
        ref=self.scene["source"];raw=Path(ref["path"]).read_bytes();read=time.perf_counter_ns()
        assert len(raw)==ref["bytes"] and hashlib.sha256(raw).hexdigest()==ref["sha256"]
        decoded=json.loads(raw);parsed=time.perf_counter_ns()
        from human_eye_plugin import blender_host
        value=packet(decoded,self.scene,payload["threshold_m"],self.host._readonly_host_source_sha256,blender_host,self.sent)
        prepared=time.perf_counter_ns();assert len(canonical(value))<=payload["max_response_bytes"]
        result=self.host._scene_decoder.apply(value);done=time.perf_counter_ns()
        assert done<payload["deadline_ns"]
        self.records.append(dict(threshold_m=payload["threshold_m"],source=ref,read_ns=read-begin,hash_and_decode_ns=parsed-read,
            arrays_broadphase_packet_ns=prepared-parsed,decoder_budget_ns=done-prepared,total_ns=done-begin,CPU_ns=time.process_time_ns()-cpu,
            full_pair_count=len(value["capture"]["pairs"]),resource_updates=len(value["resources"]),decoder=self.host._scene_decoder.work_totals()))
        return result
    def restore(self):
        assert self.host._request is self.request
        self.host._request=self.original

def install(host,path,scene,manifest_sha256):
    return ReplayTransport(host,path,scene,manifest_sha256)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--verify",action="store_true");a=p.parse_args()
    print(json.dumps(dict(manifest=artifact(DEFAULT),scenes=list(load()["scenes"])) if a.verify else freeze()))
