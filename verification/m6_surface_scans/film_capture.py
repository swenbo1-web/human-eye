"""Numerical census only. Retain raw bit patterns for a portable offline test."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,verify_sources,need,pin,loaded,save
import linear_film as lf
import pack
import quant_decode as qd
import sensor_projection as sp
from verify_encoding import goal,examples
import numpy as np


def fixture():
    original,y,L=sp.jobs()
    alt=goal(original,examples()['8'])
    return sp.Sensor(alt,y,'front'),L


def capture(root,folder,sha):
    check=pin(root/folder/'SUMMARY.json')
    need(check['sha256']==sha)
    record=loaded(check)
    plan=loaded(record['audit'])
    need(plan['strength']==[0.50236,0.49764]and not plan['pilot']and plan['total']==32768)
    verify_sources(plan['methods'])
    sen,L=fixture()
    a,b,c,d=sen.box
    PNG=pin(root/'quant_photo_001/repeat/IMAGES.json')
    orig=loaded(PNG)
    need(set(record['receipts'])=={'before','after','goal'})
    cases={}
    for k,info in record['receipts'].items():
        frames=loaded(info['raw'])
        timing=loaded(info['stats'])
        found=loaded(frames['inputs'])
        need(found['role']==k==frames['role']and found['plan']==record['audit'])
        need(frames['pid']==timing['pid']and frames['lamps']==plan['lights'])
        chk=orig['records'][k]['fine']
        need(chk['lights']==frames['lamps'] and chk['samples']==32768 and chk['seed']==314)
        known={}
        for bit,file in chk['files'].items():
            im,r=qd.samples(file)
            need(int(bit)==r and im.shape==(80,80,3) and (im[:,:,0,None]==im).all())
            known[bit]=pack.frame(im[::-1][b-280:d-280,a-280:c-280,0].ravel(),'<u2')
        data=frames['outputs']
        need(len(data)==len(plan['requests']))
        films=[]
        for name,start,n in plan['requests']:
            t=data[name]
            need(t['total']==32768 and t['seed']==314 and t['offset']==start and t['length']==n)
            need(t['subset']==(n<32768))
            raw=lf.read_out(t,sen)
            need(raw.shape==(sen.size,3)and np.array_equal(raw[:,0],raw[:,1])and np.array_equal(raw[:,0],raw[:,2]))
            films.append(raw[:,0])
        cases[k]=dict(record=info['raw'],films=pack.frame(np.stack(films),'<f4'),known=known,
            files=[data[e[0]]['file']for e in plan['requests']],seconds=[data[e[0]]['wall_s']for e in plan['requests']],
            total=timing['elapsed_s'],version=frames['version'],build=frames['build'])
    pack.export(root/folder/'radiometry.json.gz',dict(schema=1,units='metres',intensity='Raw float',
            box=sen.box,png=PNG,proof=check,schedule=plan['requests'],cases=cases))


if __name__=='__main__':
    ensure_isolated()
    capture(Path(sys.argv[1]).resolve(),*sys.argv[2:])
