"""Three bounded fixations from a single displayed PNG. No geometry, models or references."""
import hashlib, io, json, math, os, sys, time
import numpy as np
from PIL import Image, PngImagePlugin
Image.init()
METHOD='single_photo_center_surround_v1'
LIMIT=4*1024*1024
ROLES=('dark','light','paired')
D4=((0,1),(1,0),(1,1),(1,-1))
def box(z,k):
    if k<1:return z.copy()
    v=np.pad(z,((k,k),(0,0)),mode='reflect');c=np.concatenate([np.zeros((1,v.shape[1])),np.cumsum(v,axis=0)],axis=0)
    v=(c[2*k+1:]-c[:-2*k-1])/(2*k+1)
    v=np.pad(v,((0,0),(k,k)),mode='reflect');c=np.concatenate([np.zeros((v.shape[0],1)),np.cumsum(v,axis=1)],axis=1)
    return (c[:,2*k+1:]-c[:,:-2*k-1])/(2*k+1)
def shift(z,dy,dx):
    h,w=z.shape;iy=np.clip(np.arange(h)+dy,0,h-1);ix=np.clip(np.arange(w)+dx,0,w-1)
    return z[np.ix_(iy,ix)]
def analyse(image):
    if not (image.format=='PNG' and image.mode in ('RGB','RGBA') and 48<=min(image.size)<=max(image.size)<=2048):
        raise ValueError('unsupported_image')
    arr=np.asarray(image)
    if arr.shape[2]==4 and not np.all(arr[:,:,3]==255):raise ValueError('unproved_opacity')
    rgb=arr[:,:,:3].astype(float);h,w=rgb.shape[:2];side=min(w,h);blur={}
    strip=max(1,round(side*.01))
    edge=np.concatenate((rgb[:strip].reshape(-1,3),rgb[-strip:].reshape(-1,3),rgb[:,:strip].reshape(-1,3),rgb[:,-strip:].reshape(-1,3)))
    bg=np.median(edge,axis=0);err=np.max(np.abs(edge-bg),axis=1);threshold=max(5.,float(np.median(err))*3.+2.)
    mask=(np.max(np.abs(rgb-bg),axis=2)>threshold).astype(float)
    Y=rgb[:,:,0]*.2126+rgb[:,:,1]*.7152+rgb[:,:,2]*.0722
    def levels(k):
        if k not in blur:
            m=box(mask,k);l=box(Y*mask,k)/np.maximum(m,1e-10);blur[k]=(l,m)
        return blur[k]
    yy,xx=np.indices((h,w));best={z:np.full((h,w),-np.inf) for z in ROLES};scale={z:np.zeros((h,w),dtype=np.int16) for z in ROLES}
    for r in sorted(set(max(2,round(side*f)) for f in (.01,.02,.04))):
        small=max(1,round(r/3));inner,mi=levels(small);outer,mo=levels(2*r)
        rough=box(np.abs(Y-inner)*mask,r)/np.maximum(box(mask,r),1e-10)
        valid=(mask>0)&(mi>=.90)&(mo>=.70)&(yy>=2*r)&(xx>=2*r)&(yy<h-2*r)&(xx<w-2*r)
        curv=[];pair=[]
        for dy,dx in D4:
            a=int(round(r*dy/math.hypot(dy,dx)));b=int(round(r*dx/math.hypot(dy,dx)))
            plus=shift(inner,a,b);minus=shift(inner,-a,-b)
            farplus=shift(inner,2*a,2*b);farminus=shift(inner,-2*a,-2*b)
            inner_ok=(shift(mi,a,b)>=.70)&(shift(mi,-a,-b)>=.70)
            outer_ok=(shift(mi,2*a,2*b)>=.70)&(shift(mi,-2*a,-2*b)>=.70)
            curv.append(np.where(inner_ok,(plus+minus)/2-inner,0))
            pair.append(np.where(inner_ok&outer_ok,np.abs((plus-minus)-.5*(farplus-farminus))*.5,0))
        curv=np.sort(np.stack(curv),axis=0);diff=outer-inner;denom=4.+rough
        # Three independent directions must support a local dark or bright structure.
        dark=np.sqrt(np.maximum(0.,diff)*np.maximum(0.,curv[1]))
        light=np.sqrt(np.maximum(0.,-diff)*np.maximum(0.,-curv[2]))
        dip=np.max(np.stack(pair),axis=0)
        for role,raw in zip(ROLES,(dark,light,dip)):
            sc=np.where(valid&(raw>=4.),raw/denom,-np.inf)
            upd=sc>best[role];best[role][upd]=sc[upd];scale[role][upd]=r
    points=[]
    for role in ROLES:
        sc=best[role].copy()
        for other in points:
            if other['row'] is None:continue
            sep=np.maximum(.075*side,2*(scale[role]+other['radius']))
            sc[(yy-other['row'])**2+(xx-other['column'])**2<sep**2]=-np.inf
        j=int(np.argmax(sc));y,x=divmod(j,w);peak=float(sc[y,x])
        if np.isfinite(peak):points.append({'role':role,'row':y,'column':x,'radius':int(scale[role][y,x]),'score':peak})
        else:points.append({'role':role,'row':None,'column':None,'radius':None,'score':None})
    return {'method':METHOD,'size':[w,h],'decoded_pixels_sha256':hashlib.sha256(arr.tobytes()).hexdigest(),'relative_foreground_pixels':int(mask.sum()),'points':points}
def guard(event,args):
    if event=='open' or event=='subprocess.Popen' or event in ('os.system','os.listdir','os.scandir','os.chdir') or event.startswith(('socket.','winreg.','os.exec','os.spawn')):
        raise PermissionError('single_image_io_bound')
def main():
    if len(sys.argv)!=1:raise ValueError('unexpected_argument')
    data=sys.stdin.buffer.read(LIMIT+1)
    if not data or len(data)>LIMIT:raise ValueError('image_byte_limit')
    # Warm lazy libraries with a generated flat in-memory PNG; no access to study sources.
    warm=io.BytesIO();Image.new('RGB',(48,48),(63,63,63)).save(warm,'PNG');warm.seek(0)
    with Image.open(warm) as im:analyse(im)
    sys.addaudithook(guard)
    try:open('__unavailable__','rb')
    except PermissionError:pass
    else:raise AssertionError('filesystem_guard_missing')
    st=time.perf_counter_ns()
    with Image.open(io.BytesIO(data)) as im:
        result=analyse(im)
    out={'result':result,'input_bytes':len(data),'input_sha256':hashlib.sha256(data).hexdigest(),'selection_ns':time.perf_counter_ns()-st,'guard_denied_sentinel':True}
    sys.stdout.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
if __name__=='__main__':main()
