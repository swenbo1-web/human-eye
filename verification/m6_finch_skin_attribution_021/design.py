"""Freeze native-edge observations and a conventional shoulder-only weight average."""
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_io import PRIVATE,CYCLE,artifact,arrays,checked,fresh,np,read,save_arrays,unit
from scipy.sparse import csr_matrix

POSES = ("neutral", "arms_up", "reach_forward")
SMOOTHING = dict(iterations=3, blend=.5, maximum_influences=4, adjacency="unique native polygon edges of cloth component 1",
    groups="Spine 03-05 and ipsilateral clavicle, upperarm, upperarm_twist_01 and upperarm_twist_02. Preserve all other influences.",
    rim="Read adjacent unchanged cloth weights. Write only within the predetermined support.",
    normalization="Preserve the original mass of allowed channels. Discard smallest allowed values above four total influences; stable native bone order breaks ties.")
SPINES = ("spine_03", "spine_04", "spine_05")


def skin_columns(names, suffix):
    return np.asarray([names.index(name) for name in (*SPINES,
        *(prefix+"_"+suffix for prefix in ("clavicle","upperarm","upperarm_twist_01","upperarm_twist_02")))])


def bounds(mask):
    return np.flatnonzero(mask).astype(np.int64)


def components(path, count):
    data = read(path)
    ids = np.full(count,-1,dtype=np.int64)
    for index, row in enumerate(data):
        values = np.asarray(row,dtype=np.int64)
        if len(values) != len(np.unique(values)) or np.any(ids[values] != -1):
            raise ValueError("invalid_archived_component_partition")
        ids[values] = index
    if np.any(ids < 0):
        raise ValueError("archived_component_partition_incomplete")
    return ids


def selection(source, component, faces, edges):
    _, y, z = source.T
    ay = np.abs(y)
    outer = component == 1
    inner = np.isin(component,[2,3])
    in_range = lambda x, lo, hi: (x > lo) & (x < hi)
    masks = dict(shoulder_top=outer & (z > .74) & (ay > .065),
        sleeve_root=outer & in_range(z,.67,.815) & in_range(ay,.075,.145),
        underarm=outer & in_range(z,.62,.75) & (ay > .055),
        neighbor_outer=outer & in_range(z,.59,.845) & in_range(ay,.04,.155),
        inner_sleeve=inner & (z > .60),
        collar=((outer & (ay <= .065) & (z > .755)) | ((component==7) & (z>.775))))
    support = outer & in_range(z,.64,.825) & in_range(ay,.055,.145)
    # Assign each observation triangle to one class. At least one vertex must touch
    # its pre-registered band; requiring the full component keeps triangle identity.
    cloth_component = outer[faces].all(axis=1)
    collar_rows = (masks["collar"][faces].any(axis=1)
                  & (cloth_component | (component[faces]==7).all(axis=1)))
    sleeve_rows = cloth_component & masks["neighbor_outer"][faces].any(axis=1) & ~collar_rows
    inner_rows = inner[faces].all(axis=1) & masks["inner_sleeve"][faces].any(axis=1)
    regions = {name:bounds(mask[edges].all(axis=1)).tolist() for name,mask in masks.items()}
    return support,masks,regions,dict(outer_sleeve=bounds(sleeve_rows).tolist(),
        inner_sleeve=bounds(inner_rows).tolist(),collar=bounds(collar_rows).tolist())


def camera_specs(p):
    matrix = np.asarray(p["matrix_world"])
    r,a = matrix[:3,:3], matrix[:3,3]
    target = r @ np.asarray([0.,0.,145.]) + a
    scale = 100.*np.linalg.norm(r[:,0])
    up = unit(r @ [0.,0.,1.])
    return [dict(name=name,target=target.tolist(),back=unit(r @ viewing).tolist(),up=up.tolist(),
                 scale=scale,resolution=[700,700],distance=5.*scale)
            for name,viewing in (("front",[0.,-1.,0.]),("angled",[.60,-1.,.14]))]


def prepare(snapshot_dir):
    t=time.perf_counter()
    binding = read(PRIVATE/"BINDING.json")
    ar = binding["archives"]
    snapshot = snapshot_dir/"native.npz"
    src,hist,first,native = (arrays(path) for path in (checked(ar["binding_data"]),
        checked(ar["shoulder_baseline"]),checked(ar["candidate_data"]),snapshot))
    v = native["vertices_local"]
    old,new = (o["weights"].astype(np.float32) for o in (src,hist))
    ids = native["source_ids"]
    edges = native["edges"]
    faces = native["faces"]
    requirements = dict(
        rows_and_bones=old.shape==new.shape==(28318,88) and np.array_equal(ids,np.arange(28318)),
        same_undeformed_geometry=all(np.array_equal(v,item.astype(v.dtype)) for item in
                                     (src["rest"],hist["verts"],first["rest"])),
        same_historical_edge_and_loop_triangles=np.array_equal(edges,hist["edges"]) and np.array_equal(faces,hist["tris"]),
        same_bone_names_and_rest=np.array_equal(src["names"],hist["names"])
            and np.array_equal(native["names"],hist["names"]) and np.array_equal(native["bone_rest"],hist["bone_rest"]),
        exact_historical_f32_driver=np.array_equal(new,first["weights"].astype(np.float32))
            and np.array_equal(native["weights"].astype(np.float32),new),
        source_coordinates_same=np.array_equal(src["source"],hist["source"]),
        two_archive_weight_sources_finite=bool(np.isfinite(old).all() and np.isfinite(new).all()),
        active_rows_known=int(np.any(old!=new,axis=1).sum())==2444)
    if not all(requirements.values()):
        fresh(PRIVATE/"ARCHIVE_IDENTITY_FAILURE.json",requirements)
        raise ValueError("archive_to_native_source_mapping_unresolved")
    component = components(checked(ar["components"]),len(v))
    support,masks,regions,groups = selection(src["source"],component,faces,edges)
    if not all(len(row) for row in (*regions.values(),*groups.values())) or not support.any():
        raise ValueError("unformed_pre_registered_local_domains")
    region_artifact = save_arrays(PRIVATE/"REGIONS.npz",source=src["source"],component_ids=component,
        allowed_weights=support,**{f"mask_{name}":mask for name,mask in masks.items()})
    domains=[[x,y] for i,x in enumerate(groups) for y in list(groups)[i:]]
    items=dict(edges=edges.tolist(),regions={k:dict(edge_rows=q) for k,q in regions.items()},
        intersection_groups=groups,intersection_domains=domains,
        domains_description="Outer cloth, internal sleeves and collar. Frozen native triangle IDs, including cross-group and nonadjacent self tests.")
    roi_plan = fresh(PRIVATE/"EVALUATION_REGISTRATION.json",items)
    poses = read(checked(ar["poses"]))
    plan = fresh(PRIVATE/"PLAN.json",dict(cycle_id=CYCLE,baseline_snapshot=artifact(snapshot),
        baseline_signature=artifact(snapshot_dir/"native_identity.json"),archive_binding=artifact(PRIVATE/"BINDING.json"),
        actual_source_identity_checks=requirements,regions=region_artifact,evaluation_registration=roi_plan,
        anatomical_masks_source=artifact(Path(__file__)),support_description="cloth comp 1; .64<source z<.825; .055<abs(source y)<.145",
        region_denominators={name:len(row) for name,row in regions.items()},
        intersection_groups={name:len(row) for name,row in groups.items()},
        poses={name:poses[name] for name in POSES},pose_source=ar["pose_source"],views=camera_specs(native),
        smoothing=SMOOTHING,weight_conditions=dict(original=dict(ar["binding_data"],key="weights"),
          historical=dict(ar["shoulder_baseline"],key="weights"),smooth="private/smooth.npz"),
        eligibility="Improvement on the main pose must be independently visible and compatible with neutral, reach, compression and exact contact checks. An extended historical support cannot be attributed to the local ROI.",
        registration_wall_s=time.perf_counter()-t))
    return plan


def smooth(original, names, signs, component, edges, support):
    vcount=len(original)
    seams=edges[(component[edges]==1).all(axis=1)]
    a,b=seams.T
    graph=csr_matrix((np.ones(2*len(a)),(np.r_[a,b],np.r_[b,a])),shape=(vcount,vcount))
    degree=np.asarray(graph.sum(axis=1)).ravel()
    active=np.flatnonzero(support & (degree>0))
    groups={sign:skin_columns(names,side) for sign,side in ((True,"l"),(False,"r"))}
    base=original.astype(np.float64)
    population=base.copy()
    for _ in range(SMOOTHING["iterations"]):
        previous=population.copy()
        averages=(graph @ previous)[active]/degree[active,None]
        for i,vi in enumerate(active):
            columns=groups[bool(signs[vi])]
            permitted=base[vi,columns]
            mass=float(permitted.sum())
            if mass<=0:
                continue
            allowed=SMOOTHING["maximum_influences"]-(np.count_nonzero(base[vi])-np.count_nonzero(permitted))
            values=.5*previous[vi,columns]+.5*averages[i,columns]
            chosen=np.argsort(-values,kind="stable")[:allowed]
            step=np.zeros_like(values)
            step[chosen]=values[chosen]*(mass/values[chosen].sum())
            population[vi,columns]=step
    return population.astype(np.float32)


def make_smooth():
    begin=time.perf_counter()
    plan=read(PRIVATE/"PLAN.json")
    archived=read(PRIVATE/"BINDING.json")["archives"]
    src=arrays(checked(archived["binding_data"]))
    roi=arrays(checked(plan["regions"]))
    native=arrays(checked(plan["baseline_snapshot"]))
    base=src["weights"].astype(np.float32)
    weights=smooth(base,src["names"].tolist(),src["source"][:,1]>0,roi["component_ids"],
                   native["edges"],roi["allowed_weights"])
    active=np.any(weights!=base,axis=1)
    if np.any(active & ~roi["allowed_weights"]) or not active.any():
        raise ValueError("plain_local_smooth_broke_the_frozen_support")
    output=save_arrays(PRIVATE/"smooth.npz",weights=weights)
    receipt=fresh(PRIVATE/"SMOOTH.json",dict(weights=dict(output,key="weights"),
        actual_weight_rows_changed=int(active.sum()),same_row_weight_sum_max_abs=float(np.abs(
        weights.astype(np.float64).sum(1)-base.astype(np.float64).sum(1)).max()),
        plan=artifact(PRIVATE/"PLAN.json"),wall_s=time.perf_counter()-begin))
    return receipt
