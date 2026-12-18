"""Hold the original heights out of the consumption process; store source pins."""
import os, sys, json, hashlib, time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import plate as p
import sheets, calibration as cal


def plans(label):
    if label=='dev':
        return sheets.shapes()
    i,j = p.XY[p.IN].T
    def bulb(x,y):
        return np.maximum(0.,1-x*x-y*y)**2
    # One broad asymmetric defect and one smaller rotated defect.
    wide = (np.maximum(1-(i/3.)**2,0)*np.maximum(1-(j/3.)**2,0))**2*(1-.1*i+.055*j)
    shift = bulb(((i-.75)*.8+(j+.55)*.6)/2.0,((j+.55)*.8-(i-.75)*.6)/1.65)
    dual = bulb((i+1.)/1.6,(j-.4)/2.4)-.75*bulb((i-1.)/1.55,(j+.65)/1.8)
    shapes = dict(control=np.zeros(25,np.int64))
    for name,weight,peak in [('wide',wide,.89),('shift',shift,.68),('mixed',dual,.79)]:
        v = np.rint(weight*(peak/max(abs(weight)))*p.TICK).astype(np.int64)
        shapes[name+'Up'] = v
        shapes[name+'Down'] = -v
    return shapes


def record(qid,case,seq,h,curr,radii,records,labels):
    i = hashlib.sha256(p.encode([seq,qid,case])).hexdigest()[:20]
    p.require(i not in records)
    p.check_grid(curr)
    records[i] = dict(z=curr,pitch=h,radii=radii)
    labels[i] = [qid,seq,case]


def blocks(material,loc,label):
    currents = {}
    labels = {}
    moves = plans(label)
    for name,entry in material.items():
        blocks = sheets.separate(entry['heights'])
        for i,base in enumerate(blocks):
            donors = blocks[:i]+blocks[i+1:]
            for case,v in moves.items():
                values = np.array(base)
                values[p.IN] += v
                now = values.tolist()
                # The source height graph is only used to produce the test and donor holes.
                # The consumer sees the current case and its four numbers, no answer key.
                if case=='control':
                    radii = cal.estimates(now,donors)
                else:
                    p.require(case.endswith(('Up','Down')))
                    p.require(cal.external(now)==cal.external(base))
                record(name,case,i,entry['pitch'],now,radii,currents,labels)
    return dict(cases=len(currents),jobs=p.save(loc/'TASKS.json',currents),
                key=p.save(loc/'KEYS.json',labels),cases_per_window=len(moves))


def models(root,loc,capture):
    reg = p.read(HERE/'heads.json')
    heads = p.read(root/'registrations_001/HEADS.json',reg['observed_sha256'])
    bundle = p.read(capture/'CAPTURE.json')
    status,tables = {},{}
    for id,row in sorted(bundle['items'].items()):
        head = id.split('_')[0]
        hh = heads[head]
        if row['state']=='obtained':
            src = capture/(id+'.npz')
            p.require(p.digest(src.read_bytes())==row['array'])
            with np.load(src,allow_pickle=False)as f:
                xyz = (f['positions'].astype(float)-hh['center'])*1000.
                xyz = xyz[:,(0,2,1)]*[1,1,-1]
                tri = f['triangles']
        for label,at in zip(reg['types'],reg['locations'][head],strict=True):
            grid = ((np.array(at,dtype=float)-256)*[1,-1])*(hh['span']*1000./512.)
            for h in reg['pitch_mm']:
                case = f'{id}_{label}_{h}'
                if row['state']!='obtained':
                    status[case] = row
                    continue
                stage,ns = sheets.ray_block(xyz,tri,grid,h)
                status[case] = stage
                if ns is not None:
                    tables[case] = dict(**ns,pitch=h,id=id,center=grid.tolist())
    return status,tables


def build(root,loc,kind,source,expected):
    loc.mkdir()
    if kind=='dev':
        ready=p.read(source/'READY.json',expected)
        status=p.read(source/'STATUS.json',ready['status'])
        tables=p.read(source/'SAMPLES.json',ready['raw'])
        summary=dict(status=ready['status'],samples=ready['raw'])
    else:
        p.require(kind=='heads')
        p.read(source/'CAPTURE.json',expected)
        status,tables = models(root,loc,source)
        summary=dict(status=p.save(loc/'STATUS.json',status),samples=p.save(loc/'SAMPLES.json',tables))
    stat = blocks(tables,loc,kind)
    summary.update(obtained=len(tables),planned=len(status),kind=kind,source=expected,**stat)
    print(summary,flush=True)
    print(p.save(loc/'INPUTS.json',summary))


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve(strict=True)
    tag,kind,src,expected=sys.argv[2:]
    build(root,root/tag,kind,root/src,expected)
