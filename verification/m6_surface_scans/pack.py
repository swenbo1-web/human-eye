"""Build portable, path-free verification records. Not part of measurement or selection.

Only derived, untextured, source-identified normalized charts go in the
compressed file. Current and target poses are original binary32 values in
metres. Raw captures, images and Blender assets stay on the research host.
"""
import base64
import gzip
from pathlib import Path
import sys
import re
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,read,loaded,save,verify,need,pin,HERE,hashed,encoded
import paired_inputs as pi
import bench
import cross_measure
import scope_shift as ss


def subset(r,*fields):
    return {k:r[k]for k in fields if k in r}


def portable(p):
    """An out-of-band digest is a locator only. Never follow a path from a portable file."""
    if type(p)==list:
        return [portable(q)for q in p]
    if type(p)==dict:
        if set(p)=={'path','bytes','sha256'}:
            return subset(p,'bytes','sha256')
        return {k:portable(q)for k,q in p.items()}
    return p


def frame(a,kind):
    raw=a.astype(kind).tobytes()
    need(np.array_equal(a,a.astype(kind)))
    return dict(data=base64.b64encode(raw).decode('ascii'),sha256=hashed(raw))


def change(j,v):
    src=j.xyz[:,2].astype('<f4')
    need(np.array_equal(v,v.astype('<f4')))
    arr=v.astype('<f4')
    idx=np.flatnonzero(src.view('<u4')!=arr.view('<u4'))
    return dict(positions=idx.tolist(),z=frame(arr[idx],'<f4'),sha256=hashed(arr.tobytes()))


def surface(j,origin):
    return dict(xyz=frame(j.xyz,'<f4'),tri=frame(j.tri,'<i4'),
                anchor=[int(j.anchor[0]),j.anchor[1].tolist()],origin=origin,targets={})


def add_target(scene,name,j,request):
    data=dict(active=np.flatnonzero(j.moving).tolist(),footprint=j.support.tolist(),
              sign=j.sign,depth=change(j,j.target[:,2]),scope=request)
    need(scene["xyz"]==frame(j.xyz,'<f4') and scene["tri"]==frame(j.tri,'<i4'))
    need(scene["anchor"]==[int(j.anchor[0]),j.anchor[1].tolist()])
    if name in scene["targets"]:
        need(data==scene['targets'][name])
    else:
        scene['targets'][name]=data
    return data


def motion(j,p,expected):
    y=ss.read_keys(dict(keys=p,D=expected),j)
    return change(j,y)


def single(root):
    samples={}
    jobs={}
    for k in sorted(pi.index(root)):
        axis=pi.targets(root,k)
        targets={v:t for t,v in axis.items()}
        if k[0] in 'GH':
            targets.update(split="split",smooth="smooth")
        at=cross_measure.active_points(cross_measure.measured(k,root))[2]
        place=jobs[k]={}
        for option,tag in targets.items():
            j,y,data=pi.retrieve(root,k,option)
            if k not in samples:
                samples[k]=surface(j,dict(default=axis and targets['base']))
            prior,_=pi.on_file(root,k,option)
            cell=add_target(samples[k],tag,j,prior['request'])
            place[tag]=j
            cell.update(key=change(j,y),evidence=subset(data,'visibility','proof','money','can_reach','accepted'))
            if 'A' in prior:
                j0,q=bench.reopen(prior,at)
                need(np.array_equal(j0.free,j.free) and (set('ABE')<=set(q)<=set('ABE')|{'old_jump'}))
                cell["compare"]={n:dict(motion=change(j,q[n]),fallback=prior[n].get('fallback'),
                                      endpoint=prior[n].get('endpoint')) for n in 'ABE'}
                cell.update(dual=prior["multipliers"],size=prior["A"]["step"],lower=prior["lower"])
        print('packed',k,len(place),flush=True)
    return samples,jobs


def pair(j,d,field='motion'):
    r=subset(d,'classification','per_target','verified_mm','upper','charges','mixture','visibility')
    r['motion']=motion(j,d[field],d["state"])
    return r


def variation(j,d):
    note=subset(d,'status','variation','visibility')
    if d['status']=='excluded':
        note['dual']=subset(d['dual'],'price','upper')
    if d["status"]=='constructed':
        note.update(key=motion(j,d["saved_numeric"],d['generation']['state']),support=d['energy']['support'])
    return note


def query(j,t):
    probe=subset(t,"status","edge","visibility","certificate")
    if t["status"]=='constructed':
        probe.update(key=motion(j,t["key"],t["generation"]["state"]),
                     support=t["wider_energy"]["support"])
    return probe


def combine(root,world,cache):
    def get(name):
        return read(root/name/'RESULTS.json')["cases"]
    rows=read(root/'common01/DECISIONS.json')['cases']
    extra=read(root/'inner128/RESOLUTION.json')['cases']
    mix,wide,relative,zoom,prec,questions,last=map(get,('mix01','coherent01','relative01',
                          'bracket01','precision01','questions01','questions02'))
    out={}
    for k,p in sorted(rows.items()):
        r=loaded(p)
        if r['status']=='source_unavailable':
            out[k]=dict(status=r['status'])
            continue
        site=k.split('-')[0]
        names=[(world[site]['origin']['default']if t=='base'else t)
                  for t in (r['left_hypothesis'],r['right_hypothesis'])]
        j=cache[site][names[0]]
        chosen=loaded(extra[k]) if k in extra else r
        actual=chosen["classification"]if k in extra else r["status"]
        entry=out[k]=dict(status=actual,targets=names,source=p,agreement=pair(j,chosen))
        if k in extra:
            entry.update(original=pair(j,r),refined=extra[k])
        if k not in mix:
            continue
        entry["box"]=subset(loaded(mix[k]),"charges","upper","at_prior")
        values={s:variation(j,loaded(f))for s,f in wide[k].items()}
        if k in relative:
            row=loaded(relative[k])
            values[row['r']].update(relative=subset(row,"prices","upper"),status=row["status"])
        z=loaded(zoom[k])
        entry["limits"]=subset(z,"included","excluded","unknown")
        for s,f in z["queries"].items():
            need(s not in values)
            values[s]=variation(j,loaded(f))
        entry["grid"]=values
        if k in prec:
            v=loaded(prec[k])
            entry["extended"]=dict(subset(v,"z_m","proof","price","status","r","rounded","real_upper"),
                   unencoded=subset(v["dual"],"price","upper"))
        if k in questions:
            row=loaded(questions[k])
            log=[query(j,t)for t in row["probes"]]
            for t in log:
                if t['status']=='unknown':
                    fix=loaded(last[k+'-'+'-'.join(map(str,t["edge"]))])
                    need(fix["status"]=='excluded' and fix['edge']==t['edge'])
                    t['alternate']=subset(fix['dual'],'price','upper')
            section=entry["census"]=dict(edges=row['edges'],log=log,feasible=row['feasible'])
            if "triangle" in row:
                section["triangle"]=query(j,row['triangle'])
    return out


def export(path,value):
    data=encoded(portable(value))
    need(not re.search(rb'(?i)[a-z]:[/\\]|/users/|/home/|administrator|credential|personal.access|password|bearer |\\u0000',data),
         "nonportable payload")
    blob=gzip.compress(data,compresslevel=9,mtime=0)
    blob=blob[:9]+b'\xff'+blob[10:]  # fixed gzip OS byte
    if path.exists():
        need(path.read_bytes()==blob)
    else:
        with path.open('xb')as f:
            f.write(blob)
    print(pin(path),flush=True)


def prior(root,dest):
    worlds,cache=single(root)
    joint=combine(root,worlds,cache)
    export(dest,dict(schema=1,worlds=worlds,pairs=joint,units='metres'))


if __name__=='__main__':
    ensure_isolated()
    prior(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve())
