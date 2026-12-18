"""Reconstruct actual per-face corner rotations. Keep the original signed
ring and all child identities even where native decomposition changes."""
import sys,hashlib,json,gzip
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_inputs,external_native,judge as j
from crosscheck import demand

PINS={'public':'26dc7ce568193cf515bf46784e5018c9afa820092bf15ab84475eed6189edc10',
      'first':'2da761372cff9b08cc6d0aa20f10ebe9def2f538693ba2e08954341cc829a81b'}


def capture(root,name):
    if name=='first':
        s=native_inputs.sample(root,'bench')
        d=root/'physical_001'
        part=j.load(d/'SAVED.json',PINS[name])['bench']
    else:
        s=external_native.inputs(root)[0]
        d=root/'external_physical_001'
        part=j.load(d/'SAVED.json',PINS[name])
    info,face,*xyz=s
    top=face.astype('<i4').tobytes()
    demand(len(face)==64*len(info['keys']))
    demand(all(info['summary'][q]==part[q]for q in info['summary']))
    demand(hashlib.sha256(top).hexdigest()==part['topology'])
    pairs=face.reshape(-1,64,4)-81*np.arange(len(info['keys']))[:,None,None]
    demand(pairs.min()==0 and pairs.max()==80)
    return dict(keys=[r['key']for r in info['keys']],cells=pairs.tolist())


def write(root):
    table={name:capture(root,name)for name in PINS}
    p=root/'ORDER.json.gz'
    if p.exists():
        demand(json.loads(gzip.decompress(j.valid(p)))==table)
    else:
        with p.open('xb')as f:
            f.write(gzip.compress(json.dumps(table,separators=(',',':')).encode(),mtime=0))
    print(hashlib.sha256(p.read_bytes()).hexdigest())


if __name__=='__main__':
    write(Path(sys.argv[1]))
