"""Recreate the four open holdouts, closed control and separate finite-thickness control."""
from collections import Counter, defaultdict
import argparse
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import math

O = F(4)
ORG = (F(5,2), F(-3,4), F(3,8))
FX = F(1,32)
TARGET = [(-FX,-FX),(FX,-FX),(F(0),FX)]
R0 = [[1,0,0],[0,1,0],[0,0,1]]
R1 = [[0,0,1],[1,0,0],[0,1,0]]
R2 = [[F(4,5),0,F(3,5)], [0,1,0], [-F(3,5),0,F(4,5)]]

def point(x,y):
    return (F(x,64),F(y,64))

def coords(seq):
    return [point(x,y) for x,y in seq]

triangle = coords([(36,12),(59,17),(45,35)])
skew = coords([(-96,-43),(-79,-47),(-71,-30),(-92,-26)])
ell = coords([(78,37),(113,37),(113,45),(86,45),(86,69),(78,69)])
decoy = coords([(34,-37),(61,-37),(61,-13),(34,-13)])
other = coords([(-90,24),(-68,23),(-74,41),(-85,40)])
CASES = [
    ("k1", "triangle", R0, [triangle], [], point(46,22)),
    ("k2", "oblique_quadrilateral", R1, [skew], [], point(-84,-36)),
    ("k3", "concave_L", R2, [ell], [], point(82,55)),
    ("k4", "two_holes_one_blocked", R0, [decoy,other], [0], point(-79,32)),
    ("k5", "two_holes_both_blocked", R0, [decoy,other], [0,1], None),
]

def edges(poly):
    return zip(poly,poly[1:]+poly[:1])

def contains(poly,p):
    x,y=p
    count = sum(1 for (ax,ay),(bx,by) in edges(poly) if (ay>y)!=(by>y)
                and (bx-ax)*(y-ay)/(by-ay)+ax>x)
    return count%2==1

def y_at(e,x):
    (ax,ay),(bx,by)=e
    return ay+(by-ay)*(x-ax)/(bx-ax)

class Mesh:
    def __init__(self):
        self.vertices=[]; self.lookup={}; self.faces=[]
    def vertex(self,p):
        p=tuple(p)
        if p not in self.lookup:
            self.lookup[p]=len(self.vertices)
            self.vertices.append(p)
        return self.lookup[p]
    def tri(self,a,b,c):
        idx=[self.vertex(p) for p in (a,b,c)]
        assert len(set(idx))==3
        self.faces.append(idx)
    def quad(self,a,b,c,d):
        self.tri(a,b,c); self.tri(a,c,d)

def make_shell(holes):
    mesh=Mesh()
    lines=[e for p in holes for e in edges(p)]
    xs=sorted({-O,O}|{x for p in holes for x,_ in p})
    def side_levels(x):
        ys={-O,O}
        for e in lines:
            ax,ay=e[0]; bx,by=e[1]
            if ax==bx==x:
                ys.update((ay,by))
            elif ax!=bx and min(ax,bx)<=x<=max(ax,bx):
                ys.add(y_at(e,x))
        return sorted(ys)
    for lo,hi in zip(xs,xs[1:]):
        mid=(lo+hi)/2
        top=((-O,O),(O,O)); bottom=((-O,-O),(O,-O))
        cross=[bottom,top]+[e for e in lines if min(e[0][0],e[1][0])<mid<max(e[0][0],e[1][0])]
        cross.sort(key=lambda e:y_at(e,mid))
        for low,high in zip(cross,cross[1:]):
            cy=(y_at(low,mid)+y_at(high,mid))/2
            if any(contains(h,(mid,cy)) for h in holes):continue
            right=[(hi,y) for y in side_levels(hi) if y_at(low,hi)<=y<=y_at(high,hi)]
            left=[(lo,y) for y in reversed(side_levels(lo)) if y_at(low,lo)<=y<=y_at(high,lo)]
            polygon=right+left
            for a,b in edges(polygon):
                mesh.tri((mid,cy,1),(*a,1),(*b,1))
    counts=Counter(tuple(sorted([fa[i],fa[(i+1)%3]])) for fa in mesh.faces for i in range(3))
    exterior=[]
    for (a,b),n in counts.items():
        if n!=1:continue
        p,q=mesh.vertices[a],mesh.vertices[b]
        if any(p[j]==q[j] and abs(p[j])==O for j in (0,1)):exterior.append((p,q))
    for p,q in exterior:
        lowp=(*p[:2],-1); lowq=(*q[:2],-1)
        mesh.quad(p,q,lowq,lowp)
        mesh.tri((0,0,-1),lowq,lowp)
    return mesh

def data_for(case,shape,rotation,holes,blocked,witness):
    def world(p):
        return [float(o+sum(i*j for i,j in zip(row,p))) for o,row in zip(ORG,rotation)]
    def export(mesh,key,name):
        return {"object_id":key,"name":name,"vertices":[world(p) for p in mesh.vertices],"faces":mesh.faces}
    part=Mesh()
    for z in [0,F(-7,8)]:part.tri(*[(*p,z) for p in TARGET])
    gauge=Mesh(); gauge.tri(*[(*p,F(-1,4)) for p in TARGET])
    meshes=[export(part,"A","Piece"),export(gauge,"B","Reference"),export(make_shell(holes),"C","Block")]
    baffles=[]
    for idx in blocked:
        ring=holes[idx]
        # At half height every ray segment from any point in the target to
        # this entire aperture is contained in the resulting rectangle.
        xs=[(u+x)/2 for u,v in ring for x,y in TARGET]
        ys=[(v+y)/2 for u,v in ring for x,y in TARGET]
        xl,xh=min(xs)-FX,max(xs)+FX
        yl,yh=min(ys)-FX,max(ys)+FX
        baffle=[(xl,yl),(xh,yl),(xh,yh),(xl,yh)]
        panel=Mesh(); panel.quad(*[(*pt,F(1,2)) for pt in baffle])
        meshes.append(export(panel,"D"+str(idx),"Panel"+str(idx+1)))
        baffles.append(baffle)
    if witness:
        # Parallel rays from all three target vertices make it through the
        # same real opening and miss every baffle. Their centre is a known
        # good view for calibration; it never enters the public tool request.
        assert all(any(contains(h,(witness[0]+x,witness[1]+y)) for h in holes) for x,y in TARGET)
        assert not any(contains(b,(witness[0]/2+x,witness[1]/2+y)) for x,y in TARGET for b in baffles)
    def plain_poly(poly):return [[float(x),float(y)] for x,y in poly]
    signature=digest(canonical(meshes))
    obj={m["object_id"]:str(i+1) for i,m in enumerate(meshes)}
    display={"schema":"blender-viewport-display-v1","scope":"active_view_layer","status":"captured",
             "view_layer":{"name":"Layer","instance_id":"v1"},
             "objects":[{"host_id":m["object_id"],"instance_id":obj[m["object_id"]],
                         "visible_get":m["name"]!="Reference"} for m in meshes]}
    display["sha256"]=digest(canonical(display))
    capture={"unit":"m","coordinate_frame":"world","source":"blender","revision":"offline:"+signature,
             "host_identity":{"schema_version":"1.0","document_epoch":signature,"capture_scope":"complete_scene_meshes","object_instances":obj},
             "capture_state":{"instance_id":"capt-"+signature[:16],"epoch":1,"revision":1,"selection_key":"scene"},
             "display_snapshot":display,"meshes":meshes}
    return {"id":case,"shape":shape,"capture":capture,"rotation":[list(map(float,row)) for row in rotation],
            "origin":list(map(float,ORG)),"holes":[plain_poly(p) for p in holes],"baffles":[plain_poly(p) for p in baffles],
            "clear_direction_world":None if witness is None else [float(sum(a*b for a,b in zip(row,(*witness,1)))) for row in rotation],
            "clear_hole_indices":[i for i in range(len(holes)) if i not in blocked],"expected_gap_m":.25,
            "arguments":{"query":{"mode":"active_observation","objects":[{"name":"Piece"}],
                         "focus":{"task_region":{"reference":{"name":"Reference"},"relation":"nearest_surface"}}},
                         "include_image":True,"response_detail":"full"}}

def canonical(data):return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(raw):return sha256(raw).hexdigest()

def create_holdouts(output):
    output.mkdir(exist_ok=False)
    pins={}
    for case in CASES:
        data=data_for(*case)
        raw=canonical(data); out=output/(case[0]+".json");out.write_bytes(raw)
        pins[case[0]]={"sha256":digest(raw),"shape":data["shape"],"open":bool(data["clear_direction_world"]),
                      "geometry":data["capture"]["host_identity"]["document_epoch"]}
    (output/"INDEX.json").write_bytes(canonical(pins))
    print(digest((output/"INDEX.json").read_bytes()),[(k,v['shape']) for k,v in pins.items()])


def incidences(faces):
    out=defaultdict(list)
    for idx,face in enumerate(faces):
        for a,b in zip(face,face[1:]+face[:1]):
            out[min(a,b),max(a,b)].append((idx,1 if a<b else -1))
    return out

def orient(faces):
    edges=incidences(faces)
    assert all(len(v) in (1,2) for v in edges.values())
    n=defaultdict(list)
    for entries in edges.values():
        if len(entries)==2:
            (a,sa),(b,sb)=entries
            n[a].append((b,-sa*sb));n[b].append((a,-sa*sb))
    sign={0:1}; todo=[0]
    while todo:
        a=todo.pop()
        for b,mult in n[a]:
            expect=sign[a]*mult
            if b in sign: assert sign[b]==expect
            else: sign[b]=expect; todo.append(b)
    assert len(sign)==len(faces)
    return [f if sign[i]==1 else f[::-1] for i,f in enumerate(faces)]

def create_thick_holdout(output):
    import numpy as np
    folder=output/"postinspection";folder.mkdir(exist_ok=False)
    base=output/"frozen"/"k1.json"
    d=json.loads(base.read_bytes()); shell=d["capture"]["meshes"][2]
    vs=np.asarray(shell["vertices"]);org=np.asarray(d["origin"])
    faces=orient(shell["faces"]);edges=incidences(faces)
    boundary=[(a,b) for (a,b),inc in edges.items() if len(inc)==1]
    assert len(boundary)>=3
    n=len(vs); factor=15/16
    allv=np.vstack([vs,org+factor*(vs-org)])
    allf=faces+[[n+i for i in reversed(f)] for f in faces]
    for a,b in boundary: allf.extend(([a,b,b+n],[a,b+n,a+n]))
    allf=orient(allf)
    v1,v2,v3=allv[np.asarray(allf)].transpose(1,0,2)
    volume=(v1*np.cross(v2,v3)).sum()/6
    if volume<0:allf=[f[::-1] for f in allf];volume=-volume
    assert volume>0 and all(len(inc)==2 and sum(s for _,s in inc)==0 for inc in incidences(allf).values())
    shell["vertices"]=allv.tolist();shell["faces"]=allf
    d["id"]="w1"; d["shape"]="closed_manifold_with_triangular_tunnel";d["inner_scale"]=factor
    meshes=d["capture"]["meshes"];sig=sha256(canonical(meshes)).hexdigest()
    cap=d["capture"];cap["revision"]="offline:"+sig;cap["capture_state"]["instance_id"]="capt-"+sig[:16]
    cap["host_identity"]["document_epoch"]=sig
    serialized=canonical(d); (folder/"w1.json").write_bytes(serialized)
    entry={"w1":{"sha256":sha256(serialized).hexdigest(),"shape":d["shape"],"open":True,"derived_from_sha256":sha256(base.read_bytes()).hexdigest(),
                "faces":len(allf),"edges":len(incidences(allf)),"one_sided_edges":0,"connected_consistently_oriented":True,
                "enclosed_wall_material_volume_m3":float(volume),"roof_thickness_m":1-factor,"stratum":"postinspection_separate_from_frozen_four"}}
    (folder/"INDEX.json").write_bytes(canonical(entry)); print(entry)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,help="a new directory under your experiment workspace")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    create_holdouts(args.output/"frozen")
    create_thick_holdout(args.output)
