"""M. Draw three sites per catalog record under a frozen manifest; reuse the 116 owner."""
from pathlib import Path
import sys,time,secrets
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (HERE,read,save,pin,loaded,verify,need,hashed,verify_sources,sources_lock,BASE,
                   ensure_isolated)
import validation_inputs as prior
import decode
import specimens

TOTAL=18
SEED=19052473


def rows():
    registry=read(HERE/'museum_records.json')
    raw=read(HERE/'museum_sources.json')
    need(len(raw)==len(registry['inputs'])==TOTAL)
    for r,entry in zip(raw,registry['inputs']):
        need(all(r[i]==v for i,v in entry.items()) and registry['filter']=='CC0')
        need(r['museum']==registry['museum'])
        if 'sha256'in r:
            prefix='https://3d-api.si.edu/content/document/3d_package:'+entry['id']+'/'
            need(r['url'].startswith(prefix)and r['url'].endswith('-1024-low.glb'))
    return {r['name']:r for r in raw}


def tools():
    d=prior.code()
    d.update(sources_lock([HERE/'museum_records.json',HERE/'museum_sources.json']))
    return d


def lock(root):
    assets=root/'museum_assets'
    order=rows()
    need(pin(assets/'museum_sources.json')['sha256']==pin(HERE/'museum_sources.json')['sha256'])
    available={}
    for k,q in order.items():
        if not 'sha256'in q:
            continue
        ref=pin(assets/(k+'.glb'))
        need(ref['bytes']==q['bytes'] and ref['sha256']==q['sha256'])
        available[k]=ref
    version=pin(root/'runtime/DEPLOY.json')
    need(loaded(version)['base']==BASE)
    for item in ('installation','blender','package'):
        verify(loaded(version)[item])
    folder=root/'museum'
    folder.mkdir()
    dest=folder/'validation'
    dest.mkdir()
    owner=save(folder/'PRIVATE.json',dict(randomness=secrets.token_hex(32),generation=1))
    need((HERE/'MUSEUM.md').is_file()and (HERE/'museum_plan.py').is_file())
    return save(dest/'SELECTION_LOCK.json',dict(files=tools(),assets=available,order=list(order),
           time_ns=time.time_ns(),cases=TOTAL*3,planned=TOTAL*6,seed=SEED,
           secret_sha256=owner['sha256'],runtime=version))


def specimen(folder,slug,dll):
    # This helper is called only by a dedicated ingestion subprocess.
    # Restore the module attributes after each single record.
    old,orig=prior.sources,decode.entries
    try:
        prior.sources=rows
        return prior.native(folder,slug,dll)
    finally:
        prior.sources=old
        decode.entries=orig


def codes(n):
    return [f'M{site}{n%10}{n//10}v'for site in (1,2,3)]


def selection(root,sha):
    base=root/'museum/validation'
    gate=pin(base/'SELECTION_LOCK.json')
    need(gate['sha256']==sha)
    issued=loaded(gate)
    verify_sources(issued['files'])
    out=base/'specimens'
    out.mkdir()
    dll=decode.bridge(verify(loaded(issued['runtime'])['blender']))
    order=[]
    records={}
    objects={}
    for seq,k in enumerate(issued['order'],1):
        names=codes(seq)
        order.extend(names)
        try:
            need(k in issued['assets'],'no compatible asset obtained')
            verify(issued['assets'][k])
            points,faces,keep,desc=specimen(root/'museum_assets',k,dll)
            objects[k]=desc
            groups,ranks=specimens.candidates(k,points,faces[keep],np.random.default_rng([SEED,seq]))
        except (ValueError,RuntimeError,KeyError,AssertionError,StopIteration,IndexError)as exc:
            reason=type(exc).__name__+' '+str(exc)
            print(k,reason,flush=True)
            for name in names:
                records[name]=dict(source=k,reason=reason)
            continue
        objects[k]['ranks']=ranks
        for row,a in groups:
            name=names[row['site']-1]
            a['raw_faces']=keep[a['raw_faces']].astype('<i4')
            row['raw_face']=int(keep[row['raw_face']])
            need(row['raw_face']==a['raw_faces'][row['face_at_anchor']])
            path=out/(name+'.npz')
            with path.open('xb')as f:
                np.savez_compressed(f,**a)
            records[name]=dict(row,data=pin(path))
        print(k,desc['vertices'],desc['zero'],flush=True)
    need(len(order)==len(records)==TOTAL*3)
    verify_sources(issued['files'])
    return save(out/'SITES.json',dict(lock=gate,sites=records,objects=objects,order=order))


def run(root):
    receipt=lock(root)
    print('selection',receipt,flush=True)
    data=selection(root,receipt['sha256'])
    print('geometry',data,flush=True)
    return prior.record(root/'museum',data['sha256'])


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True)))
