"""Finish the three comma-bearing GLB names from already obtained scene listings."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import re,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,read,hashed,ensure_isolated
from prospect_source import request


def fill(root):
    folder=root/'prospect_assets'
    trace=folder/'punctuation'
    trace.mkdir()
    prior=read(folder/'catalog.json')
    need(len(prior)==22)
    def fetch(row):
        if 'sha256'in row:
            return row
        name=row['name']
        old=folder/'recovery'/(name+'.json')
        if not old.exists():
            return row
        doc=read(old)
        need(row==doc['row'])
        files=[f for f in doc['candidates']if f.endswith('-1024-low.glb')]
        if not files or ','not in files[0]:
            return row
        low=files[0]
        need(re.fullmatch('[a-zA-Z0-9(),_ .+-]+-1024-low.glb',low))
        url='https://3d-api.si.edu/content/document/3d_package:'+row['id']+'/'+quote(low,safe="(),-.+_")
        log=[]
        row=dict(row,url=url,low_count=len(files))
        row.pop('reason',None)
        try:
            b=request(url,log,10000000)
            need(b[:4]==b'glTF'and len(b)==int.from_bytes(b[8:12],'little'))
            with (folder/(name+'.glb')).open('xb')as stream:
                stream.write(b)
            row.update(bytes=len(b),sha256=hashed(b))
        except ValueError as e:
            row['reason']=str(e)
        save(trace/(name+'.json'),dict(input=pin(old),log=log,row=row))
        print(name,row.get('bytes',row.get('reason')),flush=True)
        return row
    with ThreadPoolExecutor(max_workers=3)as pool:
        records=list(pool.map(fetch,prior))
    print(save(folder/'prospect_final.json',records))


if __name__=='__main__':
    ensure_isolated()
    fill(Path(sys.argv[1]).resolve(strict=True))
