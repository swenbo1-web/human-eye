"""Measure frozen expression fitting with current-only inputs and no healthy truth."""
from argparse import ArgumentParser
from hashlib import file_digest
from importlib.util import module_from_spec,spec_from_file_location
import json
from pathlib import Path
from time import perf_counter_ns
import tracemalloc
from zipfile import ZipFile

import numpy as np


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073")
SOURCE = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face/SOURCE.json")
DEV = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/operator_geometry/native/CURRENT_ONLY.npz")
spec = spec_from_file_location("fit_expression_073",REPO/"human_eye_plugin/local_refine_expression_fit.py")
fit = module_from_spec(spec)
spec.loader.exec_module(fit)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    p = Path(path).resolve(strict=True)
    with p.open("rb") as stream:
        digest = file_digest(stream,"sha256").hexdigest()
    return {"path":str(p),"sha256":digest,"bytes":p.stat().st_size}


def checked(record):
    if pin(record["path"]) != record:
        raise ValueError("Fixed approved input bytes changed")
    return Path(record["path"])


def current_ray_anchor(points,faces,origin,frame):
    local = (points-origin)@frame
    triangles = local[faces]
    selected = triangles[(triangles[:,:,:2].min(axis=1)<=0).all(axis=1) & (triangles[:,:,:2].max(axis=1)>=0).all(axis=1)]
    left,right,mid = selected[:,0],selected[:,1],selected[:,2]
    det = (right[:,0]-left[:,0])*(mid[:,1]-left[:,1])-(mid[:,0]-left[:,0])*(right[:,1]-left[:,1])
    nonzero = np.abs(det)>1e-10
    v,w = np.zeros(len(det)),np.zeros(len(det))
    v[nonzero] = (left[nonzero,1]*(mid[nonzero,0]-left[nonzero,0])-left[nonzero,0]*(mid[nonzero,1]-left[nonzero,1]))/det[nonzero]
    w[nonzero] = (left[nonzero,0]*(right[nonzero,1]-left[nonzero,1])-left[nonzero,1]*(right[nonzero,0]-left[nonzero,0]))/det[nonzero]
    hit = (v>=-1e-7)&(w>=-1e-7)&(v+w<=1.+1e-7)&nonzero
    if not hit.any():
        raise ValueError("Registered current ray missed the actual geometry")
    z = (left[:,2]*(1-v-w)+right[:,2]*v+mid[:,2]*w)[hit].max()
    return origin+z*frame[:,2]


def author_members():
    source = checked(read(SOURCE)["archive"])
    poses = []
    with ZipFile(source) as archive:
        names = sorted(name for name in archive.namelist()
                       if name.startswith("face-poses/face-0") and name.endswith(".obj"))
        if len(names)!=9:
            raise ValueError("Author development archive changed")
        for name in names:
            points,faces = [],[]
            with archive.open(name) as stream:
                for line in stream:
                    values = line.split()
                    if values[:1]==[b"v"]:
                        points.append([float(item) for item in values[1:4]])
                    elif values[:1]==[b"f"]:
                        faces.append([int(item.split(b"/")[0])-1 for item in values[1:]])
            poses.append({"name":name,"points_mm":np.asarray(points)*10.,"triangles":np.asarray(faces)})
    return poses


def pose_input(scope_file,native_file,manifests):
    scope,manifest = read(scope_file),read(manifests)
    begin = perf_counter_ns()
    names,poses = [],[]
    for record in manifest["references"]:
        name = record["member"]
        if name=="face-poses/face-08-smile.obj" or record["world_units"]!="mm":
            raise ValueError("Held expression or wrong units in fitting inputs")
        with np.load(checked(record["file"]),allow_pickle=False) as packet:
            names.append(name)
            poses.append({"name":name,"points_mm":packet["world_mm"],"triangles":packet["faces"]})
    load_ns = perf_counter_ns()-begin
    with np.load(native_file,allow_pickle=False) as source:
        points = source["world_mm"]
        faces = source["faces"]
    permitted,support = np.zeros(len(points),dtype=bool),np.zeros(len(points),dtype=bool)
    permitted[scope["editable"]] = True
    support[scope["support"]] = True
    basis = np.asarray(scope["frame"],dtype=np.float64)
    projected = np.asarray(scope["anchor_mm"],dtype=np.float64)
    projected -= (projected@basis[:,2])*basis[:,2]
    anchor = current_ray_anchor(points,faces,projected,basis)
    options = dict(aperture_mm=scope["aperture_mm"],ring_mm=scope["ring_mm"],
                   amount_mm=scope["amount_mm"],peak_mm=scope["peak_mm"])
    return (points,faces,anchor,basis,permitted,support,poses),options,load_ns


def development():
    begin = perf_counter_ns()
    poses = author_members()
    load_ns = perf_counter_ns()-begin
    with np.load(DEV,allow_pickle=False) as data:
        points,faces = data["world"]*1000.,data["faces"]
        anchor = data["nominated_weights"] @ points[faces[int(data["nominated_triangle"])]]
        items = (points,faces,anchor,data["frame_axis"],data["aperture"]&~data["keepout"],data["ring"],poses)
    options = dict(aperture_mm=4.75,ring_mm=(5.5,8.5),amount_mm=9.,peak_mm=.50)
    return items,options,load_ns


def synthetic(*,healthy):
    step = np.linspace(-8.,8.,33)
    x,y = np.meshgrid(step,step)
    planar_truth = .013*x*x+.008*y*y+.004*x*y
    faces = []
    for row in range(len(step)-1):
        for col in range(len(step)-1):
            first = row*len(step)+col
            b,c,d = first+1,first+len(step),first+len(step)+1
            faces.extend(((first,b,c),(b,d,c)))
    faces = np.asarray(faces,dtype=np.int32)
    r = np.hypot(x,y)
    dent = .95*np.square(np.maximum(0.,1.-(r/3.15)**2)) if not healthy else np.zeros_like(x)
    points = np.stack((x,y,planar_truth-dent),axis=-1).reshape(-1,3)
    poses = [{"name":f"synthetic_pose_{i}","points_mm":np.stack((x,y,planar_truth +
              .0005*i*x*x + .0006*(i*i-4.)*y*y),axis=-1).reshape(-1,3),"triangles":faces}
             for i in (-3,-2,-1,0,1,2,3)]
    center = current_ray_anchor(points,faces,np.zeros(3),np.eye(3))
    items = (points,faces,center,np.eye(3),(r<=4.4).ravel(),(r>=5.).ravel(),poses)
    options = dict(aperture_mm=4.4,ring_mm=(5.10,7.9),amount_mm=3.,peak_mm=.5)
    return items,options,0


def summary(output):
    methods = {}
    for key in ("A_mm","B_mm","single_mm"):
        values = output[key]
        methods[key] = None if values is None else {"sum_abs_mm":float(np.abs(values).sum()),
                  "peak_abs_mm":float(np.abs(values).max()),"positive_points":int((values>.015).sum())}
    return {"status":output["status"],"reason":output["reason"],"methods":methods,"details":output["meta"]}


def detached_controls(items,options):
    points,triangles,center,basis,editable,support,poses = items
    absent = fit.expression_repair(*items[:-1],[],**options)
    bad = []
    # Same vertex count and units, with a single flipped directed face on the assumed support.
    alternate = triangles.copy()
    radial = np.linalg.norm(((points-center)@basis)[:,:2],axis=1)
    near = (editable&(radial<options["aperture_mm"])) | (
        support&(radial>=options["ring_mm"][0])&(radial<=options["ring_mm"][1]))
    face = np.flatnonzero(near[triangles].any(axis=1))[0]
    alternate[face] = alternate[face,[0,2,1]]
    for ref in poses:
        bad.append({**ref,"triangles":alternate})
    wrong = fit.expression_repair(*items[:-1],bad,**options)
    statements = {"missing_reference":summary(absent),"directed_identity_mismatch":summary(wrong)}
    if absent["B_mm"] is not None or wrong["B_mm"] is not None or not np.array_equal(absent["A_mm"],wrong["A_mm"]):
        raise AssertionError("Unqualified expression enabled a reference or changed geometric fallback")
    return statements


def run(out,items,options,load_ns,ins):
    out.mkdir(parents=True,exist_ok=False)
    actual = fit.expression_repair(*items,**options)
    tracemalloc.start()
    tracked = fit.expression_repair(*items,**options)
    _,allocation_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    for name in ("A_mm","B_mm","single_mm"):
        if not np.array_equal(actual[name],tracked[name]):
            raise AssertionError("Allocation trace changed the output")
    fields = {name:actual[name] for name in ("A_mm","B_mm","single_mm") if actual[name] is not None}
    if "B_mm" in fields and abs(fields["A_mm"].sum()-fields["B_mm"].sum())>1e-7:
        raise AssertionError("Numerical comparison did not match integrated amount")
    np.savez_compressed(out/"CURRENT_ONLY_FIELDS.npz",**fields,native_faces=items[1],anchor_mm=items[2],basis=items[3])
    record = {"input_receipts":ins,"transport_load_ns":load_ns,"traced_fit_peak_bytes":allocation_peak,
              "result":summary(actual),"detached_controls":detached_controls(items,options),
              "frozen_proposals":pin(out/"CURRENT_ONLY_FIELDS.npz")}
    with (out/"FIT.json").open("x",encoding="utf8") as stream:
        json.dump(record,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
    print(json.dumps({"status":actual["status"],"reason":actual["reason"],"out":str(out)},ensure_ascii=False))


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--public",type=Path)
    cli.add_argument("--native",type=Path)
    cli.add_argument("--synthetic",choices=("dent","healthy"))
    args = cli.parse_args()
    if args.public:
        scope,manifest = args.public/"EDIT_SCOPE.json",args.public/"REFERENCES.json"
        items,options,loaded = pose_input(scope,args.native,manifest)
        pins = [pin(path) for path in (scope,manifest,args.native)]
    elif args.synthetic:
        items,options,loaded = synthetic(healthy=args.synthetic=="healthy")
        pins = [pin(__file__)]
    else:
        items,options,loaded = development()
        pins = [pin(DEV),pin(SOURCE)]
    run(ROOT/"fit"/args.generation,items,options,loaded,pins)
