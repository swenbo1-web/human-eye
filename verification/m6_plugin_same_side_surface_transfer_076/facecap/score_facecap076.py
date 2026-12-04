"""Freeze native depth comparisons before reading the withheld posed head."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from shutil import copyfile
from time import perf_counter_ns

import numpy as np

from driver_facecap076 import REPO,ROOT,need,pin,put,read

DATASET="build_001"
METHODS=("keep","direct_neutral","same_side_transport")
AFFECTED=("damaged","foreground")
CONTROLS=("healthy","different_light")
REPEAT_MM=.021


def check(record,inside=None):
    p=Path(record["path"]).resolve(strict=True)
    need(pin(p)==record and (inside is None or p.is_relative_to(Path(inside).resolve())), "Raw identity has changed")
    return p


def numeric(path):
    with np.load(path,allow_pickle=False) as values:
        return {k:values[k] for k in values.files}


def source(root,case):
    path=root/case/"PACKET.json"
    packet=read(path)
    return path,packet,numeric(check(packet["native"],root/case))


def forecast(directory,root,cases,prior=None):
    started=perf_counter_ns()
    directory.mkdir(exist_ok=False,parents=True)
    module_path=REPO/"human_eye_plugin/local_refine_same_side.py"
    source_pin=pin(module_path)
    spec=spec_from_file_location("same_side_independent",module_path)
    solver=module_from_spec(spec)
    spec.loader.exec_module(solver)
    old_pin=read(ROOT/"public"/DATASET/"FROZEN_INPUTS.json")["history"]
    old=numeric(check(old_pin,ROOT/"public"/DATASET/"historical_neutral"))
    rows={} if prior is None else dict(prior["rows"])
    for condition in cases:
        packet,receipt,observed=source(root,condition)
        m=observed["world_mm"]; vertices=observed["evaluate"]
        need(np.array_equal(old["faces"],observed["faces"]) and len(m)==len(old["world_mm"]),"Native row identity differs")
        start=perf_counter_ns()
        estimate,reason=solver.rebase(m,old["world_mm"],np.eye(3),observed["fit"],observed["held"],vertices,REPEAT_MM)
        cost=perf_counter_ns()-start
        direct=m.copy()
        direct[vertices,2]=old["world_mm"][vertices,2]
        transported=m.copy()
        field=np.full(len(m),np.nan)
        interval=np.full(len(m),np.nan)
        ready=estimate is not None and estimate["supported"]
        if estimate is not None:
            field[vertices]=estimate["transported_depth"][vertices]
            interval[vertices]=estimate["half_interval"][vertices]
            if ready:
                transported[vertices,2]=field[vertices]
        dest=directory/(condition+".npz")
        np.savez_compressed(dest,keep=m,direct_neutral=direct,same_side_transport=transported,
                            candidate_if_known=field,half_interval_if_known=interval,native_evaluate=vertices)
        row={"observed":pin(packet),"current_scene":receipt["copy"],"current_native":receipt["native"],
             "transport_supported":ready,"diagnostic":reason,"arrays":pin(dest),"solver_ns":cost,
             "native_outer_expression":{
                 name:{"resolved_source_count":int(observed[name].sum()),
                       "max_tangential_mm":float(np.linalg.norm((m-old["world_mm"])[observed[name],:2],axis=1).max(initial=0.)),
                       "max_depth_mm":float(np.abs((m-old["world_mm"])[observed[name],2]).max(initial=0.))}
                 for name in ("fit","held")}}
        rows[condition]=row
    out={"algorithm":source_pin,"rows":rows,"historical_neutral":old_pin,
         "affected_precedes_clean_controls":None if prior is None else prior["manifest"],
         "measure_method":"native rows; raw historical depth retains current XY; guarded migration only if qualified",
         "wall_ns":perf_counter_ns()-started}
    return put(directory/"FROZEN.json",out)


def release(earlier,destination):
    first=read(earlier); need(set(first["rows"])==set(AFFECTED),"Both affected cases need a freeze receipt")
    for row in first["rows"].values():
        for k in ("arrays","observed","current_scene","current_native"):
            check(row[k])
    destination.mkdir(exist_ok=False,parents=True)
    pending=ROOT/"private_score"/DATASET/"controls_pending"
    items={}
    for case in CONTROLS:
        old=read(pending/case/"PACKET.json")
        folder=destination/case
        folder.mkdir()
        for k in ("copy","native","registration","sections"):
            path=check(old[k],pending/case)
            out=folder/path.name
            copyfile(path,out)
            old[k]=pin(out)
        for frame in old["frames"].values():
            path=check(frame["file"],pending/case)
            out=folder/path.name
            copyfile(path,out)
            frame["file"]=pin(out)
        items[case]=put(folder/"PACKET.json",old)
    return put(destination/"RELEASE.json",{"first_forecast":pin(earlier),"controls":items,
                                          "held_target_never_released_to_solver":True})


def areas(points,faces):
    p=points[faces]
    return np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)/2.


def quantitative(actual,truth,topo,rows):
    diff=actual[:,2]-truth[:,2]
    delta=diff[topo[rows]]
    squared=((delta**2).sum(axis=1)+delta.sum(axis=1)**2)/12.
    reference_area=areas(truth,topo[rows])
    volume=np.sum(reference_area)
    return {"measured_area_mm2":float(volume),"n_triangles":int(rows.sum()),
            "rms_mm":float(np.sqrt(np.sum(reference_area*squared)/volume)) if volume else None,
            "max_outward_overshoot_mm":float(delta.max(initial=0.)),
            "max_inward_shortfall_mm":float(-delta.min(initial=0.))}


def slope_sections(raw,forecast_xyz,truth,faces,case,forecast_domain):
    r={}
    for label,stations in raw.items():
        points=[]; valid_segs=[]; before=None; rows=set()
        for station in stations:
            if not station["visible"]:
                before=None; continue
            source=station["source_id"]; rows.add(source)
            if not forecast_domain[faces[source]].all():
                before=None; continue
            weight=np.asarray(station["barycentric"])
            a,z=weight@forecast_xyz[faces[source]],weight@truth[faces[source]]
            current=np.array(station["world"])*1000.
            state=np.array([a[2],z[2],current[2]])
            points.append(state)
            uv=np.array(station["uv"])
            if before is not None:
                last,where=before
                length=np.linalg.norm(uv-where)*60.
                if length:
                    valid_segs.append((state-last)/length)
            before=(state,uv)
        depths=np.asarray(points)
        slopes=np.asarray(valid_segs)
        r[label]={"total_stations":len(stations),"visible_stations":sum(s["visible"] for s in stations),
          "visible_distinct_triangles":len(rows),"forecast_and_all_corner_evidence_count":len(points),
          "paired_slope_segments":len(slopes),
          "depth_rms_mm":float(np.sqrt(np.mean((depths[:,0]-depths[:,1])**2))) if len(points) else None,
          "slope_rms":float(np.sqrt(np.mean((slopes[:,0]-slopes[:,1])**2))) if len(slopes) else None,
          "actual_unchanged_slope_rms":float(np.sqrt(np.mean((slopes[:,2]-slopes[:,1])**2))) if len(slopes) else None}
    return r


def score(final,output):
    p=read(final)
    need(set(p["rows"])==set(AFFECTED+CONTROLS),"Missing frozen forecast conditions")
    prior=read(check(p["affected_precedes_clean_controls"]))
    need(prior["algorithm"]==p["algorithm"] and prior["historical_neutral"]==p["historical_neutral"]
         and all(p["rows"][case]==prior["rows"][case] for case in AFFECTED),"Affected forecast changed after current control release")
    for r in p["rows"].values():
        for k in ("arrays","observed","current_scene","current_native"):
            check(r[k])
    output.mkdir(exist_ok=False,parents=True)
    authority=put(output/"REVEAL_AUTHORITY.json",{"all_forecasts":pin(final),"affected_seal":p["affected_precedes_clean_controls"]})
    # First access to the hidden posed healthy surface, after all checks above.
    private=ROOT/"private_score"/DATASET
    seal=read(private/"SEAL.json")
    correct=numeric(check(seal["true_healthy_pose"],private))
    truth=correct["world_mm"]; topo=correct["faces"]
    result={}
    exact={}
    for case,record in p["rows"].items():
        readout=numeric(check(record["arrays"]))
        state=numeric(check(record["current_native"]))
        exact[case]=readout
        need(np.array_equal(topo,state["faces"]),"Hidden truth native identity differs")
        intended=state["evaluate"]
        rows=intended[topo].all(axis=1)
        changed=np.linalg.norm(state["world_mm"]-truth,axis=1)>REPEAT_MM
        damaged=rows&changed[topo].any(axis=1)
        raw=read(check(read(check(record["observed"]))["sections"]))
        summary={}
        for m in METHODS:
            if m=="same_side_transport" and not record["transport_supported"]:
                summary[m]={"status":"no_qualified_forecast","usable_area_mm2":0.}
                continue
            actual=readout[m]
            summary[m]={"whole_evaluated":quantitative(actual,truth,topo,rows),
                        "unlabelled_affected_triangles":quantitative(actual,truth,topo,damaged),
                        "normal_points_wrong_displacement":int((intended&~changed&(np.linalg.norm(actual-state["world_mm"],axis=1)>REPEAT_MM)).sum()),
                        "protected_or_outside_change_points":int((~intended&(np.linalg.norm(actual-state["world_mm"],axis=1)>REPEAT_MM)).sum()),
                        "independent_sections":slope_sections(raw,actual,truth,topo,case,intended)}
        result[case]={"methods":summary,"target_known_native_vertices":int(intended.sum()),
                      "withheld_ring_diagnostic":record["diagnostic"],"actual_affected_vertices_over_repeat":int(changed.sum())}
    healthy_invariant={tag:np.array_equal(exact["healthy"][tag],exact["different_light"][tag],equal_nan=True)
                       for tag in exact["healthy"]}
    return put(output/"RESULTS.json",{"independent_reveal":authority,"true_surface":seal["true_healthy_pose"],
               "all_invariance_healthy_vs_light":healthy_invariant,"cases":result,"actual_trial":"none; no qualified target"})


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("affected","release","control","score"))
    parser.add_argument("generation")
    parser.add_argument("--prior",type=Path)
    options=parser.parse_args()
    pub=ROOT/"public"
    dest=ROOT/"comparisons"/options.generation
    if options.phase=="affected":
        print(forecast(dest,pub/DATASET,AFFECTED))
    elif options.phase=="release":
        print(release(options.prior,pub/options.generation))
    elif options.phase=="control":
        entry=pub/options.generation
        prior=read(check(read(entry/"RELEASE.json")["first_forecast"]))
        prior["manifest"]=read(entry/"RELEASE.json")["first_forecast"]
        print(forecast(dest,entry,CONTROLS,prior))
    else:
        print(score(options.prior,dest))
