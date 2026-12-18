"""Portable replay using two different local support and interpolation bounds."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import beam_audit
import beam_case
import numpy as np
from copy import deepcopy
from lighting_sources import io,strokes,interval,W

DIGEST='602a000f9d0e8eb86a32050d1aacd0b534b0c55d60a7f9c47204437a2cff4ce8'


def run():
    z=io.unbox(HERE/'beam.json.gz',DIGEST)
    k=z['case']
    a=z['witness']
    need(k==beam_case.CASE and z['input']==W[1])
    j,ans,y,_=strokes()[k]
    need(len(ans)==16)
    center,width=interval(j,ans)
    row,=a['images']
    signs=dict(row['samples'])
    need(set(signs)<=set(j.patch.flatten()))
    t=beam_case.prove(j,ans,a)
    need({str(i):h for i,h in t.pop('faces').items()}==z['bound']['faces'])
    need(t=={p:q for p,q in z['bound'].items()if p!='faces'})
    v=beam_audit.certify(j,ans,a,7,350000,2500)
    v.pop('local')
    gap=beam_case.GY-max(v['upper_pm'],t['upper_pm'])
    need(gap>0)
    lower=gap*t['price_den']//t['positive_price']
    need(lower>0)
    # This target is a corner of the uncertainty box for illumination.
    # It need not coincide with the objective witness or the disclosed asset.
    scene=center.copy()
    for i,s in signs.items():
        scene[i,2]+=.001*s*width[i]
    frames=[]
    for pts in (j.xyz,y,scene):
        tr=pts[j.patch]*1000
        n=np.cross(tr[:,1]-tr[:,0],tr[:,2]-tr[:,0])
        area=n[:,2]*.5
        ray=np.array(beam_case.LEFT,dtype=float)
        direct=n@ray/(np.linalg.norm(n,axis=1)*np.linalg.norm(ray))
        frames.append(np.maximum(0,direct))
    before,after,goal=frames
    example=[float(area@((a-goal)**2))for a in (before,after)]
    controls=[]
    for attack in ('sign','outside','repeated','weight','location'):
        altered=deepcopy(a)
        img=altered['images'][0]
        if attack=='sign':
            img['samples'][0][1]=2
        if attack=='outside':
            img['samples'][0][0]=j.n
        if attack=='repeated':
            img['samples'].append(img['samples'][0])
        if attack=='weight':
            img['weight']=-1
        if attack=='location':
            img['point']=[-13,0,4]
        try:
            beam_case.sc.Bound(j,ans,altered)
        except ValueError:
            controls.append(attack)
    need(len(controls)==5)
    return dict(source=DIGEST,case=k,answers=len(ans),vertices=len(j.free),faces=len(j.actual_faces),
                beam=list(beam_case.LEFT),taylor=t,conic=v,controls=controls,
                lower_excess_pm2=lower,example_squared=example)


if __name__=='__main__':
    ensure_isolated()
    report=run()
    print(report)
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),report))
