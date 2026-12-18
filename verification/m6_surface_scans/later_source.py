"""Resolve the first locally stored low mesh in each CC0 Smithsonian record only."""
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import re,sys,time,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,pin,hashed,need,ensure_isolated


def request(url,log,limit):
    for i in range(3):
        try:
            with urlopen(url,timeout=55)as source:
                b=source.read(limit+1)
                need(len(b)<=limit)
                return b
        except (OSError,TimeoutError) as e:
            log.append([i+1,type(e).__name__,str(e)])
            if i<2:
                time.sleep(1.+i)
    raise ValueError('fetch unsuccessful')


def fetch(root):
    dst=root/'later_assets'
    dst.mkdir()
    rec=pin(HERE/'later_records.json')
    catalog=read(rec['path'])
    inputs=catalog['inputs']
    need(catalog['filter']=='CC0'and len(inputs)==len({v['id']for v in inputs})==36)
    save(dst/'REQUEST.json',dict(index=rec,time_ns=time.time_ns(),worker=pin(Path(__file__))))
    def one(row):
        name=row['name']
        place=dst/(name+'.json')
        need(row['record'].endswith(':'+row['id']) and re.fullmatch(r'[a-f0-9-]{36}',row['id']))
        need(re.fullmatch('[a-z_]+',name))
        ref='https://3d-api.si.edu/content/document/3d_package:'+row['id']+'/'
        logs=[]
        out=dict(row)
        try:
            scene=request(ref+'scene.svx.json',logs,2000000)
            doc=json.loads(scene)
            out['scene_sha256']=hashed(scene)
            need(type(doc)is dict)
            mesh=list(dict.fromkeys(re.findall(r'"([a-zA-Z0-9()[\],_ .+-]+-1024-low\.glb)"',scene.decode('utf8'))))
            need(len(mesh)>0,'No matching low asset')
            out.update(url=ref+quote(mesh[0],safe="(),-.+_"),low_count=len(mesh))
            payload=request(out['url'],logs,10000000)
            need(payload[:4]==b'glTF'and int.from_bytes(payload[8:12],'little')==len(payload))
            out.update(sha256=hashed(payload),bytes=len(payload))
            with (dst/(name+'.glb')).open('xb')as f:
                f.write(payload)
        except ValueError as e:
            out.update(reason=str(e))
        save(place,dict(row=out,network=logs))
        print(name,out.get('bytes',out.get('reason')),len(logs),flush=True)
        return out
    with ThreadPoolExecutor(3)as threads:
        rows=list(threads.map(one,inputs))
    print(save(dst/'later_sources.json',rows))


if __name__=='__main__':
    ensure_isolated()
    fetch(Path(sys.argv[1]).resolve(strict=True))
