"""Challenge adjudication with one edit at a time in a copy of the closed Blender trace."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import traceback

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from live_feedback import ROOT,read,write,native_scene,geometry,check_ray_geometry
from feedback_proof import verify_feedback

def offsets(product):
    local=product["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
    fg=local["foreground_feedback"];key=local["selected_candidate"]
    entry=local["candidates"][key];candidate=fg["candidates"][key]
    return local,fg,entry,candidate

def replace(product,which):
    local,fg,entry,candidate=offsets(product)
    trials=candidate["sources"];seed=candidate["seed_samples"][0]
    face=next(t for t in trials if t["state"]=="strictly_foreground" and t["excluded_spans"])
    linked=next(t for t in trials if t["via_source_triangle_index"] is not None)
    positive=next(s for s in entry["samples"] if s["target_hit"])
    if which=="old_capture":fg["binding"]["capture_state"]["epoch"]+=1
    elif which=="wrong_display":fg["binding"]["display_identity"]="0"*64
    elif which=="wrong_mesh_order":fg["binding"]["ordered_geometry_sha256"]="0"*64
    elif which=="wrong_host_binding":fg["binding"]["binding_sha256"]="0"*64
    elif which=="seed_at_unobserved_address":seed["column"]+=1
    elif which=="wrong_source_depth":entry["samples"][0]["depth_m"]+=0.01
    elif which=="invented_connection":linked["via_source_triangle_index"]=len(trials)+999
    elif which=="edited_overlap":
        xy=face["overlap_xy_px_exact"][0];xy[0]=str(Fraction(xy[0])+1)
    elif which=="edited_gap":face["min_depth_gap_m_exact"]=str(Fraction(face["min_depth_gap_m_exact"])+Fraction(1,10**12))
    elif which=="relaxed_margin":face["depth_guard_m_exact"]="0"
    elif which=="omitted_exclusion":face["excluded_spans"].pop()
    elif which=="excluded_visible_pixel":face["excluded_spans"].append([positive["row"],positive["column"],positive["column"]])
    elif which=="reused_depth_address":entry["samples"][1]=deepcopy(entry["samples"][0])
    elif which=="bad_work_count":product["work"]["focus_foreground_feedback_samples"]+=1
    elif which=="wrong_remainder":candidate["surviving_centres"]+=1
    elif which=="invented_second_view":
        other=next(k for k,c in local["candidates"].items() if c is not entry)
        local["selected_candidate"]=other
    elif which=="wrong_view_matrix":entry["pose"]["view_matrix"][0][3]+=1/16
    else:raise ValueError(which)

def run():
    root=ROOT/"slots/B";case="s82"
    scene=native_scene()[case];cap=read(root/"initial_capture.json")
    product=read(root/"cases"/case/"PRODUCER.json")
    _,tri,rims=geometry(scene["data"],cap,scene["target"],0,scene["shift"])
    def verify(copy):
        return check_ray_geometry(copy,cap,scene["target"],0,tri,rims,verify_feedback)
    ok=verify(product);assert ok["selected"] and ok["per_camera"][ok["selected"]]["confirmed"]>=16
    cases=("old_capture","wrong_display","wrong_mesh_order","wrong_host_binding","seed_at_unobserved_address",
           "wrong_source_depth","invented_connection","edited_overlap","edited_gap","relaxed_margin",
           "omitted_exclusion","excluded_visible_pixel","reused_depth_address","bad_work_count","wrong_remainder",
           "invented_second_view","wrong_view_matrix")
    out=[]
    for k in cases:
        modified=deepcopy(product);replace(modified,k)
        assert product!=modified
        try:verify(modified)
        except AssertionError as err:
            frame=traceback.extract_tb(err.__traceback__)[-1]
            out.append(dict(case=k,failure=type(err).__name__,rejected_by=frame.name,
                            evidence=frame.line,detail=str(err)[:200]));continue
        raise AssertionError("mutation accepted: "+k)
    write(HERE/"NEGATIVE_CONTROLS.json",out)
    print("closed-case mutations rejected",len(out))

if __name__=="__main__":run()
