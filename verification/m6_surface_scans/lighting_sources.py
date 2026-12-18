"""Acquire only previously accepted strokes. Full truth is given only to the scorer."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need
import proof_io as io
import prospect_names
import prospect_check as old
import prospect_protocol as pc

P=('prospect.json.gz',old.CHARTS)
S=('prospect_evidence.json.gz','2ebb611d0d8d74ab46d66e4007e10d8936c2fb678c32935cab1b1b3a750480d7')
X=('later.json.gz','570a75a5b7b875bf603dceb69f3b7efdff0c76ca9d4201db55ad231642bcb53e')
F=('later_evidence.json.gz','2a4e8c3483c487ae9b5c818a1f4f87f27c8682c685950f416ba2fb3c2335e01a')
W=('alternate_evidence.json.gz','85861f1c0dc3b8e7632439931f3a4de065f67cec83b4766c6929a3d3f5f497bf')


def strokes():
    prospect_names.install()
    book,d,a,b,w=(io.unbox(HERE/name,sig)for name,sig in (P,S,X,F,W))
    out={}
    for sheet,actual,moves,arm in [(book,d,d,'H'),(a,b,b,'H'),(a,b,w,'W')]:
        for k in sheet['ordered']:
            if k not in moves['histories']:
                continue
            j=pc.job(sheet,k)
            t=old.truth(actual,k,j)
            traj=moves['histories'][k]
            item=moves['measurements'][(traj[arm]if arm!='W'else traj)[-1]]
            answers=dict(item['prior_heights'])
            if item['evidence']['status']=='constructed':
                y=io.key(j.xyz,item['evidence']['row']['key'])
                on=j.xyz.copy()
                on[:,2]=io.endpoint(j,y)
                need(k not in out and np.all(j.xyz[:,:2]==t.target[:,:2]))
                out[k]=j,answers,on,t.target
    need(len(out)==29)
    return out


def interval(j,answers):
    source=j.target.copy()
    radius=np.full(j.n,.008)
    for i,code in answers.items():
        need(code in pc.ps.alphabet(j,i))
        source[i,2]=code/(1<<20)
        radius[i]=.0005
    return source,radius
