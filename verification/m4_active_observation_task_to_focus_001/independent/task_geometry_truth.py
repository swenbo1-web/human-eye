"""Evaluate predeclared focus roles from complete source geometry and construct read-only independent ranking controls.
All distances use exact rational world-space triangle pairs. Camera checks use the original product's explicit-focus entry.
"""
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREV=ROOT.parent/'M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
ASSEMBLY=ROOT.parent/'M4-DIRECTED-FOCUS-ASSEMBLY-HOLDOUT-001/slots/ASSEMBLY_EXPLICIT'
sys.path.insert(0,str(PREV/'review/admin'))
from geometry_checks import prior,read,sha,raster
sys.path.insert(0,str(PREV.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001/review/admin'))
from public_live_review import native_capture
from review_geometry import nearest,witness
RAIL_GOAL='请测量世界坐标中边长为2米的水平正方形板和它负X侧最近的一根外包尺寸为1×11×6米的导轨之间的距离。'
GOALS={
    'rail_panel':dict(text=RAIL_GOAL,domain='rail',target='two_metre_square',axis=0,side=-1,reference_extents=['1','11','6']),
    'rail_floor':dict(text='观察水平平板中占地最大的那块板与其世界正X侧最近的一根导轨之间的间隙。导轨的世界轴外包尺寸为1×11×6米。',domain='rail',target='largest_flat_xy',axis=0,side=1,reference_extents=['1','11','6']),
    'rail_none':dict(text='观察2米水平正方形板与它世界正X侧最近的导轨之间的距离。导轨世界轴外包为1×11×6米。',domain='rail',target='two_metre_square',axis=0,side=1,reference_extents=['1','11','6']),
    'assembly_panel':dict(text='观察世界轴外包为380×22×130毫米的板件，检查它与正Y一侧最近的140×40×120毫米构件的表面间隙。尺寸容差为0.01毫米。',domain='assembly',target='assembly_panel',axis=1,side=1,reference_extents=['.14','.04','.12']),
}

def get_rail():
    raw=PREV/'slots/B/host_wire/001/RX.bin'
    state=read(raw)['result']['result'];prefix='HUMAN_EYE_BLENDER_MCP:'
    assert state.startswith(prefix)
    return native_capture(json.loads(state[len(prefix):])['result'],{})

def bounds(mesh):
    vertices=[tuple(map(F,v)) for v in mesh['vertices']]
    lo,hi=zip(*[(min(v[k] for v in vertices),max(v[k] for v in vertices)) for k in range(3)],strict=True)
    return lo,hi,tuple(b-a for a,b in zip(lo,hi,strict=True))

def matches(extent,want,tol):
    return all(abs(x-F(y))<=tol for x,y in zip(extent,want,strict=True))

def role_truth(cap,goal):
    table={m['name']:bounds(m) for m in cap['meshes']}
    tol=F('0.00001') if goal['domain']=='assembly' else F(0)
    if goal['target']=='largest_flat_xy':
        flat={n:dim[0]*dim[1] for n,(_,_,dim) in table.items() if dim[2]==0 and dim[0]>0 and dim[1]>0}
        focal=[n for n,area in flat.items() if area==max(flat.values())]
    else:
        dims=('2','2','0') if goal['target']=='two_metre_square' else ('.38','.022','.13')
        focal=[n for n,(_,_,dd) in table.items() if matches(dd,dims,tol)]
    out=dict(focal_candidates=focal)
    if len(focal)!=1:return dict(out,status='ambiguous_focal' if focal else 'unmatched_focal')
    target,=focal;lo,hi,_=table[target];axis=goal['axis'];side=goal['side']
    refs=[name for name,(rlo,rhi,dims) in table.items() if name!=target and matches(dims,goal['reference_extents'],tol)
          and (rlo[axis]>hi[axis] if side==1 else rhi[axis]<lo[axis])]
    out['reference_candidates']=refs
    if not refs:return dict(out,status='unmatched_reference')
    dist={};source_pairs={};box={}
    for name in refs:
        v,faces=nearest(cap,target,name)
        dist[name]=v
        source_pairs[name]=faces
        rlo,rhi,_=table[name]
        box[name]=sum(max(rlo[k]-hi[k],lo[k]-rhi[k],F(0))**2 for k in range(3))
    winners=[n for n in refs if dist[n]==min(dist.values())]
    return dict(out,status='resolved' if len(winners)==1 else 'tied_references',target=target,winners=winners,
                distance_squared_m2=str(min(dist.values())),distances_squared_m2={k:str(v)for k,v in dist.items()},bbox_lower_squared_m2={k:str(v)for k,v in box.items()},
                nearest_source_pairs={k:source_pairs[k] for k in winners},minimum_m=float(min(dist.values()))**.5)

def mesh_by_name(c,n):
    m,=[m for m in c['meshes'] if m['name']==n]
    return m

def copy_instance(cap,name,key):
    old=mesh_by_name(cap,name);m=deepcopy(old);oid=m['object_id'];iid='review:'+key
    m['name']='Mesh '+key;m['object_id']='eval-'+sha256(key.encode()).hexdigest()
    m['mark_label']='tag-'+key;m['is_focal_target']=False
    oldrow,=[o for o in cap['display_snapshot']['objects'] if o['host_id']==oid]
    cap['display_snapshot']['objects'].append(dict(oldrow,host_id=m['object_id'],instance_id=iid))
    cap['host_identity']['object_instances'][m['object_id']]=iid
    cap['meshes'].append(m)

def anonymous(cap):
    codes={m['name']:'Part '+sha256(('role/'+m['name']).encode()).hexdigest()[:9] for m in cap['meshes']}
    ids={m['object_id']:'eval-'+sha256(('trial/'+m['object_id']).encode()).hexdigest() for m in cap['meshes']}
    substitutions={**codes,**ids}
    def replace(value):
        if isinstance(value,dict):return {substitutions.get(k,k):replace(v) for k,v in value.items()}
        if isinstance(value,list):return [replace(v) for v in value]
        return substitutions.get(value,value) if isinstance(value,str) else value
    ret=replace(cap);ret['meshes'].reverse()
    for j,m in enumerate(ret['meshes']):m['mark_label']='group-'+str(j)
    return ret

def make():
    scenes=dict(rail=get_rail(),assembly=read(ASSEMBLY/'post_capture.json'))
    assert len(scenes['rail']['meshes'])==21 and len(scenes['assembly']['meshes'])==28
    asset_hashes={k:sha(path) for k,path in [('rail',PREV/'slots/B/ordinary_rail.blend'),('assembly',ASSEMBLY/'input.blend')]}
    known={k:role_truth(scenes[g['domain']],g) for k,g in GOALS.items()}
    assert known['rail_panel']['winners']==['M13'] and known['rail_panel']['distance_squared_m2']=='1/4'
    assert known['rail_floor']['winners']==['M12'] and known['rail_floor']['distance_squared_m2']=='1'
    assert known['rail_none']['status']=='unmatched_reference' and known['assembly_panel']['status']=='resolved'
    public=ROOT/'review/KNOWN_TASKS.json';prior.write(public,dict(goals=GOALS,truth=known,asset_sha256=asset_hashes,
          rail_capture_rx_sha256=sha(PREV/'slots/B/host_wire/001/RX.bin'),assembly_capture_sha256=sha(ASSEMBLY/'post_capture.json')))
    prepared=HERE/'proper_pairs';(prepared/'holdout_inputs').mkdir(parents=True,exist_ok=False)
    hidden=HERE/'reserved';hidden.mkdir(exist_ok=False)
    index, truth, controls={},{},{}
    def explicit(label,cap,g,row):
        a=row['target'];b,=row['winners']
        args=dict(query=dict(mode='active_observation',objects=[dict(name=a)],focus=dict(task_region=dict(reference=dict(name=b),relation='nearest_surface'))),
                  include_image=True,response_detail='full')
        obj=dict(capture=cap,arguments=args,id=label,clear_direction_world=None)
        raw=prior.g.canonical(obj);(prepared/'holdout_inputs'/(label+'.json')).write_bytes(raw)
        index[label]=dict(case=label,sha256=sha256(raw).hexdigest());truth[label]=row
    for k,g in GOALS.items():
        if known[k]['status']=='resolved':explicit(k,scenes[g['domain']],g,known[k])
    for i,kind in enumerate(('rename','bounds_rank','tie','ambiguity')):
        cc=deepcopy(scenes['rail']);g=GOALS['rail_panel']
        if kind=='bounds_rank':
            m=mesh_by_name(cc,'M12')
            for v in m['vertices']:v[0]+=12.875
            m['pivot_world'][0]+=12.875
            m=mesh_by_name(cc,'M13')
            m['vertices']=[[30,-5.5,0],[31,-5.5,6],[30,5.5,0]]
            m['faces']=[[0,1,2]];m['edges']=[[0,1],[0,2],[1,2]]
        elif kind=='tie':copy_instance(cc,'M13','twin-support')
        elif kind=='ambiguity':copy_instance(cc,'M21','twin-panel')
        before=role_truth(cc,g)
        if kind=='bounds_rank':
            assert before['winners']==['M12'] and F(before['bbox_lower_squared_m2']['M13'])<F(before['bbox_lower_squared_m2']['M12'])
        if kind=='tie':assert before['status']=='tied_references' and len(before['winners'])==2
        if kind=='ambiguity':assert before['status']=='ambiguous_focal'
        cc=anonymous(cc);prior.rebind(dict(capture=cc))
        label='role'+str(i+1).zfill(2)
        after=role_truth(cc,g)
        assert before['status']==after['status'] and before.get('distance_squared_m2')==after.get('distance_squared_m2')
        record=dict(capture=cc,goal=g);raw=prior.g.canonical(record);(hidden/(label+'.json')).write_bytes(raw)
        controls[label]=dict(sha256=sha256(raw).hexdigest(),truth=after,kind=kind)
        if after['status']=='resolved':explicit(label,cc,g,after)
    prior.write(hidden/'INDEX.json',controls);prior.write(prepared/'holdout_inputs/INDEX.json',index);prior.write(prepared/'TRUTH.json',truth)
    print([(k,v.get('status'),v.get('target'),v.get('winners'),v.get('minimum_m'))for k,v in known.items()])

def verify_images():
    where=HERE/'proper_pairs';out={};truth=read(where/'TRUTH.json')
    for name in read(where/'holdout_inputs/INDEX.json'):
        data=prior.source(name,where)
        root=where/'holdout_runs/A'/name;tx,rx,p=[read(root/f)for f in ('REQUEST.json','RESPONSE.json','PRODUCER.json')]
        assert tx['params']['arguments']==data['arguments'] and not rx['result'].get('isError')
        focus=p['facts']['focus'];w=truth[name]['winners'][0];assert focus['object']['object_name']==truth[name]['target'] and focus['reference']['object_name']==w
        tr=nearest(data['capture'],truth[name]['target'],w)
        measured=witness(focus,data['capture'],(truth[name]['target'],w),tr)
        assert abs(measured['distance_m']-truth[name]['minimum_m'])<1e-10
        fr,=p['frames'];owner,source,_,_=raster(data['capture'],fr['pose']);row=focus['primary_source_triangle_index']
        mask=(owner==focus['object']['object_index'])&(source==row);sample=focus['sample']
        assert int(mask.sum())==sample['primary_surface_pixels']
        if sample.get('sampled_pixel'):
            pixel=sample['sampled_pixel'];assert mask[pixel['row'],pixel['column']]
        out[name]=dict(status=p['status'],source_pixels=int(mask.sum()),witness=measured,png=fr['image_sha256'],rasters=len(p['constructed_frames']),RX_sha256=sha(root/'RESPONSE.json'))
    prior.write(HERE/'EXPLICIT_BASELINE.json',out)
    print([(n,v['status'],v['source_pixels'])for n,v in out.items()])

if __name__=='__main__':
    if sys.argv[1]=='prepare':make()
    elif sys.argv[1]=='run':prior.run(HERE/'proper_pairs','A',PREV/'install/candidate-site')
    elif sys.argv[1]=='verify':verify_images()
