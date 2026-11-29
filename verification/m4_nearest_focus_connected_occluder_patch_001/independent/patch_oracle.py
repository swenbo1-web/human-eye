"""Independent shape-equality, connectivity, continuous-shell and physically realizable camera checks."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from patch_inputs import PAIRS,prior
from edge_oracle import shell
from scope_optics import raster,subject,check_frame

def graph(faces):
    incidence=defaultdict(list)
    for i,face in enumerate(faces):
        for l,r in zip(face,face[1:]+face[:1]):incidence[tuple(sorted((l,r)))].append(i)
    remain=set(range(len(faces)));parts=[]
    while remain:
        todo=[remain.pop()]
        for i in todo:
            row=faces[i]
            for l,r in zip(row,row[1:]+row[:1]):
                for j in incidence[tuple(sorted((l,r)))]:
                    if j in remain:todo.append(j);remain.remove(j)
        parts.append(len(todo))
    return sorted(parts,reverse=True),dict(Counter(len(v) for v in incidence.values()))

def equisource(a,b,t):
    assert a['arguments']==b['arguments'] and a['clear_direction_world'] is None and b['clear_direction_world'] is None
    ca,cb=a['capture'],b['capture'];assert ca['display_snapshot']['objects']==cb['display_snapshot']['objects']
    mts=zip(ca['meshes'],cb['meshes'],strict=True);changed=0;g=None
    dig=sha256()
    for m,n in mts:
        assert m['name']==n['name'] and m['object_id']==n['object_id'] and m.get('color_rgb')==n.get('color_rgb') and ('color_rgb' in m)==('color_rgb' in n)
        assert m['vertices']==n['vertices']
        vertices=np.array(m['vertices'],dtype='<f8')
        left,right=[vertices[np.array(mesh['faces'],int)] for mesh in [m,n]]
        assert np.array_equal(left,right);dig.update(left.tobytes())
        if m['faces']!=n['faces']:
            assert g is None
            changed=sum(x!=y for x,y in zip(m['faces'],n['faces'],strict=True))
            skip=1 if t['cover_owned_by_target'] else 0
            sg,se=graph(m['faces'][skip:]);wg,we=graph(n['faces'][skip:])
            assert len(wg)==1 and len(sg)>1 and set(we)=={2} and 1 in se
            g=dict(split_components=sg,welded_components=wg,edges_split=se,edges_welded=we,source_rows_reindexed=changed)
    assert g and changed>0
    g['identical_ordered_triangle_world_vertices_sha']=dig.hexdigest()
    return g

def rendered(arm,prepared,d,pose,t,full_count):
    from human_eye_plugin.source_region import display_state,_region_image_store,_capture_region_frame
    display=display_state(d['capture'])
    dst=HERE/'reference_images'/arm;dst.mkdir(parents=True,exist_ok=False)
    prepared.images=_region_image_store(prepared,dst,display)
    work={k:0 for k in ('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes','local_verified_images',
        'temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses')}
    fr,sample=_capture_region_frame(prepared,pose['name'],None,display,work,{},None,lambda _:None,sampled_pixel=True,primary_source_triangle_index=0)
    opt=check_frame(d['capture'],t['target'],0,fr)
    assert opt['selected']==sample['selected_surface_pixels']==full_count and work['raster_completed']==1
    prior.write(dst/'FRAME.json',fr);prior.write(dst/'SAMPLE.json',sample)
    return dict(png_sha=opt['image_sha'],source_mask_sha=opt['mask_sha'],pixels=opt['selected'],
        linear_depth_max_error_m=opt['max_matching_depth_error_m'],participating_owner_mismatches=opt['all_objects_owner_or_source_mismatches'])

def check_pair(g,truth):
    from human_eye_plugin.source_region import prepare_region
    a,b=[prior.source(g+k,HERE) for k in 'sw'];t=truth[g+'w'];shape=equisource(a,b,t)
    outer=dict(t,height=t['height']+.09375)
    proofs=[shell(d['capture'],outer) for d in (a,b)]
    assert proofs[0]==proofs[1] and proofs[0]['fully_closed']==t['closed']
    rot=np.array(t['rotation']);slope=.50*t['height']/(t['front_edge']+.05)
    ds={'near_opening':(1.,0.,slope),'away':(-1.,0.,slope),'side1':(0.,1.,slope),'side2':(0.,-1.,slope),
          'above':(0,0,1.),'high':(1.,0.,slope*6),'oblique':(1.,.10,slope)}
    views=[(k,(rot@np.asarray(v)).tolist()) for k,v in ds.items()]
    prepared=[prepare_region(d['capture'],{'region':{'object':{'name':t['target']},'source_triangle_indices':[0]}},
                             _camera_directions=views) for d in (a,b)]
    n={}
    for l,r in zip(*[p.cameras['views'] for p in prepared],strict=True):
        assert all(l[k]==r[k] for k in ('name','view_matrix','projection_matrix','size_px'))
        oo,ss,zz,_=raster(a['capture'],l);ot,st,zt,_=raster(b['capture'],r)
        assert np.array_equal(oo,ot) and np.array_equal(ss,st) and np.array_equal(zz,zt)
        n[l['name']]=int(((oo==subject(a['capture'],t['target']))&(ss==0)).sum())
    assert (n['near_opening']>=16)==(not t['closed'])
    if t['closed']:assert max(n.values())==0
    pose=prepared[1].cameras['views'][0];assert pose['name']=='near_opening'
    return dict(shape=shape,geometry_closed=proofs[0]['fully_closed'],outer_walls=proofs[0]['planes'],calibrated=n,
                identical_complete_depth_owner_source_directions=len(n),calibrated_png=rendered(g,prepared[1],b,pose,t,n['near_opening']))

if __name__=='__main__':
    sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
    truth=prior.read(HERE/'TRUTH.json');out={}
    for g in PAIRS:
        out[g]=check_pair(g,truth);print(g,out[g]['shape']['split_components'],out[g]['calibrated'],flush=True)
    prior.write(HERE/'CALIBRATED.json',out)
