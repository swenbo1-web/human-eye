"""Independent replay of alternative plan selection and negative certificates."""
from pathlib import Path
import sys,time,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,read,pin,ensure_isolated
import prospect_protocol as pc
import audit_fast
import screen_gate
from proof_io import unbox

DEV='a55f4a64119e52165716c6f5100edaf2652e7e788ce38641376679bd520299ec'


def admissible(j):
    v={int(i)for f in j.actual_faces for i in j.tri[f]
       if j.moving[i] and j.demand[i]>.03}
    return sorted(v)


from audit_fast import SPACE,F,lcm,ceil,floor,Counter,H,R


class Alternates(audit_fast.Exact):
    """Original audit branch is bound to the central choice. Also bind the alternate members."""
    def __init__(self,j,ids):
        self.faces=audit_fast.double_check(j,pc.window(j))
        need(len(set(ids))==len(ids)==len(pc.window(j))and set(ids)<=set(admissible(j)))
        keys=set(i for t in self.faces.values()for i in t)
        self.bits={p:b for b,p in enumerate(ids)}
        need(0<len(self.bits)<=16 and set(ids)<=keys)
        self.sign=j.sign
        self.l=L=125*lcm(SPACE,*(F(float(a)).denominator for i in keys for a in (*j.xyz[i],j.target[i,2])))
        scaled=lambda a: F(float(a))*1000*L
        def z(a):
            v=scaled(a)
            need(v.denominator==1)
            return int(v)
        self.p={i:tuple(map(z,j.xyz[i]))for i in keys}
        self.d={i:(z(j.target[i,2])-self.p[i][-1])*j.sign for i in keys}
        self.basics=Counter()
        need(min(self.d.values())>=0)
        self.ranges={}
        for i in ids:
            center=F(float(j.target[i,2]))
            low=ceil((center-(H-R)/1000)*SPACE)
            high=floor((center+(H-R)/1000)*SPACE)
            ticks=list(range(low,high+1))
            need(len(ticks)>=4 and ticks==pc.ps.alphabet(j,i))
            step=sorted(j.sign*(F(a,SPACE)-center)*1000 for a in ticks)
            need(all(-H<=a-R<a+R<=H for a in step))
            half=len(step)//2
            # The most favorable response endpoint in either half, followed
            # by the unfavorable +/- measurement half-width.
            self.ranges[i]=[(u[0]+R,u[-1]-R)for u in (step[:half],step[half:])]
        self.caps={int(v):min(F(3,5),F(self.d[v],L)+(H-2*R if v in ids else -H))for v in j.free}
        need(len(self.caps)>0 and min(self.caps.values())>0)
        self.cache={}

def exact(j,ids,v):
    receipt=v['receipt']
    proof=screen_gate.replay(j,ids,receipt)
    need(proof['outcome']==v['outcome']and proof['bound_pm']==v['bound_pm'])
    if proof['outcome']==screen_gate.DEFER:
        need(receipt is None)
        return None
    need(proof['outcome']==screen_gate.SKIP)
    level=Alternates(j,ids).verdict(receipt)
    need(math.ceil(level*10**9)==v['bound_pm']<=21000000)
    return v['bound_pm']


def verify(j,first,q):
    ids=admissible(j)
    near=pc.window(j)
    need(set(near)<=set(ids)and q['initial']==near and len(ids)==q['count'])
    limit=exact(j,near,first)
    need(limit is not None and limit==q['bound_pm'])
    required=len(near)
    done=[]
    proposed=None
    if len(ids)>required:
        search=q['search']
        alternative=search['sensitivity']
        items=alternative['steps']
        need(items[-1]['chosen']==alternative['ids']and len(items)<=6)
        for a,b in zip(items,items[1:]):
            need(len(set(a['chosen'])-set(b['chosen']))==1)
        weight=dict(search['cost_weights'])
        need(set(weight)<=set(ids))
        rank=sorted(ids,key=lambda i:(-round(weight.get(i,0.),8),
                     float(pc.np.linalg.norm(j.mm[i,:2])),i))[:required]
        labels=[]
        for v in [alternative['ids'],rank,*alternative['initial'][1:]]:
            h=sorted(set(v))
            need(all(type(x)is int for x in h)and len(h)==required and set(h)<=set(ids))
            if h!=sorted(near)and h not in labels:
                labels.append(h)
        scores=q['scores']
        need(labels==q['plans'] and len(labels)==len(scores))
        def key(i):
            y=scores[i]
            need(len(y)==8 and all(math.isfinite(x)for x in y))
            point=sum(x>.022 for x in y)
            utility=sum(min(.026,max(0.,x)) for x in y)+.001*point
            return -round(utility,8),-point,i
        order=sorted(range(len(scores)),key=key)
        need(q['order']==order)
        for z,i in enumerate(order):
            test=q['checked'][z]
            v=exact(j,labels[i],test)
            done.append(v)
            if v is None:
                proposed=labels[i]
                break
    else:
        need(not q['plans']and not q['scores'])
    need(len(done)==len(q['checked'])and proposed==q['proposed'])
    return dict(alternatives=len(q['plans']),certified=done,initial_pm=limit,proposed=proposed)


def development():
    import verify_after as va
    a,jobs,notes=va.inputs()
    f=va.after.vr
    assets=audit_fast.unpack(HERE/'fast.json.gz',f.FAST)
    archive=unbox(HERE/'relocate.json.gz',DEV)
    need(archive['prior']==f.FAST and set(archive['cases'])==set(assets['stopped']))
    out={}
    for key,row in archive['cases'].items():
        j,t,tag=jobs[key]
        need(tag=='foreclosed')
        v=verify(j,assets['records'][key],row['plan'])
        if v['proposed'] is None:
            need(row['test']is None)
        else:
            z=row['test']
            answers=va.after.readings(j,t)
            need(z['locations']==v['proposed'])
            v['result']=va.ticked(j,t,z,{i:answers[i]for i in v['proposed']})
            need(v['result']['status']==z['status'])
        out[key]=v
    return dict(digest=DEV,cases=out)


if __name__=='__main__':
    ensure_isolated()
    q=development()
    print([k for k,v in q['cases'].items() if v.get('result',{}).get('status')=='constructed'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),q))
