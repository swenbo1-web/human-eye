"""Resolve missed names with e.g. parentheses, using only the original record and host."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import re,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,read,hashed,ensure_isolated
from prospect_source import request


def complete(root):
    folder=root/'prospect_assets'
    trace=folder/'recovery'
    trace.mkdir()
    raw=read(folder/'prospect_sources.json')
    catalog=read(HERE/'prospect_records.json')
    need(len(raw)==len(catalog["inputs"])==22)
    def one(pair):
        r,entry=pair
        name=r['name']
        need(all(r[k]==v for k,v in entry.items()))
        logs=read(folder/(name+'.json'))['network']
        if 'sha256'in r:
            need(pin(folder/(name+'.glb'))['sha256']==r['sha256'])
            return r
        if logs and all(msg[1]=='HTTPError'and '404'in msg[-1]for msg in logs):
            return r
        prior=pin(folder/(name+'.json'))
        row=entry.copy()
        log=[]
        candidates=[]
        prefix='https://3d-api.si.edu/content/document/3d_package:'+r['id']+'/'
        try:
            data=request(prefix+'scene.svx.json',log,2000000)
            need(json.loads(data))
            row['scene_sha256']=hashed(data)
            if r.get('scene_sha256'):
                need(row['scene_sha256']==r['scene_sha256'])
            candidates=list(dict.fromkeys(re.findall(r'"([^"/\\]*?\.glb)"',data.decode('utf-8'))))
            low=[v for v in candidates if re.fullmatch(r'[a-zA-Z0-9()_ .+-]+-1024-low\.glb',v)]
            need(low,'no low candidate')
            url=prefix+quote(low[0],safe="()-.+_")
            need(r.get('url',url)==url)
            row.update(url=url,low_count=len(low))
            glb=request(url,log,10000000)
            need(glb[:4]==b'glTF'and int.from_bytes(glb[8:12],'little')==len(glb))
            row.update(bytes=len(glb),sha256=hashed(glb))
            with (folder/(name+'.glb')).open('xb')as f:
                f.write(glb)
        except ValueError as e:
            row['reason']=str(e)
        save(trace/(name+'.json'),dict(original=prior,row=row,candidates=candidates,network=log))
        print(name,row.get('bytes',row.get('reason')),flush=True)
        return row
    with ThreadPoolExecutor(max_workers=3)as pool:
        rows=list(pool.map(one,zip(raw,catalog["inputs"])))
    print(save(folder/'catalog.json',rows))


if __name__=='__main__':
    ensure_isolated()
    complete(Path(sys.argv[1]).resolve(strict=True))
