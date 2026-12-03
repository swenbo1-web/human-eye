"""Compare independent closed Wind files using frozen matched views and held-out rows."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_surface_reconstruction_066"))
import present066 as present
from fixture066 import need, pin, put, read, worker
from surface_score066 import angles, normals_at, open_arrays, wind_score

from run068 import ROOT, JOINT


HELDOFF_UP_MM = (.5, 1.)
CALIBRATION_MM = .008


def freeze(path):
    guide = ROOT / "method/wind_001/SOURCE_RELEASE.json"
    prior = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048") / "registration"
    put(path, {"purpose": "Use actual closed files at a common shape, scene, camera and frame.",
               "guide_provenance": pin(guide), "source_grid": pin(prior / "PATCH_GRID.npz"),
               "native_rays": pin(prior / "BASE_POINTS.json"), "target_rows_offset_toward_lid_mm": list(HELDOFF_UP_MM),
               "guide_used_only_central_row": True, "native_cut_sample_pitch_mm": .025,
               "calibration_mm": CALIBRATION_MM,
               "controls": "Identical V21 closing file once more for same-state PNG noise.",
               "edge_domains": "Fixed original permission border, and the common movement border of both actual trials."})


def other_native(path, source, reg):
    report, receipt = worker(path, source, "capture", object_name=reg["object_name"])
    return open_arrays(report["native"]), {"source": report["source"], "arrays": report["native"], "process": receipt}


def held_rows(product, axes):
    sections = {}
    measurements = product["independent_bilateral"]
    for y in HELDOFF_UP_MM:
        index, = np.flatnonzero(axes == y)
        errors = []
        for stages in measurements.values():
            target = np.array(stages["sides"]["target"]["row_offsets"][index],dtype=np.float64)
            reference = np.array(stages["sides"]["reference"]["row_offsets"][index],dtype=np.float64)
            errors.append(np.asarray(target-reference))
        table = np.asarray(errors)
        fixed = np.isfinite(table).all(axis=0)
        sections[str(y)] = {"paired_common_position_count": int(fixed.sum()), "original_full_row_positions": table.shape[1],
            "by_state": {state: ({"rms_mm": float(np.sqrt(np.mean(vector[fixed]**2))),
                              "worst_mm": float(np.abs(vector[fixed]).max())} if fixed.any() else {"rms_mm": None, "worst_mm": None})
                         for state,vector in zip(measurements,table,strict=True)}}
    return sections


def edge_domains(original, states, registration):
    triangles = original["faces"]
    edges = np.sort(triangles[:,((0,1),(1,2),(2,0))].reshape(-1,2),axis=1)
    rows = np.repeat(np.arange(len(triangles)),3)
    _, keys, counts = np.unique(edges,axis=0,return_inverse=True,return_counts=True)
    order = np.argsort(keys,kind="stable")
    heads = np.r_[0,np.cumsum(counts)[:-1]][counts == 2]
    pair = np.column_stack([rows[order[heads]],rows[order[heads+1]]])
    world_original = original["world"]
    within = np.isin(np.arange(len(world_original)),registration["transition_vertices"])
    zones = within[triangles].all(axis=1)
    any_changed = np.logical_or.reduce([np.any(arrays["world"]!=world_original,axis=1) for arrays in states.values()])
    touched = any_changed[triangles].any(axis=1)
    under = edges[order[heads]]
    domains = {"unchanged_permission_boundary": zones[pair[:,0]] != zones[pair[:,1]],
          "fixed_common_motion_boundary": touched[pair].any(axis=1) & (~any_changed[under]).all(axis=1)}
    metrics = {}
    for domain, mask in domains.items():
        selected = pair[mask]
        before = angles(normals_at(world_original,triangles)[selected])
        indexed = {}
        for stage, arrays in states.items():
            changed = angles(normals_at(arrays["world"],triangles)[selected]) - before
            index = int(np.argmax(changed)) if len(changed) else None
            indexed[stage] = {"mean_abs_dihedral_delta_deg": float(np.mean(np.abs(changed))) if len(changed) else None,
                              "worst_dihedral_increase_deg": float(changed[index]) if index is not None else None,
                              "worst_adjacent_native_rows": selected[index].tolist() if index is not None else None}
        metrics[domain] = {"edges":int(mask.sum()),"by_state":indexed}
    return metrics


def sampled_nasal_half(snapshot, reg):
    """Check the highest sampled front-layer point at a locked physical pitch."""
    center = np.asarray(reg["point_world"])
    points = snapshot["world"][snapshot["faces"]]
    near = ((points[:,:,2].min(axis=1) <= center[2]) & (points[:,:,2].max(axis=1) >= center[2])
            & (points[:,:,1].min(axis=1) < center[1]+.00351)
            & (points[:,:,1].max(axis=1) > center[1]-.00351))
    kept = np.flatnonzero(near)
    a,b,c = points[kept].transpose(1,0,2)
    u,v = b-a,c-a
    det = u[:,1]*v[:,2]-u[:,2]*v[:,1]
    good = np.abs(det) > 1e-13
    t = np.linspace(-.0035,.0035,281)
    hit = []
    for width in t:
        d = center[None,:]+np.array([0.,width,0.])-a
        wb = np.divide(d[:,1]*v[:,2]-d[:,2]*v[:,1],det,out=np.zeros(len(det)),where=good)
        wc = np.divide(u[:,1]*d[:,2]-u[:,2]*d[:,1],det,out=np.zeros(len(det)),where=good)
        valid = good & (wb>=-1e-10) & (wc>=-1e-10) & (wb+wc<=1.+1e-10)
        if not np.any(valid):
            hit.append(None)
            continue
        indices = np.flatnonzero(valid)
        x = (a[indices,0]+u[indices,0]*wb[indices]+v[indices,0]*wc[indices])
        first = int(kept[indices[int(np.argmax(x))]])
        hit.append((first, float(np.max(x)), int(snapshot["material"][first])))
    skin = int(snapshot["material"][reg["source_triangle"]])
    if not hit[0] or not hit[-1] or hit[0][2] != skin or hit[-1][2] != skin:
        return {"status":"chord_endpoints_not_both_on_bound_skin"}
    cap = np.linspace(hit[0][1],hit[-1][1],len(t))
    nasal_ids = [i for i,row in enumerate(hit[:141]) if row is not None and row[2]==skin]
    estimates = [float((hit[i][1]-cap[i])*1000.) for i in nasal_ids]
    peak = int(np.argmax(estimates))
    return {"status":"sampled_native_front_layer", "pitch_mm":.025, "visible_skin_sample_count":len(nasal_ids),
            "nasal_half_sample_count":141, "highest_axial_above_endpoint_chord_mm":estimates[peak],
            "highest_sample_offset_mm":float(t[nasal_ids[peak]]*1000),
            "native_triangle":hit[nasal_ids[peak]][0],
            "limits":"First layer from all native subject triangles in the visible head; sampled, rest of scene and continuous interior peak not inferred."}


def run(product_ref, public, outcome, output):
    started = perf_counter_ns()
    slot = read(outcome)
    need(slot["status"] == "saved_verified", "No eligible candidate to open and show")
    native = slot["reopen"]["native"]["native"]
    inputs = read(public)
    lane = inputs["lanes"]["wind"]
    reg = read(lane["registration"]["path"])
    left = read(lane["visual"]["path"])
    output.mkdir(parents=True,exist_ok=False)
    front = output/"open_images"
    present.copies([outcome], public, product_ref, front, legacy=True)
    rendered = read(front/"PRESENTATION.json")
    brand = read(product_ref)
    renderer = pin(Path(brand["path"])/"human_eye_plugin/local_refine_visual.py")
    repeat = present.render(output/"same_state_photo_repeat",lane["asset"]["path"],renderer,reg,left)
    plain = rendered["same_pose_photo_receipts"]["修前"]["output"]["images"]
    repeated = repeat["output"]["images"]
    noise = {role: present.pixels(plain[role]["path"], repeated[role]["path"]) for role in present.ROLES}
    original, evidence = other_native(output/"independent_input_native",lane["asset"]["path"],reg)
    legacy, legacy_evidence = other_native(output/"independent_052_native",
                      inputs["real_052_scene"]["path"],reg)
    final = open_arrays(native)
    need(np.array_equal(final["off_points"],original["points"]) and np.array_equal(final["faces"],original["faces"])
         and np.array_equal(legacy["faces"],original["faces"]), "Reopened state lost the exact original topology and coordinates")
    originals = {"修前":original,"052":legacy,"候选":final}
    cuts = {label:sampled_nasal_half(a,reg) for label,a in originals.items()}
    p = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048")/"registration/PATCH_GRID.npz"
    with np.load(p,allow_pickle=False) as cell:
        rows = held_rows(rendered,cell["offset_up_mm"])
    geometry = {"independent_deltas":{key:wind_score(original,value,reg) for key,value in originals.items()},
                "common_heldout_sections":rows,"sampled_nasal_half":cuts,"same_domain_seams":edge_domains(original,originals,reg)}
    put(output/"WIND_COMPARISON.json",{"ordinary_result":pin(outcome),"presentation":pin(front/"PRESENTATION.json"),
        "same_state_repeat_noise":noise,"input_native":evidence,"historic_052_native":legacy_evidence,
        "actual_candidate_native":native,"metrics":geometry,"wall_ns":perf_counter_ns()-started})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    ops = cli.add_subparsers(dest="command",required=True)
    f = ops.add_parser("freeze")
    f.add_argument("target",type=Path)
    c = ops.add_parser("compare")
    for name in ("product","inputs","ordinary","output"):
        c.add_argument(name,type=Path)
    args = cli.parse_args()
    if args.command == "freeze":
        freeze(args.target)
    else:
        run(args.product,args.inputs,args.ordinary,args.output)
