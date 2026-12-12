"""Two-view sampling audit. This is a point-sampling model for design, without production visibility or Cycles guarantees."""
from photo import here, rays, KEYS, np, sha256, json, source, decode, encode, truth, score_texture


def view(cfg,role,geometry,atlas,keys):
    photo=cfg['photos'][role]
    ref=cfg['reference']['photos'][role]
    assert photo['camera']==ref['camera']
    p=rays.rgb(rays.pinned(photo['file']))
    q=rays.rgb(rays.pinned(ref['file']))
    cam=photo['camera']
    mat=np.array(cam['world_camera'])
    size=np.array(cam['full_resolution'])
    assert list(size)==[1440,1440]
    uv,xyz,faces=geometry
    xy=(xyz-mat[:3,3])@mat[:3,:2]*[1,-1]*(size[0]/cam['scale'])+.5*size
    index={tuple(k):i for i,k in enumerate(keys)}
    rows={}
    for f in cfg['writable_polygons']:
        tri=xy[faces[f]]
        base=tri[1:]-tri[0]
        if abs(np.linalg.det(base))<1.e-10:
            continue
        x0,y0=np.maximum(0,np.floor(tri.min(0)).astype(int))
        x1,y1=np.minimum(size,np.ceil(tri.max(0)).astype(int))
        if x0>=x1 or y0>=y1:
            continue
        loc=np.mgrid[x0:x1,y0:y1].reshape(2,-1).T
        st=(loc+.5-tri[0])@np.linalg.inv(base)
        bary=np.c_[1-st.sum(1),st]
        inside=bary.min(1)>1.e-8
        for pix,z in zip(loc[inside],bary[inside]@uv[f]-.5):
            x,y=pix
            ix,iy=np.floor(z).astype(int)
            a,b=z-[ix,iy]
            assert 0<=ix<atlas.shape[1]-1 and 0<=iy<atlas.shape[0]-1
            row=np.zeros(len(index))
            material=np.zeros(3)
            for j,t in enumerate((1-b,b)):
                for i,s in enumerate((1-a,a)):
                    v=(ix+i,iy+j)
                    if v in index:
                        row[index[v]]=s*t
                    material+=s*t*decode(atlas[v[1],v[0]])
            if row.sum()<1.e-9:
                continue
            pos=(int(x),int(y))
            rows[pos]=None if pos in rows else (row,material)
    pixels=sorted(k for k,v in rows.items() if v is not None)
    x,y=np.array(pixels).T
    H,M=[np.stack(a) for a in zip(*(rows[k] for k in pixels))]
    # Assume fixed illumination only for this analytic check.
    result=M*(decode(q[y,x])/np.maximum(decode(np.array(1.)),decode(p[y,x]))-1)
    return H,result,(x,y,M,p[y,x])


def run(k,observations=None):
    arm=rays.read(rays.ROOT/'engineering'/('b_'+k+'_001')/'texture/ARMED.json')
    cfg=arm['local_refine']['skin_appearance']
    record,_=source(k)
    keys=np.array([r['texel_top_left'] for r in record['footprint']['proposed']])
    texture={'fresh':rays.ROOT/'vault/INPUT.png','new':rays.SIX/'vault/INPUT.png','holdout':rays.PRIOR/'vault/INPUT.png'}.get(
        k,rays.OLD/'source/primary_001'/k/'texture/TEXTURE.png')
    atlas=rays.rgb(rays.pinned(dict(path=str(texture),sha256=cfg['current_texture_sha256'])))
    h,w=atlas.shape[:2]
    with np.load(rays.pinned(cfg['current_native'])) as m:
        uv=m['uv'].reshape(-1,3,2).astype(float)*[w,-h]+[0,h]
        world=m['world']
        xyz=m['points'].astype(float)@world[:3,:3].T+world[:3,3]
        geometry=(uv,xyz,m['faces'])
    shots=[view(cfg,r,geometry,atlas,keys) for r in ['front','oblique']]
    H,d=[np.vstack(z) for z in list(zip(*shots))[:2]]
    if observations is not None:
        observations.extend(shots)
    s=np.linalg.svd(H,compute_uv=False)
    def count(a):return int(np.linalg.matrix_rank(a))
    # Magnitudes only. A fixed quadratic damping avoids large noise amplification.
    delta=np.linalg.solve(H.T@H+.01*np.eye(len(keys)),H.T@d)
    prior=atlas[keys[:,1],keys[:,0]]
    model=np.rint(encode(decode(prior)+delta)).astype('u1')
    info=dict(texels=len(keys),samples=[len(a[0]) for a in shots],view_rank=[count(a[0]) for a in shots],
              joint_rank=count(H),condition=float(s[0]/s[-1]) if count(H)==len(keys) else None,
              median_samples_weight_over_quarter=float(np.median((H>.25).sum(0))),digest=sha256(model.tobytes()).hexdigest())
    return info,keys,model


if __name__=='__main__':
    locked={k:run(k) for k in KEYS}
    reports={}
    for k,(r,keys,c) in locked.items():
        base,ori=truth(k)
        pred=base.copy()
        pred[keys[:,1],keys[:,0]]=c
        r.update(score_texture(base,pred,ori))
        reports[k]=r
        print(k,r['samples'],r['view_rank'],r['joint_rank'],r['condition'],r['atlas']['after_l1'],r['atlas']['worse_channels'],r['neighbours']['after'],flush=True)
    (here/'SUPPORT.json').write_text(json.dumps(dict(analytic_only=True,production_validated=False,cases=reports),indent=2)+'\n',encoding='utf8',newline='\n')
