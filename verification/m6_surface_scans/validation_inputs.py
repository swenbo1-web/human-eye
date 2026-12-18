"""Prospective sampling and isolated measurements of the eleven NMAH records."""
from pathlib import Path
import sys
import time
from urllib.request import urlopen
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (save,pin,loaded,verify,read,need,sources_lock,verify_sources,ensure_isolated,
                   HERE,GEN,HOST,HARNESS,BASE,hashed)
import lab
import specimens
import decode


def sources():
    items=read(HERE/'validation_sources.json')
    need(len(items)==11 and len({item['id'] for item in items})==11)
    for item in items:
        need(item['name'].replace('_','').isalnum())
        uri='https://3d-api.si.edu/content/document/3d_package:'+item['id']+'/'
        need(item['url'].startswith(uri)and item['url'].endswith('-1024-low.glb'))
    return {item['name']:item for item in items}


def fetch(root):
    dest=root/'validation_inputs'
    dest.mkdir(exist_ok=True)
    for slug,item in sources().items():
        if 'sha256'not in item:
            continue
        place=dest/(slug+'.glb')
        if not place.exists():
            with urlopen(item["url"],timeout=90)as f:
                payload=f.read(item['bytes']+1)
            need(len(payload)==item['bytes']and hashed(payload)==item['sha256'])
            with place.open('xb')as f:
                f.write(payload)
        need(pin(place)['sha256']==item["sha256"])


def code():
    frozen=list(HERE.glob('*.py'))+list(HERE.glob("*.md"))+[HERE/'validation_sources.json']
    frozen.extend((GEN/"generate.py",HOST/"live.py",HOST/"build_kit.py"))
    frozen.extend(HARNESS.glob("*.py"))
    return sources_lock(frozen)


def lock(root):
    dest=root/'validation'
    dest.mkdir()
    assets={}
    for name,r in sources().items():
        if 'sha256'not in r:
            continue
        data=pin(root/'validation_inputs'/(name+'.glb'))
        need(data['sha256']==r['sha256']and data['bytes']==r['bytes'])
        assets[name]=data
    runtime=pin(root/'runtime/DEPLOY.json')
    need(loaded(runtime)["base"]==BASE)
    for what in ('installation','blender','package'):
        verify(loaded(runtime)[what])
    return save(dest/"SELECTION_LOCK.json",dict(assets=assets,order=list(sources()),seed=17307151,
        runtime=runtime,files=code(),started_ns=time.time_ns(),cases=33,comparisons=66))


def native(folder,slug,dll):
    item=sources()[slug]
    payload,pos,idx,_=decode.parse((folder/(slug+'.glb')).read_bytes())
    handle=dll.decoderCreate()
    need(handle)
    try:
        need(dll.decoderDecode(handle,payload,len(payload)))
        nv,nf=dll.decoderGetVertexCount(handle),dll.decoderGetIndexCount(handle)
    finally:
        dll.decoderRelease(handle)
    need(3<=nv<160000 and nf==idx['count']and nf%3==0)
    original=decode.parse
    def actual(data):
        body,v,i,k=original(data)
        need(hashed(data)==item['sha256']and v==pos)
        return body,dict(v,count=nv),i,k
    decode.parse=actual
    decode.entries=sources
    try:
        xyz,t=decode.get_mesh(folder,slug,dll)
    finally:
        decode.parse=original
    v=xyz.astype(float)
    a,b,c=v[t].transpose(1,0,2)
    keep=np.flatnonzero(np.any(np.cross(b-a,c-a)!=0.,axis=1))
    return v,t,keep,dict(accessor=pos['count'],vertices=nv,triangles=int(len(t)),zero=len(t)-len(keep),
                          face_map=hashed(keep.astype('<i4').tobytes()))


def label(source,site):
    return f"L{site}{source:02d}v"


def prepare(root,sha):
    dest=root/'validation'
    start=pin(dest/"SELECTION_LOCK.json")
    need(start['sha256']==sha)
    plan=loaded(start)
    verify_sources(plan['files'])
    output=dest/"specimens"
    output.mkdir()
    decoder=decode.bridge(verify(loaded(plan["runtime"])['blender']))
    locations={}
    objects={}
    order=[]
    for idx,slug in enumerate(plan["order"],1):
        codes=[label(idx,i) for i in (1,2,3)]
        order.extend(codes)
        try:
            need(slug in plan['assets'],"source_unavailable")
            verify(plan["assets"][slug])
            v,t,keep,info=native(root/'validation_inputs',slug,decoder)
            objects[slug]=info
            groups,rank=specimens.candidates(slug,v,t[keep],np.random.default_rng([plan['seed'],idx]))
        except (ValueError,RuntimeError,AssertionError,KeyError,StopIteration) as e:
            for code in codes:
                locations[code]=dict(source=slug,reason=str(e))
            print(slug,"skipped",str(e),flush=True)
            continue
        info.update(ranks=rank)
        for desc,data in groups:
            code=codes[desc['site']-1]
            data['raw_faces']=keep[data['raw_faces']].astype('<i4')
            desc['raw_face']=int(keep[desc['raw_face']])
            need(desc['raw_face']==data['raw_faces'][desc['face_at_anchor']])
            path=output/(code+'.npz')
            with path.open("xb")as f:
                np.savez_compressed(f,**data)
            locations[code]=dict(desc,data=pin(path))
        print(slug,info["vertices"],info["zero"],flush=True)
    need(len(locations)==len(order)==33)
    verify_sources(plan["files"])
    return save(output/'SITES.json',dict(lock=start,sites=locations,order=order,objects=objects))


def record(root,seal):
    dest=root/'validation'
    p=pin(dest/'specimens/SITES.json')
    need(p["sha256"]==seal)
    roster=loaded(p)
    conf=loaded(roster['lock'])
    verify_sources(conf['files'])
    version=conf['runtime']
    out=dest/'trial01'
    out.mkdir()
    devices=save(out/'LOCK.json',dict(assignment=p,files=code(),time_ns=time.time_ns()))
    start=time.perf_counter()
    receipts={}
    for k in roster["order"]:
        item=roster["sites"][k]
        if "data" not in item:
            (out/k).mkdir()
            receipts[k]=save(out/k/"RAW.json",dict(stage="preparation",reason=item['reason']))
        else:
            receipts[k]=lab.block(out,k,version,item["data"])
    verify_sources(loaded(devices)["files"])
    return save(out/'MEASURED.json',dict(lock=devices,cases=receipts,elapsed_s=time.perf_counter()-start))


if __name__=='__main__':
    ensure_isolated()
    what,path,*args=sys.argv[1:]
    print({"fetch":fetch,"lock":lock,"prepare":prepare,"record":record}[what](Path(path).resolve(strict=True),*args))
