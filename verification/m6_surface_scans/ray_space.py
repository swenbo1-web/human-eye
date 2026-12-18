"""All extreme rays of the sampled-light cone for a fixed triplet of meshes.

A horizon from any of the three corresponding normals can change the slope
of the response. Include every intersection within the closed square, not
a finite approximation grid. Interior points in each cell are then positive
combinations of its vertices. The ordered orientation of all rays is +Z.
"""
from math import gcd
from itertools import combinations
import numpy as np
import mixed_bounds as mb
from paths import need


def line(a):
    h=gcd(*a)
    return tuple(q//h for q in a)


def cross(g,h):
    a,b,c=g
    d,e,f=h
    return b*f-c*e,c*d-a*f,a*e-b*d


def horizon(rows,w):
    border=[(1,0,w),(-1,0,w),(0,1,w),(0,-1,w)]
    planes=set(border)
    for face in rows:
        for x,y,z in face:
            need(z>0)
            if z<=w*(abs(x)+abs(y)):
                planes.add(line((x,y,z)))
    result=set()
    for u,v in combinations(sorted(planes),2):
        x,y,z=cross(u,v)
        if z and max(abs(x),abs(y))<=w*abs(z):
            result.add(line((x,y,z)if z>0 else (-x,-y,-z)))
    need(len(result)>=4)
    return sorted(result)


def from_real(row,w):
    _,_,j,_,on,_,_,_=row
    ids=set(i for t in j.patch.tolist()if any(j.xyz[l,2]!=on[l,2]for l in t)for i in t)
    rows,den=mb.edges(row,[0]*len(ids),True)
    # A face with unchanged normal contributes exactly zero regardless of T.
    faces=[f for f in rows if f[0]!=f[1]]
    return faces,den,horizon(faces,w)


def responses(rows,unit,rays):
    area=np.sqrt([f[0][2]/(2*unit**2)*1e6 for f in rows])
    pts=np.asarray(rays,dtype=float)
    pts/=pts[:,2:3]
    def light(mask):
        n=np.array([f[mask]for f in rows],float)
        n/=np.linalg.norm(n,axis=1)[:,None]
        return np.maximum(pts@n.T,0.)
    u,v,t=map(light,range(3))
    return (u-t)*area,(v-t)*area
