"""Score frozen forecasts against the concealed native Blender source on fixed domains."""
from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile
from time import perf_counter_ns

import numpy as np

from driver075 import ROOT,need,pin,put,read

CASES=("narrow","wide","foreground","healthy","different_light")
METHODS=("ring","bilateral","prior")
SUBJECTS=("artec","lee_perry_smith")
DATASET="build_003"
REVEAL_PITCH=.0125


def checked(identity,under=None):
    path=Path(identity["path"]).resolve(strict=True)
    if under is not None:
        need(path.is_relative_to(under.resolve()),"File outside the declared subject boundary")
    need(pin(path)==identity,"A frozen input or prediction changed")
    return path


def check_forecasts(manifest,included):
    """Validate byte-level pins for every requested case before disclosing any healthy geometry."""
    bundle=read(manifest)
    rows={}
    for row in bundle["rows"]:
        key=(row["subject"],row["case"],row["method"])
        need(key not in rows and key[0] in SUBJECTS and key[1] in CASES
             and key[2] in METHODS,"Unexpected or duplicate prediction row")
        receipt_path=checked(row["input_receipt"],ROOT/"runner_input")
        packet=read(receipt_path)
        need(receipt_path.parent.name==key[1] and receipt_path.parent.parent.name==key[0]
             and packet["real_arrays"]==row["current_data"] and packet["copy"]==row["current_scene"],
             "Forecast was not bound to its fixed current source")
        checked(row["current_data"],receipt_path.parent)
        checked(row["current_scene"],receipt_path.parent)
        if "not_run" in row:
            need(row["not_run"] in ("no_transferable_prior","not_qualified_after_fit","first_layer_not_qualified"),
                 "Unexplained missing forecast")
        else:
            path=checked(row["forecast"])
            with np.load(path,allow_pickle=False) as data:
                fields=("estimate","lower","upper","usable","action")
                need(all(k in data and data[k].shape==(1230,) for k in fields),"Invalid fixed forecast shape")
                need(data["usable"].dtype==bool,"Forecast usability not explicitly Boolean")
                need(all(np.isfinite(data[k][data["usable"]]).all() for k in fields),"Forecast usable without finite bounds")
                need(not np.any(data["usable"] & (data["lower"]>data["upper"])),"Forecast bounds reversed")
        rows[key]=row
    required=set((s,c,m) for s in SUBJECTS for c in included for m in METHODS)
    need(required<=rows.keys(),"Missing frozen cases or methods, including explicitly absent methods")
    return rows


def release_controls(manifest,generation):
    check_forecasts(manifest,CASES[:3])
    release=ROOT/"runner_input"/generation
    release.mkdir(exist_ok=False)
    all_rows={}
    for subject in SUBJECTS:
        all_rows[subject]={}
        pending=ROOT/"private_score"/DATASET/subject/"CONTROLS_PENDING"
        for case in CASES[3:]:
            source=pending/case
            old=read(source/"PACKET.json")
            leaf=release/subject/case
            leaf.mkdir(exist_ok=False,parents=True)
            packet=dict(old)
            for k in ("copy","real_arrays","registration"):
                infile=checked(old[k],source)
                outfile=leaf/infile.name
                copyfile(infile,outfile)
                packet[k]=pin(outfile)
            packet["pictures"]={}
            for label,record in old["pictures"].items():
                image=checked(record["file"],source)
                dst=leaf/image.name
                copyfile(image,dst)
                packet["pictures"][label]={**record,"file":pin(dst)}
            row=put(leaf/"PACKET.json",packet)
            all_rows[subject][case]=row
    put(release/"RELEASE.json",{"affected_prediction_pin":pin(manifest),"control_packets":all_rows,
                               "truth_description":"Only current clean/light control payload. Scoring arrays remain sealed."})


def rms(value,weight):
    if not len(weight) or np.sum(weight)<=0.:
        return None
    return float(np.sqrt(np.average(value**2,weights=weight)))


def medium(a):
    return float(np.median(a)) if a.size else None


def maxima(a):
    return float(np.max(a)) if a.size else None


def fixed_difference(values,base,overlap,axis,shape):
    diff=np.diff(values.reshape(*shape),axis=axis)/REVEAL_PITCH
    expected=np.diff(base.reshape(*shape),axis=axis)/REVEAL_PITCH
    mask=overlap.reshape(*shape)
    share=(mask[1:,:]&mask[:-1,:]) if axis==0 else (mask[:,1:]&mask[:,:-1])
    return diff[share],expected[share]


def line_result(current,estimate,health,overlap,line,shape,axis,need_repeat):
    data={"fixed":int(line.sum()),"common_visible_usable":int(np.sum(overlap&line))}
    compatible=overlap&line
    pred,truth=fixed_difference(estimate,health,compatible,axis,shape)
    hold,_=fixed_difference(current,health,compatible,axis,shape)
    safe=np.abs(truth)>need_repeat
    data.update(slope_pairs=int(len(truth)),resolved_slope_sign_pairs=int(np.sum(safe)),
        predicted_slope_rmse=float(np.sqrt(np.mean((pred-truth)**2))) if len(truth) else None,
        unchanged_slope_rmse=float(np.sqrt(np.mean((hold-truth)**2))) if len(truth) else None,
        predicted_slope_sign_collisions=int(np.sum(np.sign(pred[safe])!=np.sign(truth[safe]))),
        unchanged_slope_sign_collisions=int(np.sum(np.sign(hold[safe])!=np.sign(truth[safe]))))
    return data


def report(native,pred,truth):
    estimate,lower,upper,usable,action=(pred[k] for k in ("estimate","lower","upper","usable","action"))
    target=native["target"]
    layers=native["valid"] & np.isfinite(native["current"])
    scoring=target & layers & np.isfinite(truth)
    overlap=scoring & usable
    estimate_error=estimate-truth
    untouched_error=native["current"]-truth
    area=native["areas"]
    covered=(truth>=lower)&(truth<=upper)&overlap
    width=upper-lower
    repeat=.00035
    depth_positive=overlap & (action==1)
    depth_negative=overlap & (action==-1)
    point_resolution=(area>0.) & layers
    wrong_sign=(depth_positive & (untouched_error>repeat)) | (depth_negative & (untouched_error<-repeat))
    false_determinate=overlap & (action!=0) & (np.abs(untouched_error)<=repeat)
    shape=tuple(native["raster_shape"])
    details={k:line_result(native["current"],estimate,truth,overlap,native[k],shape,axis,2*repeat/REVEAL_PITCH)
             for k,axis in (("line_h",1),("line_v",0),("line_p",1))}
    linear=len(np.unique(native["source_ids"][overlap]))
    center=np.flatnonzero((np.abs(native["uv"][:,0])<1e-9)&(np.abs(native["uv"][:,1]-.1875)<1e-9))
    center_values={}
    for key,array in (("current",native["current"]),("healthy",truth),("forecast",estimate),
                      ("upper",upper),("lower",lower),("action",action)):
        value=float(array[center[0]]) if center.size else np.nan
        center_values[key]=value if np.isfinite(value) else None
    return {"known_target_sites":int(scoring.sum()),"target_sites":int(target.sum()),"usable_sites":int(overlap.sum()),
        "native_independent_rows_for_usable":linear,"covered_usable_sites":int(covered.sum()),
        "wrong_direction_nonzero_sites":int(wrong_sign.sum()),"false_decisive_normal_sites":int(false_determinate.sum()),
        "unknown_or_protected_claims":int(np.sum((~point_resolution|native["hard_protection"])&(action!=0))),
        "area_target_valid_u2":float(area[scoring].sum()),"usable_area_u2":float(area[overlap].sum()),
        "interval_covered_area_u2":float(area[covered].sum()),"interval_width_median_u":medium(width[overlap]),
        "forecast_on_common_rms_u":rms(estimate_error[overlap],area[overlap]),
        "unchanged_on_common_rms_u":rms(untouched_error[overlap],area[overlap]),
        "unchanged_on_entire_qualified_target_rms_u":rms(untouched_error[scoring],area[scoring]),
        "max_outward_overshoot_u":maxima(np.maximum(0,estimate_error[overlap])),
        "max_inward_shortfall_u":maxima(np.maximum(0,-estimate_error[overlap])),
        "central_station":center_values,"independent_lines":details}


def same_conditions(cases):
    a=cases["healthy"]; b=cases["different_light"]
    return {name:np.array_equal(a[name],b[name],equal_nan=True) for name in
            ("current_mesh_xyz","current_faces","current","peer_variants","valid","areas","hard_protection")}


def inspect_prediction(row):
    if "not_run" in row:
        return None
    with np.load(checked(row["forecast"]),allow_pickle=False) as values:
        return {key:values[key] for key in values.files}


def invariant(results,m):
    a,b=(results[c][m] for c in ("healthy","different_light"))
    if a is None or b is None:
        return None
    return {key:np.array_equal(a[key],b[key],equal_nan=True) for key in ("estimate","usable","lower","upper","action")}


def matched_methods(predictions,native,truth):
    reports={}
    for one,two in (("ring","bilateral"),("ring","prior"),("bilateral","prior")):
        a,b=predictions[one],predictions[two]
        if a is None or b is None:
            continue
        overlap=a["usable"]&b["usable"]&native["target"]&native["valid"]&np.isfinite(truth)
        area=native["areas"][overlap]
        a_rms=rms(a["estimate"][overlap]-truth[overlap],area)
        b_rms=rms(b["estimate"][overlap]-truth[overlap],area)
        reports[one+"_to_"+two]={"paired_area_u2":float(area.sum()),"paired_sites":int(overlap.sum()),
           "paired_natively_distinct_rows":int(np.unique(native["source_ids"][overlap]).size),
           "unchanged_rms_u":rms(native["current"][overlap]-truth[overlap],area),
           "first_rms_u":a_rms,"second_rms_u":b_rms,
           "rms_improvement_u":None if a_rms is None or b_rms is None else a_rms-b_rms}
    return reports


def score(manifest,released,generation):
    frozen=check_forecasts(manifest,CASES)
    result_dir=ROOT/"scored"/generation
    result_dir.mkdir(exist_ok=False,parents=True)
    released=read(ROOT/"runner_input"/released/"RELEASE.json")
    original=check_forecasts(checked(released["affected_prediction_pin"]),CASES[:3])
    for key in original:
        need(key[1] not in CASES[:3] or frozen[key]==original[key],
             "An affected forecast changed after same-source clean control exposure")
    receipt={"all_predictions":pin(manifest),"all_case_count":len(frozen),"earlier_affected_freeze":released["affected_prediction_pin"],
             "dataset":DATASET,"permit":"Offline scorer reads hidden original only after this proof is durable."}
    put(result_dir/"REVEAL_AUTHORITY.json",receipt)
    result={}
    for s in SUBJECTS:
        started=perf_counter_ns()
        raw=ROOT/"private_score"/DATASET/s
        sealed=read(raw/"SEAL.json")
        with np.load(checked(sealed["raw_healthy"],raw),allow_pickle=False) as f:
            health=f["healthy_depth"]
            true_topology=f["source_faces"]
        reader={}
        for c in CASES:
            manifest_record=(sealed["public_cases"][c] if c in CASES[:3] else released["control_packets"][s][c])
            row=read(checked(manifest_record))
            with np.load(checked(row["real_arrays"]),allow_pickle=False) as f:
                reader[c]={k:f[k] for k in f.files}
            need(np.array_equal(reader[c]["current_faces"],true_topology),"Data changed after native source registration")
        sresult={}
        predictions={c:{m:inspect_prediction(frozen[s,c,m]) for m in METHODS} for c in CASES}
        for c in CASES:
            sresult[c]={}
            for m in METHODS:
                row=frozen[s,c,m]
                if "not_run" in row:
                    sresult[c][m]={"not_run":row["not_run"]}
                else:
                    sresult[c][m]=report(reader[c],predictions[c][m],health)
            sresult[c]["common_domain_comparisons"]=matched_methods(predictions[c],reader[c],health)
        result[s]={"conditions":sresult,"healthy_and_light_same_numerical_inputs":same_conditions(reader),
                   "healthy_and_light_same_forecasts":{m:invariant(predictions,m) for m in METHODS},
                   "actual_healthy_score_source":sealed["raw_healthy"],"score_wall_ns":perf_counter_ns()-started}
    put(result_dir/"RESULTS.json",result)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("release_controls","score"))
    cli.add_argument("manifest",type=Path)
    cli.add_argument("generation")
    cli.add_argument("--released")
    args=cli.parse_args()
    if args.phase=="release_controls":
        release_controls(args.manifest,args.generation)
    else:
        score(args.manifest,args.released,args.generation)
