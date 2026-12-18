"""Admission pass for legacy low LOD files and transport failures. No vertex loading."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from urllib.request import Request,urlopen
import json,re,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import later_source as ls
from paths import HERE,save,read,pin,hashed,need,ensure_isolated


def asset(url,log):
    """Resume a short public response only if the server confirms offset and entity."""
    result=bytearray()
    size=None
    etag=None
    for k in range(18):
        if k>=4 and not result:
            break
        hdr={'Range':f'bytes={len(result)}-','If-Range':etag}if result and etag else {}
        try:
            with urlopen(Request(url,headers=hdr),timeout=21)as r:
                length=r.getheader('Content-Length')
                tag=r.getheader('ETag')
                if r.status==206:
                    need(hdr and tag==etag and r.getheader('Content-Range')==f'bytes {len(result)}-{size-1}/{size}')
                elif r.status==200:
                    result.clear()
                    size=int(length)if length is not None else None
                    etag=tag
                else:
                    raise ValueError('Unexpected response')
                log.append([k,'received',len(result),r.status,length])
                while size is None or len(result)<size:
                    chunk=r.read1(65536)
                    if not chunk:
                        break
                    result.extend(chunk)
                    if len(result)>=12 and size is None:
                        size=int.from_bytes(result[8:12],'little')
                    need(len(result)<=10000000)
                if size is not None and len(result)==size:
                    return bytes(result)
                log.append([k,'short',len(result)])
        except OSError as exc:
            log.append([k,type(exc).__name__,str(exc),len(result)])
    raise ValueError('Body not recovered')


def retry(root,stamp):
    dst=root/'later_assets'
    chain=pin(dst/'later_sources.json')
    need(chain['sha256']==stamp)
    src=read(chain['path'])
    out=dst/'legacy'
    out.mkdir()
    save(out/'LOCK.json',dict(previous=chain,program=pin(Path(__file__)),time_ns=time.time_ns()))
    def test(a):
        b=dict(a)
        logs=[]
        name=a['name']
        prev=read(dst/(name+'.json'))
        need(prev['row']==a)
        if 'sha256'in a or ('404'in str(prev['network'])and 'url'not in a):
            return a
        url='https://3d-api.si.edu/content/document/3d_package:'+a['id']+'/'
        try:
            raw=ls.request(url+'scene.svx.json',logs,2000000)
            need(type(json.loads(raw))is dict)
            b['scene_sha256']=hashed(raw)
            names=[]
            for end in ('-1024-low','-100k-1024'):
                names=list(dict.fromkeys(re.findall(r'"([a-zA-Z0-9()[\],_ .+-]+'+end+r'\.glb)"',raw.decode('utf8'))))
                if names:
                    break
            need(names,'No low resolution alternative')
            dest=url+quote(names[0],safe='(),-.+_')
            payload=asset(dest,logs)
            need(payload[:4]==b'glTF'and int.from_bytes(payload[8:12],'little')==len(payload))
            b.pop('reason')
            b.update(url=dest,low_count=len(names),sha256=hashed(payload),bytes=len(payload))
            with (dst/(name+'.glb')).open('xb') as f:
                f.write(payload)
        except ValueError as e:
            b.update(reason=str(e))
        save(out/(name+'.json'),dict(row=b,network=logs))
        print(name,b.get('bytes',b.get('reason')),flush=True)
        return b
    with ThreadPoolExecutor(3)as pool:
        final=list(pool.map(test,src))
    print('available',sum('sha256'in b for b in final))
    print(save(dst/'later_final.json',final))


if __name__=='__main__':
    ensure_isolated()
    retry(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
