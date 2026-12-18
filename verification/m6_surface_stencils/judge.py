"""Separate audit of the delivered wire, coverage and numerical suggestions."""
from pathlib import Path
import gzip,hashlib,json,itertools,sys,math
from fractions import Fraction as F
from collections import Counter, defaultdict
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import crosscheck as g
from crosscheck import demand,MM,EPS

LOCK='93e4544dde6aefaab75b8cd63e404809947e97d7044038707bad0e0d5a2897d4'
PINS={
    'dev':('dev_001','probe_001','f2f4ec4afec2daf5f02671ba58970f36eb8415eea7a16cb88a6325c298875da9',
           '77dd4a19aaa0989a820402aac4be1c71c10e86baa4f5cc93b952fc1cdd6739df'),
    'transfer':('transfer_sites_001','transfer_001','5b0a52535db5a4bcf259eb97ca04d75a1c29b099f9fc1e1c944d58aba5a70741',
                'f77b2bbea27ca41334f273b0f069dd27b7f700f36b1605ec25f9e2300d62e8a4')}
RADII={'adaptive':F(29927,1092),'fixed4':1+F(2576169,24640),
       'fixed8':1+F(1538258974,136367751),'unassisted':None}
COST={'adaptive':1,'fixed4':4,'fixed8':8,'unassisted':0}


def square(n):
    return [(x,y)for y in range(-n,n+1) for x in range(-n,n+1)]


ALL=square(4)
INNER=square(2)
RIM=[p for p in ALL if p not in INNER]
EXTRA=set(square(8))-set(ALL)


def valid(p,pin=None):
    data=p.read_bytes()
    demand(pin is None or hashlib.sha256(data).hexdigest()==pin,p.name)
    return data


def load(p,pin=None):
    return json.loads(valid(p,pin))


def save(p,tree):
    b=(json.dumps(tree,allow_nan=False,sort_keys=True,separators=(',',':'))+'\n').encode()
    with p.open('xb')as f:
        f.write(b)
    return hashlib.sha256(b).hexdigest()


def raw(rows):
    return {p:g.coord(rows[y+8,x+8])for p in square(8) for x,y in [p]}


def raw_grid(z,parent):
    """Propagate oriented children along rows. No distance labels."""
    a,b,c,d=z['ids'][z['offset'][parent]:z['offset'][parent+1]].tolist()
    kids=np.flatnonzero(z['labels']==parent)
    demand(len(kids)==256)
    sides={}
    start=[]
    for j in kids:
        v=z['faces'][j].tolist()
        for s in range(4):
            q=v[s:]+v[:s]
            demand(tuple(q[:2])not in sides)
            sides[tuple(q[:2])]=(q,j)
            if q[0]==a:
                start.append(q[:2])
    demand(len(start)==1)
    out=np.full((17,17),-1,dtype=np.int64)
    rec=np.full((16,16),-1,dtype=np.int64)
    out[0,:2]=start[0]
    for y in range(16):
        for x in range(16):
            if x:
                u,w=out[y+1,x],out[y,x]
                f,j=sides[u,w]
                v=f[1:]+f[:1]
            else:
                v,j=sides[tuple(out[y,:2])]
            rec[y,x]=j
            for t,i,k in zip(v,[y,y,y+1,y+1],[x,x+1,x+1,x]):
                demand(out[i,k]in(-1,t))
                out[i,k]=t
    demand(out[0,16]==b and out[16,16]==c and out[16,0]==d and
           np.unique(out).size==289 and np.array_equal(np.sort(rec.ravel()),kids))
    return out,rec


def archive(root,group):
    name,rawname,pin,_=PINS[group]
    meta=load(root/name/'FROZEN.json',pin)
    return {row['name']:row for row in load(root/rawname/'SOURCE.json',meta['source'])['rows']}


def geometry(root,group,model):
    src=archive(root,group)[model]
    demand(src['type']=='CATMULL_CLARK'and src['limit']and src['level']==4 and src['quality']==6)
    p=root/PINS[group][1]/src['mesh']
    valid(p,src['file'])
    with np.load(p,allow_pickle=False)as z:
        return dict(z)


def decode(res,method,seal,src,versions):
    folder=res/method
    closing=load(folder/'CLOSED.json',seal)
    demand(closing['exit']==0 and closing['method']==method)
    start=load(folder/'START.json',closing['request'])
    demand(start==dict(method=method,input=src,source=versions))
    steps=load(folder/'SPANS.json',closing['slots'])
    answers=json.loads(gzip.decompress(valid(folder/'OUTPUT.gz',closing['output'])))
    packet=gzip.decompress(valid(folder/'WIRE.gz',closing['wire'])).splitlines()
    demand(packet[0]==b'<"ready"' and len(packet)==closing['stdout_lines'])
    def one(i,who):
        demand(packet[i][:1]==who)
        return json.loads(packet[i][1:])
    prev=1
    cases={}
    cost=0
    for k,i,first,end in steps:
        demand(i==prev and i<first<=end and k not in cases)
        ring=one(i,b'>')
        demand(len(ring)==56 and all(type(q)is int for q in ring))
        extra={}
        j=i+1
        while j+1<first:
            ask=one(j,b'<')
            p=tuple(ask['measure'])
            demand(len(ask)==1 and p in EXTRA and p not in extra)
            extra[p]=one(j+1,b'>')
            j+=2
        survey=one(j,b'<')
        demand(j+1==first and answers[k]['survey']==survey and
               list(map(tuple,survey['traces']))==list(extra))
        demand(len(extra)<=COST[method] if method=='adaptive' else len(extra)==COST[method])
        cost+=len(extra)
        points=action=None
        if method=='adaptive':
            demand(first+2==end)
            rows=one(first,b'>')
            demand(len(rows)==81 and all(len(v)==3 and all(type(z)is int for z in v)for v in rows))
            points=dict(zip(ALL,map(tuple,rows)))
            action=one(first+1,b'<')
            demand(answers[k]==dict(survey=survey,**action))
        else:
            demand(first==end and answers[k]=={'survey':survey})
        cases[k]=dict(ring=dict(zip(RIM,ring)),survey=survey,
                      probes=extra,points=points,decision=action)
        prev=end
    demand(prev==len(packet) and len(steps)==closing['cases']==len(answers)
           and cost==closing['probes'])
    return cases,closing


def check_read(method,row,truth,points):
    demand(row['ring']=={p:points[p][2]for p in RIM})
    demand(all(truth[p][2]==val and type(val)is int for p,val in row['probes'].items()))
    s=row['survey']
    n=len(row['probes'])
    demand(len(s['height'])==25 and len(s['limits'])==81 and s['coverage']['witness'])
    d=F(0)
    w=F(0)
    bounds=dict(zip(ALL,map(tuple,s['limits'])))
    demand(all(a<=truth[p][2]<=b for p,(a,b)in bounds.items()),'envelope')
    for p,(a,b,c,t)in zip(INNER,s['height']):
        lo,hi=F(a,b),F(c,t)
        demand(lo<=truth[p][2]<=hi and bounds[p]==(math.floor(lo),math.ceil(hi)),method)
        d=max(d,abs((hi+lo)/2-truth[p][2]))
        w=max(w,(hi-lo)/2)
    if RADII[method] is not None:
        demand(w<=EPS*RADII[method],method+' radius')
    return dict(reads=n,reason=s['reason'],max_error=float(d/MM),
                max_radius=float(w/MM),ns=s['elapsed']),bounds


def archives(root,group,full):
    cfg=load(root/'TRANSFER_LOCK.json',LOCK)
    versions=cfg['versions']
    for file,dig in cfg['research'].items():
        valid(HERE/file,dig)
    a,b,c,d=PINS[group]
    src=root/a
    res=root/(group+'_read_001')
    meta=load(src/'FROZEN.json',c)
    reg=load(src/'REGISTRATION.json',meta['registry'])
    keys=load(src/'PRIVATE.json',meta['key'])
    valid(src/'CLEAN.npz',meta['cells'])
    with np.load(src/'CLEAN.npz',allow_pickle=False)as f:
        healthy=dict(f)
    seals=load(res/'SEALED.json',d)
    demand(len(healthy)*8==len(keys)==meta['cases']and set(seals)==set(COST))
    bank={}
    durations={}
    for name,seal in seals.items():
        bank[name],close=decode(res,name,seal,c,versions)
        durations[name]=close['seconds']
        demand(set(bank[name])==set(keys))
    expected=set()
    for label,r in reg.items():
        for region in ['forehead','cheek','lower_lid']:
            selected=sorted((v['distance_px'],v['parent'])for v in r['nearby']
                            if v['status']in ('used','pool')and v['region']==region)
            demand(len(selected)==r['regions'][region])
            for dist,j in selected[:8]:
                demand(0<=dist<=60)
                expected.add(label+'_'+region+'_'+str(j))
    demand(set(healthy)==expected)
    if full:
        for name,info in archive(root,group).items():
            data=geometry(root,group,name)
            for uid,values in healthy.items():
                if not uid.startswith(name+'_'):
                    continue
                demand(not any(info['crease'].values()))
                grid,_=raw_grid(data,int(uid.split('_')[-1]))
                demand(data['xyz'][grid].tobytes()==values.tobytes(),uid)
    return meta,reg,keys,healthy,bank,durations


def inspect(root,group,full):
    meta,reg,keys,healthy,bank,durations=archives(root,group,full)
    results={}
    surfaces={}
    kinds=['clean','rim','alias','wide','alias_wide','offset','opposed','low']
    truth={}
    for name,data in healthy.items():
        truth[name]=raw(data)
        tests=g.sensor(truth[name])
        demand(all(test for test,x in tests),(name,tests))
        surfaces[name]=[x for _,x in tests]
    histogram=Counter()
    for k,(uid,kind,rotation,sign)in keys.items():
        demand(k==hashlib.sha256(json.dumps([uid,kind,rotation,sign]).encode()).hexdigest()[:20])
        demand(kind in kinds and sign in (-1,1))
        z=truth[uid]
        row=bank['adaptive'][k]
        u=row['points']
        demand(all(u[p][:2]==z[p][:2]for p in ALL))
        delta={p:u[p][2]-z[p][2]for p in ALL}
        faulty={p for p in RIM if delta[p]}
        core={p for p in INNER if delta[p]}
        demand(bool(core)==(kind not in kinds[:3])and
               bool(faulty)==(kind in ('alias','alias_wide','rim')))
        allowed=[i for i in range(4)if all((x<=-3,y<=-3,x>=3,y>=3)[i]for x,y in faulty)]
        demand(allowed)
        scores={}
        for method in bank:
            used=bank[method][k]
            scores[method],limits=check_read(method,used,z,u)
            demand(set(allowed)<=set(used['survey']['coverage']['possible']))
            if method=='adaptive':
                scope=limits
        decision=row['decision']
        trial=decision['plan']
        evidence=g.action(z,u,scope,trial)
        status=trial['status']
        if status=='no_certain_change':
            demand(all(scope[p][0]<=u[p][2]<=scope[p][1]for p in INNER))
        elif status=='candidate':
            demand(core)
        else:
            demand(status in ('unresolved','excluded_by_area'))
        assumed=trial.get('route')
        if assumed=='direct' and status=='candidate':
            label='direct'
        elif assumed=='held':
            label='held'
        else:
            label=status
        histogram[kind,label]+=1
        results[k]=dict(uid=uid,kind=kind,evidence=evidence,route=label,damaged=len(core),
                        rim=len(faulty),cost_ns=decision['elapsed'],read=scores,
                        stages=trial.get('scale'),peak_mm=trial.get('peak_mm'),sum_mm=trial.get('total_mm'))
    demand(histogram.total()==len(results)==8*len(healthy))
    for uid in truth:
        demand(sorted(t['kind']for t in results.values()if t['uid']==uid)==sorted(kinds))
    print(group,meta['eligible'],'/',meta['planned'],'heads',len(reg),
          'max surface residual',np.max(list(surfaces.values()),axis=0).tolist())
    total={}
    for name in bank:
        allrows=[item['read'][name]for item in results.values()]
        total[name]=dict(calls=len(allrows),probes=sum(r['reads']for r in allrows),
                radius_mm=max(r['max_radius']for r in allrows),
                error_mm=max(r['max_error']for r in allrows),
                median_ms=float(np.median([r['ns']for r in allrows]))/1e6,
                worker_seconds=durations[name])
        print(name,total[name])
    count={q:dict(Counter(t['route']for t in results.values()if t['kind']==q))for q in kinds}
    print(count)
    return dict(cases=results,sources=surfaces,summary=total,actions=count)


if __name__=='__main__':
    root=Path(sys.argv[1])
    table={k:inspect(root,k,'--dense'in sys.argv)for k in PINS}
    if '--create'in sys.argv:
        print(save(root/'SCORES_001.json',table))
    else:
        demand(table==load(root/'SCORES_001.json'))
        print('original decisions independently reproduced')
