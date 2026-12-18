"""Seal original-render receipts and selected numerical differences.

Raw data and absolute filenames remain on the research host. Portable
data are sparse output codes from our own controlled lighting experiment.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from PIL import Image
from paths import need,read,pin,hashed,encoded,verify,loaded,save,ensure_isolated
import quant_decode as qd
import pack

SEALS={
   'mixture_photo_001':'cf065fd12d97552c52f465e9e26b96b434b1e487e93e106b1e36db14193501d0',
   'repeat_mix_001':'0bca247b9b6860935cf26fa564aa96ca48cdc7ea6038033e58a9d14fc24148c8',
   'native_repair_001':'03fed75020c2a375b8613eee2cef70618c911c37f00b331303d079f656d8fdc1',
   'quant_photo_001':'174ba9974cfe43276d8b67848a3179e2fb324b99fd2d7dabb7ec189d899de20b',
   'capture_pack_001':'9107b65d9ba334c68eca3bd0c0638fad33ca23e8216446d0388bc7ab0d679e81',
   'beam_native_001':'38aefb6bf42377598daf854b6e4d6302ae3ab09ea0b345a0c5be5a73e59f8320',
   'bit_example_001':'1f479d2767b4a9999014e167199787f134376bc3bd905bdd24ad97e2e07db819',
   'budget_native_001':'87d963f7683b044e4cf58367cf47a66c303dee27b372b32947f41c8587157565',
}


def images(doc,key):
    yield from doc.get('results',doc.get('photos',doc.get('records')))[key].items()


def files(shot):
    return shot['files']if 'files'in shot else {'8':shot['file']}


def fixed(doc,role,tag):
    if 'states'in doc:
        base=doc['states'][role]
        need(base['angle']==base['smooth']==base['bounces']==0 and not base['shadow'])
        need(base['scale']=='Raw'and base['filter']=='BOX')
    else:
        base=dict(images(doc,role))[tag]
    entry=dict(images(doc,role))[tag]
    return dict(seed=base['seed'],samples=base['samples'],roi=base.get('roi',False),
                exposure=pack.subset(entry,'lights','direction','camera'))


def scan(f,tag,bit,doc,roles):
    digital={}
    raw={}
    hashes={}
    codes=[]
    ref=fixed(doc,'before',tag)
    for role in roles:
        info=files(dict(images(doc,role))[tag])[bit]
        need(fixed(doc,role,tag)==ref)
        path=verify(info)
        need(path.parent==f.parent and path.suffix=='.png')
        if bit=='8':
            with Image.open(path)as p:
                p.load()
                need(p.mode=='RGB')
                im=np.asarray(p)
        else:
            im,b=qd.samples(info)
            need(str(b)==bit)
        n=80 if ref['roi']else 640
        need(im.shape==(n,n,3) and np.all(im==im[:,:,0,None]))
        plane=im[:,:,0].astype('<u2').ravel()
        codes.append(plane)
        raw[role]=info
        hashes[role]=hashed(plane.tobytes())
    table=np.stack(codes,1)
    need(np.array_equal(table[:,roles.index('before')],table[:,roles.index('repeat')]))
    active=np.flatnonzero(np.any(table!=table[:,0,None],1))
    digital.update(bit=int(bit),roles=roles,pins=raw,counts=n*n,frame=hashes,params=ref,
                   changes=pack.frame(active,'<u4'),values=pack.frame(table[active],'<u2'))
    return digital


def run(root,out):
    out.mkdir()
    totals={}
    private={}
    for name,sha in SEALS.items():
        d=root/name
        proof=pin(d/'SUMMARY.json')
        need(proof['sha256']==sha)
        for f in sorted(d.rglob('IMAGES.json')):
            k=f.parent.relative_to(root).as_posix()
            doc=read(f)
            sets=doc.get('results',doc.get('photos',doc.get('records')))
            roles=sorted(sets)
            need(all(set(sets[v])==set(sets['before'])for v in roles))
            series={}
            for tag,item in images(doc,'before'):
                for b in files(item):
                    series[tag+'_'+b]=scan(f,tag,b,doc,roles)
            found=len(roles)*len(series)
            print(k,found,flush=True)
            private[k]=dict(ledger=pin(f),captures={t:s['pins']for t,s in series.items()})
            totals[k]=dict(ledger=pin(f),series=series,count=found)
    need(sum(t['count']for t in totals.values())==660)
    print(save(out/'PHOTO_LEDGER.json',private))
    pack.export(out/'photos.json.gz',dict(schema=1,units='metres',films='Raw replicated scalar',
                seals=SEALS,groups=totals))


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve(strict=True)
    out=root/sys.argv[2]
    need(out.resolve().parent==root)
    run(root,out)
