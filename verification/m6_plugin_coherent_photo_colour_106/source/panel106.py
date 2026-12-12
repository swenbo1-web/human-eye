"""Post-lock control only. Separate a blocked expansion witness from all projected seed domains."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from publish106 import *


def clip(segment,axis,sign,bound):
    result=[]
    for a,b in zip(segment,np.roll(segment,-1,axis=0)):
        x=sign*(a[axis]-bound)
        y=sign*(b[axis]-bound)
        if x>=0: result.append(a)
        if (x>=0)!=(y>=0):
            result.append(a+x/(x-y)*(b-a))
    return np.array(result)


def screen(v,points):
    matrix=np.array(v['world_camera'])
    assert v['full_resolution']==[1440,1440]
    return 720.+((points-matrix[:3,3])@matrix[:3,:2])*[1,-1]*1440/v['scale']


def envelopes(item,uv,tris,lo,hi,half,centers):
    result=[]
    for q in sorted(centers):
        x=np.array(q,dtype=float)+.5
        for i in np.where((lo<=x+half).all(1)&(hi>=x-half).all(1))[0]:
            polygon=np.c_[uv[i],tris[i]]
            for axis in (0,1):
                for sign in (1,-1):
                    if len(polygon): polygon=clip(polygon,axis,sign,x[axis]-sign*half)
            if not len(polygon): continue
            boxes={}
            for role,c in item['views'].items():
                qpix=screen(c,polygon[:,2:])
                boxes[role]=[qpix.min(0).tolist(),qpix.max(0).tolist()]
            result.append(dict(xy=q,face=int(i),views=boxes))
    assert {tuple(v['xy']) for v in result}==set(centers)
    return result


def plan(permit):
    gate=read(check(permit['lock']))
    assert gate
    anchors=set(map(tuple,permit['seeds']))
    active=set(map(tuple,permit['estimates']))
    added=active-anchors
    assert anchors and added
    data=read(check(permit['public']))
    item=data[permit['family']]['texture']
    import PIL.Image
    with PIL.Image.open(check(item['colour_source']['current']['image'])) as atlas:
        edge=atlas.size[0]
        assert atlas.size[1]==edge
    eps=edge/(2**20)
    uv,tris=geometry(item,edge)
    lo=uv.min(1)
    hi=uv.max(1)
    guard=1.+eps
    seeds=envelopes(item,uv,tris,lo,hi,guard,anchors)
    pixels={v:np.array([s['views'][v] for s in seeds]) for v in VIEWS}
    corners=np.array([[-1.,-1],[1,-1],[1,1],[-1,1]])
    axes=[np.array(i,dtype=float) for i in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,1),(1,-1))]
    def spot(pos):
        hits=locate(pos,uv,lo,hi)
        if len(hits)!=1: return None
        i,w=hits[0]
        if i in item['protected_faces'] or i not in item['writable_faces']: return None
        return dict(world=(w@tris[i]).tolist(),face=i,uv=pos.tolist(),weights=w.tolist())
    centres=[]
    for a,b in sorted(active):
        point=spot(np.array([a+.5,b+.5]))
        assert point
        centres.append(point['world'])
    projected={role:screen(v,np.array(centres)) for role,v in item['views'].items()}
    for x,y in sorted(added):
        c=np.array([x+.5,y+.5])
        center=spot(c)
        if not center: continue
        for axis in axes:
            if tuple((c-.5+axis).astype(int)) in active: continue
            p=c+.71*axis
            trial=spot(p)
            if not trial: continue
            f=trial['face']
            quad=(trial['world']+np.c_[corners*.000003,np.full(4,.003)]).astype(np.float32).astype(float)
            weights=np.c_[quad[:,:2],np.ones(4)]@np.linalg.inv(np.c_[tris[f][:,:2],np.ones(3)])
            top=weights@uv[f]
            radii=np.abs(top-c)
            if weights.min()<1e-4 or radii.max()>=1.-eps or radii.max(1).min()<=.5+eps: continue
            distances={}
            gaps={}
            for role,v in item['views'].items():
                q=screen(v,quad)
                rect=pixels[role]
                distances[role]=float(np.max(np.maximum(q.min(0)-rect[:,1],rect[:,0]-q.max(0)),axis=1).min())
                gaps[role]=float(np.max(np.maximum(q.min(0)-projected[role],projected[role]-q.max(0)),axis=1).min())
            if min(distances.values())<1/64: continue
            if min(gaps.values())<1/64: continue
            return dict(rule="first lexicographic added texel, axis order in script, +0.71 in each active direction, 0.006 mm square 3 mm in front, strict projected separation from all expanded seed parts",
                        center=center,sample=trial,quad=quad.tolist(),texel=[x,y],axis=axis.tolist(),weight=float(np.prod(1-np.abs(p-c))),
                        projected_uv=top.tolist(),projected_weights=weights.tolist(),seed_clearance_px=distances,
                        half_width=guard,seed_domains=seeds,center_clearance_px=gaps,proposed=len(active),expanded=len(added),initial=len(anchors))


def publish(label):
    if not (VAULT/'CONTROL_INPUT.json').exists():
        lock=pin(ROOT/'FIRST_LOCK.json')
        assert lock['sha256']=='e921d1c9db406ee1186e35e685b5e471fb47a2d4e207f6e4b2e6b405acb63a78'
        entry=read(check(lock))
        source=pin(ROOT/'engineering/b_artec_001/texture/FORECAST.json')
        raw=read(check(source))['value']
        props=raw['footprint']['proposed']
        assert raw['read_only'] and raw['writes']==0 and raw['trial_unused']
        assert len(props)==len({tuple(q['texel_top_left']) for q in props})
        assert all(type(q['hops']) is int and 0<=q['hops']<=2 for q in props)
        assert source['sha256'] in str(entry)
        put(VAULT/'CONTROL_INPUT.json',dict(lock=lock,ordinary=source,public=pin(PREVIOUS/'PUBLIC_002.json'),
            family='cases',seeds=[q['texel_top_left'] for q in props if q['hops']==0],
            estimates=[q['texel_top_left'] for q in props]))
    packet=pin(VAULT/'CONTROL_INPUT.json')
    permit=read(check(packet))
    family=permit['family']
    doc=read(check(permit['public']))
    name='box' if family=='cases' else 'lee_box'
    source=doc[family]['texture']
    planpath=VAULT/'CONTROL_PLAN.json'
    if not planpath.exists(): put(planpath,plan(permit))
    plan_data=read(planpath)
    d=VAULT/label
    d.mkdir()
    asset=copy(source['colour_source']['current']['image'],OUT/label/'session'/'TEXTURE.png')
    public={k:v for k,v in source.items() if k not in ('colour_source','source_gallery','studio')}
    public['colour_source']=dict(current=source['colour_source']['current'])
    restricted(d,dict(current=public,texture=asset,control={q:plan_data[q] for q in ('center','sample','quad')}))
    data=bind(d,source,({name:doc[name]},family,'foreground'),packet)
    print(put(OUT/'CONTROL_EXTRA.json',data))


if __name__=='__main__':
    publish(sys.argv[1])
