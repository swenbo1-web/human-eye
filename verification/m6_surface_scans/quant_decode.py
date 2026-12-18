"""Read-only PNG census. Check stored 16-bit samples without Pillow downcasting."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import zlib,struct,math
import numpy as np
from PIL import Image
from paths import need,verify,read,pin,save,loaded,hashed,HERE,ensure_isolated


def samples(info):
    path=verify(info)
    a=path.read_bytes()
    need(a[:8]==b'\x89PNG\r\n\x1a\n')
    pos=8
    data=bytearray()
    while pos<len(a):
        n=struct.unpack('>I',a[pos:pos+4])[0]
        field=a[pos+4:pos+8]
        body=a[pos+8:pos+8+n]
        need(zlib.crc32(field+body)==struct.unpack('>I',a[pos+8+n:pos+12+n])[0])
        if field==b'IHDR':
            w,h,bit,kind,z,f,ad=struct.unpack('>IIBBBBB',body)
            need(bit in (8,16)and kind==2 and z==f==ad==0 and w==h and w in (640,80))
        if field==b'IDAT':
            data.extend(body)
        pos+=12+n
    need(pos==len(a)and field==b'IEND')
    raw=bytearray(zlib.decompress(data))
    width=3*(bit//8)*w
    step=3*(bit//8)
    need(len(raw)==(width+1)*h)
    out=bytearray(width*h)
    for r in range(h):
        k=(width+1)*r
        y=width*r
        tag=raw[k]
        need(tag in range(5))
        begin=k+1
        if tag==0:
            out[y:y+width]=raw[begin:begin+width]
            continue
        for j in range(width):
            m=y+j
            left=out[m-step]if j>=step else 0
            top=out[m-width]if r else 0
            if tag==1:
                predict=left
            elif tag==2:
                predict=top
            elif tag==3:
                predict=(top+left)//2
            else:
                prior=out[m-width-step]if j>=step and r else 0
                a=abs(top-prior)
                b=abs(left-prior)
                c=abs(left+top-2*prior)
                predict=left if a<=b and a<=c else top if b<=c else prior
            out[m]=(raw[begin+j]+predict)&255
    pixel=np.frombuffer(out,dtype='>u2'if bit==16 else 'u1').reshape(h,w,3).astype('i8')
    with Image.open(path)as img:
        need(img.mode=='RGB'and np.array_equal(np.asarray(img),pixel>>(bit-8)))
    return pixel,bit


def score(a,b,c):
    u=(a-c)**2
    v=(b-c)**2
    return dict(start=int(u.sum()),end=int(v.sum()),gain=int(u.sum()-v.sum()),
                worse=int(np.sum(np.any(v>u,2))),better=int(np.sum(np.any(v<u,2))),
                moved=int(np.sum(np.any(a!=b,2))),diff_max=int(abs(a-b).max()))


def measure(receipt):
    out={}
    shot={}
    for name in receipt['records']['before']:
        quant={}
        scene={}
        info=receipt['records']['before'][name]
        for n in ('8','16'):
            codes=[]
            for k in ('before','after','goal','repeat'):
                item=receipt['records'][k][name]
                need(all(item[v]==info[v]for v in ('samples','seed','roi','lights','camera')))
                dat,bit=samples(item['files'][n])
                need(bit==int(n))
                codes.append(dat)
            need(np.array_equal(codes[0],codes[3]))
            scene[n]=codes
            quant[n]=score(*codes[:3])
        # Counts that differ by one code between two output writers are
        # permitted. Do not silently reconstruct one output from the other.
        discrepancy=sum(int(np.sum((u+128)//257!=v))for u,v in zip(scene['16'],scene['8']))
        out[name]=dict(squared=quant,count=info['samples'],seed=info['seed'],roi=info['roi'],
                       rgb_rounding_controls=discrepancy)
        print(name,[(b,q['start'],q['end'],q['gain'])for b,q in quant.items()],discrepancy,flush=True)
        shot[name]=scene
    if 'full'in shot:
        for n in ('8','16'):
            errors=[int(np.max(abs(a[280:360,280:360]-b)))for a,b in zip(shot['full'][n],shot['tile'][n])]
            out['tile']['full_max_'+n]=errors
            print('crop',n,errors)
    return out
