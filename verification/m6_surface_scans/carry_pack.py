"""Offline join of two generations of 72 captures. Keep the original rays and seed."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import HERE,ensure_isolated,pin,need,save,verify,loaded,hashed
import pack
from carry_shoot import ORIGINALS
import verify_photos as vp
import photo_census as pc


def scalar(p):
    with pc.Image.open(verify(p))as f:
        im=np.asarray(f)
        need(im.dtype==np.dtype('uint8') and im.shape==(640,640,3) and np.all(im==im[:,:,0,None]))
        return im[:,:,0].ravel().astype('<u2')


def run(root,tag,digest):
    r=root/tag
    need(tag.startswith('carry_photo_')and r.resolve().parent==root)
    evidence=pin(r/'SUMMARY.json')
    need(evidence['sha256']==digest)
    jobs=loaded(evidence)['jobs']
    book=vp.unbox(HERE/'photos.json.gz',vp.ID)
    a={}
    roles=['after','before','goal','repeat']
    for n,s in ORIGINALS.items():
        orig=pin(root/'repeat_mix_001'/'128'/n/'IMAGES.json')
        need(orig['sha256']==s)
        result=loaded(jobs[n])
        host=result['evidence']
        images=host['shots']
        old=loaded(orig)
        fresh=loaded(images)
        refs=book['groups']['repeat_mix_001/128/'+n]
        need(set(fresh['results'])==set(roles) and host['host']['returncode']==0)
        shots={}
        need(old['states'].keys()==fresh['states'].keys()==set(roles))
        for k in roles:
            need({i:v for i,v in old['states'][k].items() if i not in ('faces','arrays')}==
                 {i:v for i,v in fresh['states'][k].items() if i not in ('faces','arrays')})
        for tag in fresh['results']['before']:
            baseline=refs['series'][tag+'_8']
            now=pc.scan(verify(images),tag,'8',fresh,roles)
            base=pc.scan(verify(orig),tag,'8',old,roles)
            need(pack.portable(base)==baseline)
            need(base['params']==now['params'])
            values=[]
            for c in [base,now]:
                for k in roles:
                    plane=scalar(c['pins'][k])
                    need(hashed(plane.tobytes())==c['frame'][k])
                    values.append(plane)
            values=np.stack(values,1)
            active=np.flatnonzero(np.any(values!=values[:,0,None],1))
            shots[tag]=dict(entries=now,offsets=pack.frame(active,'<u4'),all_values=pack.frame(values[active],'<u2'))
        a[n]=dict(states=fresh['states'],capture=images,inputs=orig,series=shots)
    pack.export(r/'carry_rgb.json.gz',dict(schema=1,units='metres',basis=vp.ID,jobs=a,evidence=evidence))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),sys.argv[2],sys.argv[3])
