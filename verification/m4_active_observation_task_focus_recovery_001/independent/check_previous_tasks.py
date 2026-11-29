from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from quality_review import fact,audit,geo,read,save,digest,slab_union,segments,F,ROOT,OLD
def main():
    base=ROOT/'preflight/disclosed_replay'
    spec=read(OLD.parent/'TASK_MATRIX.json')['cases']
    out={};cache={}
    for arm in 'AB':
        root=base/arm; captures=read(root/'CAPTURE.json')['scenarios'];qs=read(root/'REQUESTS.json')
        closed=read(root/'CHILD_CLOSE.json');assert closed['source_host_closed'] and not closed['formal_Blender'] and not closed['model_calls']
        rows={}
        for order in qs:
            lab=order['label'];p=root/lab;cap=captures[order['asset']]
            tx=read(p/'TX.bin');rx=read(p/'RX.bin');args=order['arguments']
            assert args==tx['params']['arguments'] and args['query']=={'mode':'active_observation'}
            if lab in spec:assert args==spec[lab]['arguments']
            elif lab in ('role01','role02','role03','role04'):
                src=read(OLD/'reserved_tasks'/(lab+'.json'));assert cap==src['capture'] and args==src['arguments']
            else:
                src=read(HERE.parent/'disclosed_inputs'/(lab+'.json'));assert cap==src['capture'] and args==src['arguments']
            prod=read(p/'PRODUCER.json') if (p/'PRODUCER.json').exists() else None
            budget=lab.startswith('floor_with_tessellated') and arm=='A'
            if (lab=='role01' and arm=='A') or budget:
                row=fact(cap,rx,prod,root,'dim' if lab=='role01' else 'area','projected_footprint_budget' if budget else 'unsupported_instruction')
            elif lab=='rail_floor' or lab.startswith('floor_with_tessellated'):
                row=fact(cap,rx,prod,root,'area','resolved','M05','M12')
            else:
                if lab not in cache:
                    if lab=='rail_literal_square':
                        assert slab_union(segments(geo.mesh_by_name(cap,'M21')))==F(7,4)
                        cache[lab]=dict(status='no_literal_square')
                    else:
                        g=('rail_panel' if lab.startswith('role') else lab)
                        cache[lab]=geo.role_truth(cap,geo.GOALS[g])
                row=audit.verify_frame_response(cap,root,rx,prod,cache[lab],True)
                if lab=='role02':
                    r=prod['facts']['task_focus']['reference']['candidates']
                    assert min(r,key=lambda q:F(q['aabb_lower_squared_m2']))['object_name']!=row['reference']
            disp=read(p/'DISPATCH.json');assert disp['actual_rasters']==row['rasters']
            rows[lab]=dict(status=row['status'],reason=row.get('reason'),pixels=row.get('pixels'),png=row.get('png'),source_pair=row.get('source_pair'),distance=row.get('distance_m'),tx=digest(p/'TX.bin'),rx=digest(p/'RX.bin'),rasters=row['rasters'])
        out[arm]=rows
    assert sorted(out['A'])==sorted(out['B']) and len(out['A'])==11
    for k in out['A']:
        a=out['A'][k];b=out['B'][k];assert a['tx']==b['tx']
        if k in ['role01','floor_with_tessellated_l_plate','floor_with_tessellated_ring']:
            assert a['status']=='unknown' and b['status']=='complete'
        else:assert all(a[f]==b[f] for f in ['status','reason','pixels','png','source_pair','distance'])
    save(HERE/'ARCHIVED_CASES.json',out)
    print('archived', [(k,v['status'],v['pixels']) for k,v in out['B'].items()])
if __name__=='__main__':main()
