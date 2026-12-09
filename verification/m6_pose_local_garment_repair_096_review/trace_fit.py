"""Re-evaluate the sealed request, then isolate changes to reference times and cloth neighbours without writing a trial."""
from bisect import bisect_left
from collections import defaultdict
from contextlib import contextmanager
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import zipfile

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent/"m6_posed_garment_contact_095_review"))
from cold import evaluated, digest
from geometry import contacts

PIN = "2529a3fc965929a86fe240ad04993ade6394f617"
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096")
PUB = RUN/"fixture/release_001/PUBLIC.json"


def read(path):
    return json.loads(Path(path).read_bytes())


def units(v):
    return dict(minimum=float(min(v)), maximum=float(max(v))) if v else None


def project_barycentric(p, triangle):
    a,b,c=triangle
    u,v=np.linalg.lstsq(np.stack([b-a,c-a],axis=1),p-a,rcond=None)[0]
    return np.array([1-u-v,u,v])


def transport(fit, sample, references, vertex, anchors):
    if len(anchors) < 3:
        return None, "fewer_than_three_distinct_anchors"
    try:
        return [fit._transported_delta(sample, ref, vertex, anchors, 1000.) for ref in references], None
    except ValueError as exc:
        return None, str(exc)


def cases(samples, roles, writable, fit):
    crossing = [s for s in samples if s["inspection"]["crossing_pairs"]]
    clear = [s for s in samples if fit._verified_clear(s)]
    clear_frames = [s["frame"] for s in clear]
    all_corners = set()
    planes = {}
    adjacency=defaultdict(set)
    tri = samples[0]["meshes"]["sleeve"]["triangles"]
    for a,b,c in tri[roles["sleeve"]]:
        adjacency[a].update((b,c))
        adjacency[b].update((a,c))
        adjacency[c].update((a,b))
    for tag in ("adjacent_clear","window_ends"):
        rows=[]
        for s in crossing:
            j=bisect_left(clear_frames,s["frame"])
            refs=(clear[j-1],clear[j]) if tag=="adjacent_clear" else (clear[0],clear[-1])
            for w in s["inspection"]["witnesses"]:
                if w["relation"]=="transverse_crossing":
                    all_corners.update(w["sleeve"]["vertices"])
                    try:
                        plane=fit._pair_plane(s,refs,w,1000.)
                    except ValueError as exc:
                        rows.append((s,refs,w,None,str(exc)))
                    else:
                        rows.append((s,refs,w,plane,None))
        planes[tag]=rows
    common,=set(writable)&all_corners
    vertex=int(common)
    first=sorted(adjacency[vertex]-{vertex})
    second=fit._anchors(adjacency,vertex,all_corners)
    audit={}
    for tag,rows in planes.items():
        run=[]
        for s,refs,w,p,error in rows:
            if vertex not in w["sleeve"]["vertices"]:
                continue
            corners=w["sleeve"]["vertices"]
            arm=w["arm"]["vertices"]
            projected=[]
            witness_sign=[]
            vertex_sign=[]
            for ref in refs:
                ref_face=fit._world(ref,"arm",arm,1000.)
                ref_sleeve=fit._world(ref,"sleeve",corners,1000.)
                reference=np.array(w["sleeve"]["barycentric"])@ref_sleeve
                projected.append(float(project_barycentric(reference,ref_face).min()))
                n=fit._normal(ref_face)
                witness_sign.append(float((reference-ref_face[0])@n))
                vertex_sign.append(float((ref_sleeve[corners.index(vertex)]-ref_face[0])@n))
            record=dict(frame=s["frame"], sleeve=w["sleeve"]["polygon"], arm=w["arm"]["polygon"],
                        refs=[r["frame"] for r in refs], minimum_reference_barycentric=projected,
                        witness_reference_plane_coords_mm=witness_sign, vertex_reference_plane_coords_mm=vertex_sign,
                        plane_refusal=error)
            if p is not None:
                distance=float(p.signed_mm[corners.index(vertex)])
                record.update(signed_licensed_vertex_mm=distance, old_adverse_test=distance < -.005)
                for name,anchors in (("original_ring",second),("incident_ring",first)):
                    fitted,reason=transport(fit,s,refs,vertex,anchors)
                    if fitted is None:
                        record[name]=dict(anchor_count=len(anchors),refusal=reason,both_gains_above_error=False)
                        continue
                    gain=[float(change@p.outward) for change,_ in fitted]
                    bounds=[float(max(.005,3.*residual)) for _,residual in fitted]
                    record[name]=dict(projected_gain_mm=gain, max_fit_error_mm=bounds,
                                      both_gains_above_error=all(x>y for x,y in zip(gain,bounds)))
            run.append(record)
        audit[tag]=dict(plane_count=len(run),refused_planes=sum(r["plane_refusal"] is not None for r in run),
                        adverse_count=sum(r.get("old_adverse_test",False) for r in run),
                        supported_adverse_count=sum(r.get("old_adverse_test",False) and r["original_ring"]["both_gains_above_error"] for r in run),
                        mid_examples=[r for r in run if r["frame"]==49.5],
                        licensed_vertex_signed_range_mm=units([r["signed_licensed_vertex_mm"] for r in run if not r["plane_refusal"]]),
                        negative_reference_barycentric=sum(min(r["minimum_reference_barycentric"])<0 for r in run))

    middle=next(s for s in crossing if s["frame"]==49.5)
    geometry=middle["meshes"]["sleeve"]
    trans=geometry["matrix"]
    xyz=geometry["points"]@trans[:3,:3].T+trans[:3,3]
    bracket=bisect_left(clear_frames,49.5)
    ref_trials=[]
    for label,refs in (("adjacent_clear",(clear[bracket-1],clear[bracket])),("window_ends",(clear[0],clear[-1]))):
        for ring,anchors in (("original_ring",second),("incident_ring",first)):
            estimates,reason=transport(fit,middle,refs,vertex,anchors)
            if estimates is None:
                ref_trials.append(dict(reference=label,ring=ring,anchor_count=len(anchors),refusal=reason))
                continue
            delta=np.mean([e[0] for e in estimates],axis=0)
            norm=np.linalg.norm(delta)
            options=[]
            for dose in (0.,.25,.5,.75,1.):
                move=min(dose*norm,4.)
                new=xyz.copy()
                if norm:
                    new[vertex]+=delta*(move/norm)*.001
                cuts,gap=contacts(new,tri,roles["sleeve"],roles["arm"])
                options.append(dict(fraction=dose,actual_mm=move,gap_mm=gap,crossings=len(cuts)))
            ref_trials.append(dict(reference=label,ring=ring,anchor_count=len(anchors),frames=[r["frame"] for r in refs],
                                   disagreement_mm=float(np.linalg.norm(estimates[0][0]-estimates[1][0])),
                                   fitted_lengths_mm=[float(np.linalg.norm(e[0])) for e in estimates],
                                   mean_direction_norm_mm=float(norm),residual_rms_mm=[e[1] for e in estimates], tests=options))
    return dict(licensed_crossing_vertex=vertex, all_crossed_corners=len(all_corners), incident_neighbours=list(map(int,first)),
                original_eligible_neighbours=list(map(int,second)), plane_and_gain=audit, finite_surface_tests=ref_trials)


def frozen_samples():
    spec=read(PUB)["cases"]["midpose"]
    path=Path(spec["blend"]["path"])
    assert digest(path)==spec["blend"]["sha256"]
    bpy.ops.wm.open_mainfile(filepath=str(path))
    from human_eye_plugin import posed_garment_contact_native as native
    from human_eye_plugin import posed_garment_repair_solve as fit
    from human_eye_plugin.posed_garment_repair_skin import world_maps
    scene,objects,rig=native._parts(spec)
    registration=native._registration(spec)
    roles={role:table["rows"].tolist() for role,table in registration.items()}
    assert digest(spec["edit_scope"]["path"])==spec["edit_scope"]["sha256"]
    writable=set(read(spec["edit_scope"]["path"])["sleeve_interior_vertices"])
    original_packet=read(RUN/"engineering/b_trial_001/midpose/TRIAL_PREVIEW.json")["value"]
    rows=[]
    topology={}
    for original in original_packet["baseline_samples"]:
        f=original["frame"]
        scene.frame_set(int(f),subframe=f-int(f))
        bpy.context.view_layer.update()
        meshes,stamp,frame=native._pose(objects,registration)
        assert stamp==original["pose_sha256"] and frame==f
        obj=meshes["sleeve"]
        for name in ("triangles","loops","polygons"):
            cached=topology.setdefault(name,obj[name])
            assert np.array_equal(cached,obj[name])
            obj[name]=cached
        inspection=native.inspect_pose(meshes,roles,spec["units_m"],lambda _stage:None)
        assert all(inspection[k]==original[k] for k in ("crossing_pairs","boundary_touch_pairs","coplanar_overlap_pairs","clearance"))
        row=dict(frame=f,inspection=inspection,meshes=meshes)
        if inspection["crossing_pairs"]:
            picked={v for w in inspection["witnesses"] if w["relation"]=="transverse_crossing" for v in w["sleeve"]["vertices"]}
            row["evaluated_world_from_native"]=world_maps(objects["sleeve"],rig,picked&writable)
        rows.append(row)
    replay=fit.solve(rows, roles["sleeve"], writable, spec["units_m"])
    assert replay==original_packet["proposal"]
    return spec, scene, objects, roles, writable, rows, replay


def run():
    from human_eye_plugin import posed_garment_repair_solve as fit
    spec, _, _, roles, writable, rows, replay=frozen_samples()
    result=cases(rows,roles,writable,fit)
    for tag in ("near","reverse_near"):
        source=read(PUB)["cases"][tag]
        assert digest(source["blend"]["path"])==source["blend"]["sha256"]
        bpy.ops.wm.open_mainfile(filepath=source["blend"]["path"])
        scene=bpy.context.scene
        xyz,tris=evaluated(scene,scene.objects[source["object_name"]],source["initial_frame"])
        cuts,gap=contacts(xyz,tris,roles["sleeve"],roles["arm"])
        result[tag]=dict(frame=source["initial_frame"], independent_gap_mm=gap, crossings=len(cuts))
        assert not cuts and 0 < gap < 1
    result.update(product=PIN,source_sha256=digest(spec["blend"]["path"]),replayed_native_poses=len(rows),
                  replayed_crossing_samples=sum(bool(s["inspection"]["crossing_pairs"]) for s in rows),
                  original_replay=replay,licensed_vertices=len(writable),scope="Read-only native replay and counterfactual finite-triangle calculations; no trial written.")
    return result


@contextmanager
def frozen_plugin():
    raw=subprocess.check_output(["git","-C",str(HERE.parent.parent),"archive","--format=zip",PIN,"human_eye_plugin"])
    with tempfile.TemporaryDirectory(prefix="m6-096-source-") as folder:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            archive.extractall(folder)
        package=types.ModuleType("human_eye_plugin")
        package.__path__=[str(Path(folder)/"human_eye_plugin")]
        sys.modules[package.__name__]=package
        yield


if __name__=="__main__":
    with frozen_plugin():
        observed=run()
    (HERE/"FIT.json").write_text(json.dumps(observed,indent=2)+"\n", encoding="utf-8",newline="\n")
