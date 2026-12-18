"""Read only the flat float scanlines emitted by the experiment.

No resampling, channel conversion, image output or dependency on an
external EXR codec. The reader is intentionally specific to the pilot.
"""
from pathlib import Path
import sys,struct
import numpy as np
from paths import need,verify,loaded


def scanlines(info):
    f=verify(info['file'])
    buf=f.read_bytes()
    need(buf[:8]==b'v/1\x01\x02\x04\x00\x00')
    p=8
    header={}
    while buf[p]:
        name,p=word(buf,p)
        typ,p=word(buf,p)
        n=struct.unpack_from('<I',buf,p)[0]
        need(name not in header and n<8192)
        header[name]=(typ,buf[p+4:p+4+n])
        p+=n+4
    for key in ('dataWindow','displayWindow'):
        need(header[key]==('box2i',struct.pack('<4i',0,0,79,79)))
    need(header['type']==('string',b'scanlineimage'))
    need(header['compression']==('compression',b'\0'))
    need(header['Camera']==('string',b'front'))
    need(header['lineOrder']==('lineOrder',b'\0'))
    need(header['cycles.ViewLayer.samples']==('string',str(info['total']).encode('ascii')))
    need(header['channels']==('chlist',b''.join(c+b'\0'+struct.pack('<4i',2,0,1,1)for c in
                                                  (b'B',b'G',b'R'))+b'\0'))
    p+=1
    offsets=struct.unpack_from('<80Q',buf,p)
    pos=p+640
    lines=[]
    for row,offset in enumerate(offsets):
        need(offset==pos and struct.unpack_from('<ii',buf,pos)==(row,960))
        lines.append(np.frombuffer(buf,'<f4',240,pos+8).reshape(3,80))
        pos+=968
    need(pos==len(buf))
    # Camera charts are indexed from the bottom. All three channels
    # are retained unless they have identical floating point values.
    out=np.array(lines)[::-1,::-1,:].transpose(0,2,1)
    need(np.isfinite(out).all()and 0<=np.min(out)and np.max(out)<1)
    return out


def word(data,p):
    q=data.index(0,p,p+256)
    return data[p:q].decode('ascii'),q+1


def read_out(cache,sensor):
    l,d,r,u=sensor.box
    return scanlines(cache)[d-280:u-280,l-280:r-280,:].reshape(-1,3)


def forecast(z,ns):
    """If every sample repeated the first value and added successively."""
    out=np.zeros_like(z,dtype='<f4')
    results={}
    i=0
    while i<max(ns):
        np.add(out,z,out=out)
        i+=1
        if i in ns:
            results[i]=out/i
    return results
