"""Continuum candidates from the completed one-light study, all 29 named cases."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import verify_relit as vr
import lamp_search as lse
import one_more as om
import lamp_proof as lp
from lighting_sources import io,interval
from paths import need


def cases():
    data,old=vr.load()
    for name,(j,ans,current,real)in old.items():
        action='initial'
        if name in data:
            if name=='X382v-base':
                _,ans,choice=om.calibration()
                ans=ans|{849:-998}
                action='last'
                key=choice[849]['key']
            else:
                key=data[name]['point']['trial']['row']['key']
                action='point'
            current=j.xyz.copy()
            current[:,2]=io.endpoint(j,io.key(j.xyz,key))
        c,r=interval(j,ans)
        need(np.max(1000*abs(c[:,2]-real[:,2])-r)<=0)
        yield name,action,j,ans,current,c,r,real


def trial(row,measured):
    _,_,j,ans,on,c,r,real=row
    return lse.Trial(j.xyz,on,real if measured else c,j.patch,r*0 if measured else r)


def whole(row,radius,measured):
    # Prove full front illumination on every altered face by raw products at
    # all exact height corners. Summing arbitrary lights then equals one
    # effective light, up to a positive scalar.
    _,_,j,ans,y,c,r,real=row
    table,scale=lp.face_table(j.xyz,y,real if measured else c,j.patch,set(ans),measured)
    cut=0
    for f in table:
        need(not f.zero)
        def reaches(n):
            return n[2]>=radius*(abs(n[0])+abs(n[1]))
        bad=any(not reaches(lp.det(*(lp.units(g[i],scale)for i in f.verts)))for g in (j.xyz,y))
        for signs in lp.BITS:
            bad|=not reaches(lp.add(f.raw,lp.metric(f.noise,signs)))
        cut+=int(bad)
    return len(table),cut
