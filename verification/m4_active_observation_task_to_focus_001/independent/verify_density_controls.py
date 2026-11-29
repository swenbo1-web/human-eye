"""Decouple role-selection failure from measurable geometry and visibility on the exact refined meshes."""
from fractions import Fraction as F
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from run_task_only import session,read,save
from verify_focus import verify_frame_response,checked_obj
from review_geometry import point_face,tri_xyz,sq
from scope_optics import check_frame
import task_geometry_truth as geom

def main():
    control=read(HERE/'proper_pairs/holdout_inputs/rail_floor.json')['arguments']
    diag=read(HERE/'DIAGNOSTIC_RESULT.json');out={}
    for name in ('floor_with_tessellated_l_plate','floor_with_tessellated_ring'):
        natural=HERE/'diagnostic_runs'/name
        ob=read(natural/name/'PRODUCER.json')
        cc=read(natural/'CAPTURE.json')['scenarios']['current']
        work=ob['work']['task_focus']
        assert diag['results'][name]['reason']=='projected_footprint_budget' and work['footprint_clip_checks']==8192
        dest=HERE/'diagnostic_explicit'/name
        result=session(dest,{'current':cc},[dict(label=name,asset='current',arguments=control)])[name]
        prod=read(dest/name/'PRODUCER.json')
        f=prod['facts']['focus'];selected=geom.mesh_by_name(cc,'M05');other=geom.mesh_by_name(cc,'M12')
        x_left=max(F(v[0]) for v in selected['vertices']);x_right=min(F(v[0]) for v in other['vertices'])
        assert x_right-x_left==1 and f['nearest_surface']['distance_m']==1
        w=f['nearest_surface']['witness'];pair=[]
        for who,side,mesh in (('M05','a',selected),('M12','b',other)):
            record=w[side];checked_obj(cc,f['object' if side=='a' else 'reference'])
            assert record['host_id']==mesh['object_id'] and record['instance_id']==cc['host_identity']['object_instances'][mesh['object_id']]
            p=tuple(map(F,record['point_m']));row=record['source_triangle_index']
            assert point_face(p,tri_xyz(mesh,row))==0
            pair.append(p)
        assert sq(*pair)==1
        projected=[check_frame(cc,'M05',f['primary_source_triangle_index'],fr) for fr in prod['constructed_frames']]
        fr,=prod['frames'];src=f['sample']['primary_surface_pixels']
        assert src==next(c['selected'] for c in projected if c['image_sha']==fr['image_sha256'])
        assert result['status']==prod['status']
        out[name]=dict(status=result['status'],explicit_source_pixels=src,source_pair=[w['a']['source_triangle_index'],w['b']['source_triangle_index']],
            distance_m=1,actual_world_points=[[float(v) for v in a] for a in pair],lower_bound_x_gap_m=1,png=fr['image_sha256'],
            source_face_counts={m['name']:len(m['faces']) for m in cc['meshes'] if m['name'] in ('M05','M21')},
            natural_captured=True,natural_reason=diag['results'][name]['reason'],natural_work=work,ray_owner_mismatches=[c['all_objects_owner_or_source_mismatches'] for c in projected])
    natural=HERE/'diagnostic_runs/canonical_on_renamed'; cap=read(natural/'CAPTURE.json')['scenarios']['current'];tag='canonical_on_renamed'
    tr=geom.role_truth(cap,geom.GOALS['rail_panel'])
    out['canonical_on_renamed']=verify_frame_response(cap,natural,read(natural/tag/'RX.bin'),read(natural/tag/'PRODUCER.json'),tr,True)
    assert out['canonical_on_renamed']['pixels']==16216 and out['canonical_on_renamed']['distance_m']==.5
    save(HERE/'DENSITY_CONTROLS.json',out)
    print([(k,v.get('explicit_source_pixels',v.get('pixels')),v['distance_m'],v['status']) for k,v in out.items()])
if __name__=='__main__':main()
