"""Float accumulation check, numerical comparisons limited to this synthetic film."""
from pathlib import Path
from fractions import Fraction as F
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated,hashed
from proof_io import unpack,unbox
import numpy as np
from film_capture import fixture
from verify_pixel import pixels
from linear_film import forecast
import encoded_camera as ec

FILM='fb25e722420e6864e56334dfef61d8471cf6c28ea26d75a4b47d2cd18e33278b'
POWER=F(50236,100000)


def interior(s,num):
    faces=np.full(s.size,-1,dtype=int)
    for i,f in enumerate(s.narrow[num]):
        for k,a in pixels(s,[s.shapes[num][v]for v in f]):
            if a==1:
                need(faces[k]<0)
                faces[k]=i
    return faces


def rms(x):
    return float(np.mean(np.square(x.astype(float)))**.5)


def compare(f,x):
    d=(f.astype(float)-x)*65535
    return dict(rms_16=rms(d),max_16=float(abs(d).max()),
                changes8=int(np.count_nonzero(np.rint(f.astype(float)*255)!=np.rint(x*255))))


def sq(arr):
    a,b,c=arr
    u=(a-c)**2
    v=(b-c)**2
    tp=int if u.dtype.kind=='i'else float
    return dict(initial=tp(u.sum()),trial=tp(v.sum()),gain=tp(u.sum()-v.sum()),worse=int(np.sum(v>u)),
                better=int(np.sum(v<u)))


def study(cases,nominal):
    keys=['before','after','goal']
    a=np.stack([unpack(cases[k]['films'],'<f4').reshape(69,-1)for k in keys])
    need(a.shape==(3,69,3850)and np.isfinite(a).all())
    averages=np.mean(a[:,5:],axis=1,dtype='f8')
    # Binary64 exactly represents the sum of the 64 films in this data.
    need(a.min()>0.125 and a.max()<1.)
    need(np.array_equal(averages*64*2**26,np.sum(np.rint(a[:,5:].astype(float)*2**26).astype('i8'),1)))
    entries=[('ideal',nominal),('whole',a[:,4]),('blocks',averages)]
    results={}
    for name,film in entries:
        f=film.astype('d')
        info=results[name]=dict(rms_all=compare(f,nominal),energy=sq(f))
        for b in (8,16):
            level=(1<<b)-1
            codes=np.floor(f*level+.5).astype('i8')
            discrepancy=np.count_nonzero(codes!=np.rint(nominal*level))
            item=info[str(b)]=dict(codes=sq(codes),changed_vs_ideal=int(discrepancy))
            if name=='whole':
                output=np.stack([unpack(cases[k]['known'][str(b)],'<u2')for k in keys]).astype('i8')
                item['png']=sq(output)
                item['full_code_diff']=int(np.count_nonzero(output!=codes))
                item['float32_code_diff']=int(np.count_nonzero(output!=np.rint(f.astype('<f4')*level)))
    return a,keys,averages,results


def film_audit(record):
    schedule=[['zero',0,1],['one',1,1],['left',0,256],['right',256,256],['plain',0,32768]]
    schedule+=[[f'p{i:03d}',512*i,512]for i in range(64)]
    need(record['schedule']==schedule and record['intensity']=='Raw float')
    s,L=fixture()
    need(list(s.box)==record['box'])
    ids=[0,2,4]
    layers=[s.exposure(i,L)for i in ids]
    light=ec.endpoints(layers,L,1<<50)
    p=float(POWER)
    ref=(light[:,0,0]*p+light[:,1,0]*(1-p))/(1<<50)
    a,keys,averages,results=study(record['cases'],ref)
    for b in [8,16]:
        check=ec.exact_codes(layers,L,POWER,(1<<b)-1)
        need(check['gain']==results['ideal'][str(b)]['codes']['gain'])
    cases={}
    for index,role in enumerate(keys):
        data=record['cases'][role]
        need(len(data['files'])==69 and len(data['seconds'])==69)
        x=ref[index]
        f=a[index]
        face=interior(s,ids[index])
        m=face>=0
        y=f[0,m]
        pred=forecast(y,{256,512,32768})
        dev=(f[4,m].astype(float)-x[m])*65535
        delta=(pred[32768].astype(float)-x[m])*65535
        stats=dict(first_two=int(np.sum(f[1,m]==y)),covered=int(m.sum()),
            distinct_faces=len(np.unique(face[m])),exact_left=int(np.sum(f[2,m]==pred[256])),
            exact_right=int(np.sum(f[3,m]==pred[256])),exact_first_block=int(np.sum(f[5,m]==pred[512])),
            exact_full=int(np.sum(f[4,m]==pred[32768])),prediction_rms_16=rms(dev-delta),
            prediction_max_16=float(abs(dev-delta).max()),correlation=float(np.corrcoef(dev,delta)[0,1]))
        cases[role]=dict(interior=stats,whole=compare(f[4],x),blocks=compare(averages[index],x),
            first_block=compare(f[5],x),first_halves=compare(np.mean(f[2:4],0,dtype='d'),f[5]),
            whole_interior=compare(f[4,m],x[m]),blocks_interior=compare(averages[index,m],x[m]),
            whole_boundary=compare(f[4,~m],x[~m]),blocks_boundary=compare(averages[index,~m],x[~m]),
            seconds=dict(whole=data['seconds'][4],blocks=sum(data['seconds'][5:]),total=data['total']))
    return dict(cases=cases,comparison=results,power=str(POWER),planes='one equal channel',
                exrs=69*3,roi=record['box'])


def audit():
    start=time.perf_counter()
    obj=unbox(HERE/'radiometry.json.gz',FILM)
    out=film_audit(obj)
    comp=out['comparison']
    print([(k,round(v['rms_all']['rms_16'],4),v['8']['codes']['gain'])for k,v in comp.items()])
    need(comp['whole']['8']['png']['gain']==69 and comp['ideal']['8']['codes']['gain']==-11)
    need(comp['blocks']['rms_all']['rms_16']<comp['whole']['rms_all']['rms_16'])
    return dict(out,sha256=FILM,seconds=time.perf_counter()-start)


if __name__=='__main__':
    ensure_isolated()
    obj=audit()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),obj))
