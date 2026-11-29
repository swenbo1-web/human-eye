from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,r'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/review/admin')
from run_task_only import save,read,digest
import task_geometry_truth as geo
from scope_optics import check_frame
from patch_history import artifact,sig
sets=dict(s03=('historical_107','M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'),s15=('historical_107','M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'),t08=('historical_107','M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'),h05=('independent_63','M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'),h09=('independent_63','M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'),h13=('independent_63','M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'))
def main():
    rows={}
    for k,(group,test) in sets.items():
        path=ROOT/'preflight/history_paired'/group/k/'B';tx,rx,cap,raw=artifact(path)
        before=ROOT.parent/test/'review/admin';inp=before/'holdout_inputs'/(k+'.json')
        original=read(inp);assert cap==original['capture'] and tx['params']['arguments']==original['arguments']
        prod,=raw['producer'];f=prod['facts']['focus'];mesh=f['object']['object_name'];src=f['primary_source_triangle_index']
        caldir=before/'holdout_runs/CAL'/k;frame=read(caldir/'FRAME.json')
        cal=check_frame(cap,mesh,src,frame)
        assert cal['selected']==read(caldir/'SAMPLE.json')['selected_surface_pixels'] and cal['selected']>=f['minimum_sample_pixels']
        output=rx['result']['content'];body=__import__('json').loads(output[0]['text'])
        assert body['status']=='unknown' and body['facts']['focus']['sample']['primary_surface_pixels']==0
        frames=[check_frame(cap,mesh,src,v) for v in prod['constructed_frames']]
        assert len(frames)==2 and all(x['selected']==0 for x in frames)
        fb=prod.get('focus_occluder_edge') or {}
        local=prod['work'].get('focus_localized_probe_samples',0)+prod['work'].get('focus_occluder_edge_probe_samples',0)+prod['work'].get('focus_occluder_continuation_probe_samples',0)+prod['work'].get('focus_occluder_cross_plane_probe_samples',0)
        rows[k]=dict(input_sha256=digest(inp),mcp_sha256=digest(path/'RX.bin'),effective_input=sig(cap,tx['params']['arguments']),status=body['status'],actual_pixels=[x['selected'] for x in frames],calibrated_pixels=cal['selected'],calibration_sha256=cal['image_sha'],target=mesh,truth_source=src,reference=f['reference']['object_name'],actual_local_probes=local,broad_probes=prod['work']['focus_view_probe_samples'],required=f['minimum_sample_pixels'],observed_angular_state=(fb.get('cross_plane') or {}).get('state'),frame_depth_residual=cal['max_matching_depth_error_m'],full_scene_reference=cal['all_objects_owner_or_source_mismatches'])
    save(HERE/'REACHABLE_GAPS.json',rows);print([(k,v['calibrated_pixels'],v['actual_local_probes'],v['observed_angular_state']) for k,v in rows.items()])
if __name__=='__main__':main()
