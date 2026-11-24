"""Static archived packet/schema/native-array checks; zero solver calls."""
from importlib import import_module
import importlib.util
import json
from pathlib import Path
import sys
import time
from types import ModuleType

HERE=Path(__file__).resolve().parent

def main():
    spec=importlib.util.spec_from_file_location("_packet033_inputs",HERE/"inputs.py")
    inputs=importlib.util.module_from_spec(spec);spec.loader.exec_module(inputs)
    doc=inputs.load();started=time.perf_counter();cpu=time.process_time()
    original=HERE.parent/"m6_bounded_surface_scan_027/private/runtime/A/repo/human_eye_plugin"
    sys.path.insert(0,str(original.parent))
    sys.path.append(str(Path(sys.base_prefix)/"Lib/site-packages"))
    package=ModuleType("_schema033_A");package.__path__=[str(original)];sys.modules[package.__name__]=package
    host=import_module(package.__name__+".blender_host")
    decoder=import_module(package.__name__+".scene_residency")
    scan=import_module(package.__name__+".surface_scan")
    router=import_module(package.__name__+".auto_router")
    host_sha=inputs.artifact(host.__file__)["sha256"]
    identity=dict(source_files=[dict(path="human_eye_plugin/blender_host.py",sha256=host_sha)])
    rows=[]
    for scene,specification in doc["scenes"].items():
        raw=json.loads(Path(specification["source"]["path"]).read_bytes())
        normalized={m["object_id"]:m for m in inputs.normalize(raw)}
        for order in (inputs.THRESHOLDS,(.004,.002,.001,.003)):
            receiver=decoder.SceneDeltaDecoder();sent=set()
            for tau in order:
                packet=inputs.packet(raw,specification,tau,host_sha,host,sent)
                value=receiver.apply(packet)
                directory,pairs,selected,*_=scan._packet(value,lambda stage:None,identity)
                router._validated_scene(value["capture"],_surface_scan_capture=True,_annotate_scene=False)
                assert len(pairs)==specification["total_pairs"]
                assert set(m["object_id"]for m in value["capture"]["meshes"])==selected
                for mesh in value["capture"]["meshes"]:
                    expected=normalized[mesh["object_id"]]
                    assert inputs.canonical(mesh["vertices"])==inputs.canonical(expected["vertices_world_m"])
                    assert mesh["faces"]==expected["triangles"]
                dependency=receiver.surface_scan_dependencies(value)
                assert dependency is not None and dependency.matches_capture(value)
                rows.append(dict(scene=scene,order=list(order),threshold_m=tau,pairs=len(pairs),
                    retained_pairs=sum(p["disposition"]=="retained"for p in pairs),source_arrays_equal=True,private_dependency_valid=True))
    result=dict(status="pass",kind="static_packet_and_exact_source_array_validation_not_performance",
        input_manifest=inputs.artifact(inputs.DEFAULT),source=inputs.artifact(__file__),
        bound_helper=inputs.artifact(host.__file__),decoder_source=inputs.artifact(decoder.__file__),
        reducer_validator_source=inputs.artifact(scan.__file__),full_geometry_validator=inputs.artifact(router.__file__),
        rows=rows,solver_calls=0,Blender=0,
        wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    legacy_spec=importlib.util.spec_from_file_location("_edge033_027",HERE.parent/"m6_bounded_surface_scan_027/inputs.py")
    legacy=importlib.util.module_from_spec(legacy_spec);legacy_spec.loader.exec_module(legacy)
    old=legacy.load();edge_checks=[];resource={}
    for scene,frame in (("base027","BASE"),("edit027","EDIT")):
        packet=legacy._decode_wire(Path(old["frames"][frame]["wire_response"]["path"]).read_bytes())
        expanded=legacy._expand_for_binding(packet,resource)
        archived={m["object_id"]:m for m in expanded["capture"]["meshes"]}
        resource_edges={m["object_id"]:resource[m["_scene_resource"]["id"]]["edges"] for m in packet["capture"]["capture"]["meshes"]}
        normalized=inputs.normalize(json.loads(Path(doc["scenes"][scene]["source"]["path"]).read_bytes()))
        for mesh in normalized:
            canonical_native=[list(edge)for edge in sorted({tuple(sorted(edge))for edge in mesh["edges"]})]
            assert inputs.canonical(canonical_native)==inputs.canonical(resource_edges[mesh["object_id"]])
            assert inputs.canonical(mesh["vertices_world_m"])==inputs.canonical(archived[mesh["object_id"]]["vertices"])
            assert mesh["triangles"]==archived[mesh["object_id"]]["faces"]
        edge_checks.append(dict(scene=scene,objects=len(normalized),canonical_transport_edges_JSON_byte_equal_archived_wire=True,
            native_edge_order_preserved_in_mesh_export=True))
    result["original027_wire_edge_equivalence"]=edge_checks
    result["wall_s"],result["CPU_s"]=time.perf_counter()-started,time.process_time()-cpu
    print(json.dumps(inputs.save(HERE/"private/PACKET_PREFLIGHT.json",result)))

if __name__=="__main__":main()
