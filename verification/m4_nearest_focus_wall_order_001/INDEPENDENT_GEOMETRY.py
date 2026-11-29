"""Verify storage equivalence and solve sight lines from the frozen world geometry."""
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE.parents[2]
INPUT = HERE / "holdout_inputs"
INDEX = "89488a4f49e7705707e76673014bbcc14d91fa366b1d00b0563da1e4497643db"
def digest(data):
    return sha256(data).hexdigest()
def dump(path, obj):
    with path.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(obj,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
def load_module(path, expected):
    assert digest(path.read_bytes()) == expected
    spec = importlib.util.spec_from_file_location("frozen_oracle",path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
def oriented_key(vertices, triangle):
    points = tuple(tuple(vertices[k]) for k in triangle)
    return min(points[shift:]+points[:shift] for shift in range(3))
def representation(scene):
    meshes = {}
    for mesh in scene["capture"]["meshes"]:
        keys = [oriented_key(mesh["vertices"],f) for f in mesh["faces"]]
        assert len(keys)==len(set(keys))
        meshes[mesh["object_id"]] = sorted(keys)
    display=scene["capture"]["display_snapshot"]["objects"]
    return [meshes, sorted((d["host_id"],d["visible_get"]) for d in display)]
def run():
    index=(INPUT/"INDEX.json").read_bytes()
    assert digest(index)==INDEX
    pins=json.loads(index)
    second=HERE.parent/"independent_reconstruction"
    assert {p.name:p.read_bytes() for p in second.iterdir()} == {p.name:p.read_bytes() for p in INPUT.iterdir()}
    source=RUNS/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001/review/admin/INDEPENDENT_ORACLE.py"
    oracle=load_module(source,"4e5579207bcc892a5dea83cdd3b25fd7954746346e94b81099d6922ec449a2d4")
    kernel=oracle.load_kernel(RUNS/"M4-NEAREST-FOCUS-OBLIQUE-CHANNEL-001/public/INDEPENDENT_WALL_PROBE.py")
    groups={}
    reports={}
    for name, pin in pins.items():
        body=(INPUT/(name+".json")).read_bytes()
        assert digest(body)==pin["sha256"]
        scene=json.loads(body)
        form=representation(scene)
        sig=digest(json.dumps(form,sort_keys=True,separators=(",",":")).encode())
        group=groups.setdefault(pin["shape"],{"world_oriented_meshes_and_display_sha256":sig,"encodings":[]})
        assert sig==group["world_oriented_meshes_and_display_sha256"]
        group["encodings"].append(name)
        reports[name]=oracle.check_one(kernel,scene,pin)
        print(name,pin["open"],reports[name]["best_diagnostic"],flush=True)
    assert len(groups)==len(set(v["world_oriented_meshes_and_display_sha256"] for v in groups.values()))==5
    dump(HERE/"FACE_EQUIVALENCE.json",groups)
    dump(HERE/"ORDER_TRUTH.json",reports)
if __name__=="__main__":
    run()
