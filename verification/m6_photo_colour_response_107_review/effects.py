"""Independent post-lock scoring of the two real render attempts. No trials or product imports."""
import json
import struct
import zlib
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from engineering import ROOT, checked, read

PRIOR = ROOT.parent / 'M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105'
SIX=Path('D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106')
KEYS=('artec','lee','holdout','new','fresh')


def rgb(p):
    with Image.open(p) as im:
        return np.asarray(im.convert('RGB'), dtype=np.uint8)


def sha(x):
    return sha256(np.ascontiguousarray(x)).hexdigest()


def zip_rgb(stamp):
    """Read exactly the FLOAT B/G/R scanline ZIP layout of these seventeen-megabyte controls."""
    src = checked(stamp['file']).read_bytes()
    assert struct.unpack_from('<I', src)[0] == 20000630
    fields = {}
    pos = 8
    while src[pos]:
        end = src.index(b'\0',pos)
        n = src.index(b'\0',end+1)+1
        size, = struct.unpack_from('<I',src,n)
        fields[src[pos:end]] = src[n+4:n+4+size]
        pos = n+4+size
    assert fields[b'compression'] == b'\x03'
    assert struct.unpack('<iiii', fields[b'dataWindow']) == (0,0,1439,1439)
    names = fields[b'channels']
    for j, name in enumerate(b'BGR'):
        assert struct.unpack_from('<BBi',names,18*j) == (name,0,2)
    assert len(names)==55
    out = np.empty((1440,1440,3),'<f4')
    rows = set()
    for offset in np.frombuffer(src,'<u8',90,pos+1):
        start = int(offset)
        y,n = struct.unpack_from('<ii',src,start)
        assert y not in rows and 0<=y<1440 and y%16==0
        rows.add(y)
        payload = src[start+8:start+8+n]
        if len(payload)<16*1440*3*4:
            delta = np.frombuffer(zlib.decompress(payload),np.uint8).copy()
            delta[1:] -= np.uint8(128)
            values = np.cumsum(delta,dtype=np.uint8)
            data = np.empty_like(values)
            data[::2], data[1::2] = np.split(values,2)
        else:
            data = np.frombuffer(payload,np.uint8)
        out[y:y+16] = data.view('<f4').reshape(16,3,1440)[:,::-1].transpose(0,2,1)
    assert np.isfinite(out).all() and sha(out)==stamp['rgb32']
    for xy,sample in stamp['samples'].items():
        x,y=map(int,xy.split(','))
        assert out[y,x].tolist()==sample
    return out


def source(key):
    slot=ROOT/'engineering'/('b_'+key+'_001')/'texture'
    a=read(slot/'FORECAST.json')['value']
    u=a['surround_reference']
    pi={read(p)['pid']:p.parent/'eligible-colour.png' for p in slot.rglob('RENDER_RESULT.json')}
    stages=[('final','B',pi[u['render_process']['pid']],u['views'])]
    return a,stages


def truth(key):
    s=read((ROOT if key=='fresh' else SIX)/'vault/NEW_SCORE.json') if key in ('fresh','new') else read(PRIOR/'vault/SCORE.json')[key]
    return rgb(checked(s['current'])),rgb(checked(s['clean']))


def score_texture(before,after,original):
    assert before.shape==original.shape==after.shape
    hit=np.any(before!=after,axis=2)
    damage=np.any(before!=original,axis=2)
    # There is no nonzero residual or change outside this crop. Include both edge neighbours.
    y,x=np.nonzero(hit | damage)
    roi=np.s_[max(0,y.min()-1):y.max()+2,max(0,x.min()-1):x.max()+2]
    prior=before[roi].astype('i2')-original[roi]
    post=after[roi].astype('i2')-original[roi]
    p,q=np.abs(prior),np.abs(post)
    stats=dict(damaged=int(damage.sum()),actually_changed=int(hit.sum()),
               before_l1=int(p.sum()),after_l1=int(q.sum()),worse_channels=int((q>p).sum()),
               fully_restored=int(((q.max(2)==0)&damage[roi]).sum()),normal_changed=int((~damage&hit).sum()))
    def edge(field):
        return np.concatenate([np.abs(np.diff(field,axis=k)).sum(2).ravel() for k in range(2)])
    a,b=edge(prior),edge(post)
    return dict(atlas=stats,neighbours=dict(before=int(a.sum()),after=int(b.sum()),increased=int((b>a).sum()),
                decreased=int((a>b).sum()),max_l1_growth=int((b-a).max(initial=0))))


def view(folder,role,record,ref):
    raw=[rgb(folder/(stage+'_'+role+'.png')) for stage in ('off','on')]
    hashes=record['rgb_sha256']
    assert list(map(sha,raw+[ref])) == [hashes[k] for k in ('source','candidate','registered_reference')]
    for step,data in zip(('off','on'),raw):
        if step=='off' and any(label in folder.parent.name for label in ('_artec_','_new_','_fresh_')):
            continue
        assert np.array_equal(rgb(folder/(step+'_again_'+role+'.png')),data)
    p,q=[np.abs(i.astype('i2')-ref) for i in raw]
    bad=q>p
    xy=[[int(x),int(y)] for y,x in np.argwhere(np.any(bad,2))]
    assert sorted(xy)==sorted(record.get('regressions_xy',[]))
    assert bad.sum((0,1)).tolist()==record['regression_counts_rgb'] and len(xy)==record['regression_pixels']
    witness=[]
    for y,x,c in np.argwhere(bad):
        witness.append([int(x),int(y),int(c),int(raw[0][y,x,c]),int(raw[1][y,x,c]),int(ref[y,x,c])])
    controls={}
    for control in ('base_only','zero_bounce'):
        b,m=[rgb(folder/(control+'_'+stage+'_'+role+'.png')) for stage in ('off','on')]
        controls[control]=[[x,y] for x,y in xy if (b[y,x]!=m[y,x]).any()]
    return dict(worse_pixels=len(xy),worse_channels=bad.sum((0,1)).tolist(),
                error=[int(p.sum()),int(q.sum())],worse_xy_channel_before_after_reference=witness,
                at_worse_pixels_where_control_also_changed=controls,rgb_hash=hashes['candidate'])


def run(key):
    a,stages=source(key)
    changes=a['footprint']['proposed']
    points={tuple(i['texel_top_left']):i for i in changes}
    assert len(points)==len(changes)
    for (x,y),i in points.items():
        assert i['hops'] in (0,1,2)
        if i['hops']:
            u,v=i['from_top_left']
            assert abs(x-u)+abs(y-v)==1 and points[(u,v)]['hops']==i['hops']-1
    out=dict(reach=[sum(i['hops']==j for i in changes) for j in range(3)])
    current,original=truth(key)
    u=a['surround_reference']
    first=u.get('uniform_half',{}).get('initial_views',u['views'])
    out['first_counts']={}
    slot=ROOT/'engineering'/('b_'+key+'_001')/'texture'
    first_pid=u.get('uniform_half',{}).get('initial_render_process',u['render_process'])['pid']
    work,=[p.parent for p in slot.rglob('RENDER_RESULT.json') if read(p)['pid']==first_pid]
    backups={r['file']['relative']:r['recovery'] for r in map(json.loads,
             (ROOT/'cleanup_107_receipts/ACTUAL_DELETIONS.jsonl').read_bytes().splitlines())
             if r['basis']=='byte_identical_to_retained_source'}
    for role,stem in [('front','front'),('oblique','target_angle')]:
        record=first[role]
        ref=rgb(checked(next(f for f in u['originals_delivery']['files'] if f['role']==role+'_registered_reference')))
        frames=[]
        for layer in ('source','candidate'):
            path=work/layer/(stem+'.png')
            if not path.exists():
                path=checked(backups[path.relative_to(ROOT).as_posix()])
            assert sha256(path.read_bytes()).hexdigest()==record['png_sha256'][layer]
            pix=rgb(path)
            assert sha(pix)==record['rgb_sha256'][layer]
            frames.append(np.abs(pix.astype('i2')-ref))
        bad=frames[1]>frames[0]
        out['first_counts'][role]=bad.sum((0,1)).tolist()
        assert out['first_counts'][role]==record['regression_counts_rgb'] and int(bad.any(2).sum())==record['regression_pixels']
    assert ('uniform_half' in u)==any(sum(n) for n in out['first_counts'].values())
    for name,tag,path,records in stages:
        f=ROOT/'fixture'/(tag+'_'+key+'_001')
        d=read(f/'DIAGNOSTIC.json')
        after=rgb(path)
        assert [sha(i) for i in (current,after,original)]==[d['atlas'][s+'_hash'] for s in ('current','tested','truth')]
        assert set((x,y) for y,x in np.argwhere(np.any(current!=after,axis=2)))==points.keys()
        step,={tuple(i['full_delta_rgb' if name=='full' else 'delta_rgb']) for i in changes}
        assert all((after[y,x].astype('i2')-current[y,x]).tolist()==list(step) for x,y in points)
        t=score_texture(current,after,original)
        for j,k in [('atlas','atlas'),('neighbours','neighbour_totals')]:
            assert all(d[k][s]==v for s,v in t[j].items()),(key,t[j])
        t.update(step=step,views={})
        folder=f/'OUTPUT'
        for role in ('front','oblique'):
            stamp,=[i for i in a['surround_reference']['originals_delivery']['files'] if i['role']==role+'_registered_reference']
            t['views'][role]=view(folder,role,records[role],rgb(checked(stamp)))
        if key in ('lee','holdout'):
            images=read(folder/'MEASURED.json')['images']
            measurements={}
            for s in ('off','on'):
                field=images[s]['oblique']['linear']
                first=zip_rgb(field)
                repeat=zip_rgb(images[s+'_again']['oblique']['linear'])
                assert np.array_equal(first,repeat)
                measurements[s]=dict(sha256=sha(first),samples=field['samples'])
            t['repeatable_linear_oblique']=measurements
        out[name]=t
    return out


if __name__=='__main__':
    scores={}
    for key in KEYS:
        scores[key]=v=run(key)
        print(key,v['reach'],[(v[s]['atlas']['after_l1'],v[s]['neighbours']['after'],
              [r['worse_pixels'] for r in v[s]['views'].values()]) for s in ('final',)],flush=True)
    Path(__file__).with_name('EFFECTS.json').write_text(json.dumps(scores,indent=2)+'\n',encoding='utf8',newline='\n')
