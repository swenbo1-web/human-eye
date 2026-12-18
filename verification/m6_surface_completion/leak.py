"""Deliberate assumption violation, on previously scored grids only."""
import time,sys,json
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check, score, oracle as o
from fractions import Fraction as F


def change(truth,mode,sign):
    z=list(truth)
    height=sign*F(9,20)
    if mode=='point':
        z[13]+=round(height*o.UNIT)
    else:
        # A ridge in the first two rows. Both ends and all centre sites are kept.
        for j in (0,1):
            for i in range(2,7):
                z[9*j+i]+=round(o.UNIT*height*(1-F((i-4)**2,9))**2)
    return z


def find(cases):
    import predict,choose,calibration
    rows={}
    for key,(truth,donors,h,mode,sgn) in cases.items():
        z=change(truth,mode,sgn)
        spread=calibration.estimates(z,donors)
        rec=predict.single(dict(z=z,pitch=h,radii=spread),'relative',choose)
        rec.pop('seconds',None)
        rows[key]=dict(radius=spread['relative'],out=rec)
    return rows


def prepare():
    cases={}
    with ZipFile(check.HERE/'trials.zip') as bag:
        for phase in ('dev','head'):
            _,materials,*_=check.read_cases(bag,phase)
            for region,group in sorted(materials.items()):
                blocks=score.charts(group)
                for pos,truth in enumerate(blocks):
                    for mode in ('point','ridge'):
                        for sign in (-1,1):
                            name=f'{phase}/{region}/{pos}/{mode}/{sign}'
                            cases[name]=(truth,blocks[:pos]+blocks[pos+1:],group['pitch'],mode,sign)
    return cases


def verify(cases,rows):
    o.must(rows.keys()==cases.keys())
    counters={}
    examples=[]
    for key,(truth,donors,h,mode,sgn) in cases.items():
        k=key.split('/')[0]+'/'+mode
        panel=counters.setdefault(k,Counter())
        z=change(truth,mode,sgn)
        r,rec=rows[key]['radius'],rows[key]['out']
        o.must(r==score.radii(donors+[z])[0][8]['relative'])
        o.must(all(z[i]==truth[i]for i in o.I))
        o.validate(dict(radius=r,z=z,pitch=h),rec)
        panel[rec['result']]+=1
        if rec['result']=='construct':
            v=rec['move']
            panel['formerly_healthy']+=sum(a!=0 for a in v)
            examples.append((max(map(abs,v)),key))
    return dict(counts=counters,largest=sorted(examples,reverse=True)[:5])


if __name__=='__main__':
    import gzip
    a=time.perf_counter()
    cases=prepare()
    if len(sys.argv)>1:
        sys.path.insert(1,sys.argv[1])
        results=find(cases)
        raw=json.dumps(results,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
        with open(sys.argv[2],'xb')as f:
            f.write(gzip.compress(raw,mtime=0))
    else:
        raw=gzip.decompress((check.HERE/'stress.json.gz').read_bytes())
        results=json.loads(raw)
    print(len(results),verify(cases,results))
    print('elapsed',time.perf_counter()-a)
