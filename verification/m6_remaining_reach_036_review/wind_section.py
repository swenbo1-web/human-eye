"""Exploratory read of an already saved Fengchi skin, with no healthy reference.

All four axes/scales are derived from the original registration before comparison.
The isolated skin arrays do not establish whole-scene visibility.
"""
from fractions import Fraction as F
from hashlib import file_digest
from itertools import combinations
from pathlib import Path
import json

import numpy as np

HERE=Path(__file__).resolve().parent
ARCHIVE=Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1")
OTHER=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REMAINING-REACH-036")
CONFIG=OTHER/"secondary/ordinary_001/fengchi/LIVE_EDITABLE.json"


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as s:
        return file_digest(s,"sha256").hexdigest()


def index(root, expected):
    p=root/"RAW_INVENTORY.json"
    assert sha(p)==expected
    return {Path(r["path"]).resolve(): r["sha256"] for r in read(p)["files"]}


def cross(p,q):
    return p[0]*q[1]-p[1]*q[0]


def cuts(world,faces,anchor,axis,radius):
    # Orthographic camera looks along -X. Parameter t is displacement along
    # world Y or Z. The other projected coordinate is held at the source mark.
    other=3-axis
    tri=world[faces]
    keep=np.ones(len(faces),dtype=bool)
    for k,lo,hi in ((axis,anchor[axis]-radius,anchor[axis]+radius),(other,anchor[other],anchor[other])):
        keep &= (tri[:,:,k].min(axis=1)<=np.nextafter(float(hi),np.inf))
        keep &= (tri[:,:,k].max(axis=1)>=np.nextafter(float(lo),-np.inf))
    spans=[]
    for face in np.flatnonzero(keep):
        pts=[[F(float(a)) for a in p] for p in tri[face]]
        px=[(p[axis]-anchor[axis],p[other]-anchor[other]) for p in pts]
        det=cross((px[1][0]-px[0][0],px[1][1]-px[0][1]),(px[2][0]-px[0][0],px[2][1]-px[0][1]))
        if not det:
            # A projected edge viewed exactly along itself has no stable interior.
            # Conservatively abstain if its actual projected segment can meet this line.
            xs=[a for a,b in px if b==0]
            for i,j in ((0,1),(1,2),(2,0)):
                x1,y1=px[i];x2,y2=px[j]
                if y1*y2<0:
                    xs.append((x1*y2-x2*y1)/(y2-y1))
            if xs and min(xs)<=radius and max(xs)>=-radius:
                return [],"edge_on_projection"
            continue
        weights=[(cross(px[i],px[j])/det,(px[i][1]-px[j][1])/det) for i,j in ((1,2),(2,0),(0,1))]
        lo,hi=-radius,radius
        for intercept,slope in weights:
            if slope>0:
                lo=max(lo,-intercept/slope)
            elif slope<0:
                hi=min(hi,-intercept/slope)
            elif intercept<0:
                hi=lo-1
                break
        if lo<=hi:
            z=sum(p[0]*w[0] for p,w in zip(pts,weights,strict=True))
            dz=sum(p[0]*w[1] for p,w in zip(pts,weights,strict=True))
            spans.append((lo,hi,z,dz,int(face),weights))
    return spans,None


def section(world,faces,material,anchor,axis,radius,registration,allowed,protected):
    spans,failure=cuts(world,faces,anchor,axis,radius)
    if failure:
        return {"status":failure}
    stops={-radius,F(0),radius}
    for lo,hi,*_ in spans:
        stops.update([lo,hi])
    for first,second in combinations(spans,2):
        if first[3]!=second[3]:
            t=(first[2]-second[2])/(second[3]-first[3])
            if max(first[0],second[0])<=t<=min(first[1],second[1]):
                stops.add(t)
    def first_hit(t):
        layers=[(s[2]+t*s[3],s) for s in spans if s[0]<=t<=s[1]]
        if not layers:
            return [],None
        top=max(x for x,s in layers)
        return [s for x,s in layers if x==top],top
    def permitted(face):
        corners=faces[face]
        return material[face]==material[registration] and all(v in allowed and v not in protected for v in corners)
    def rejected(face):
        corners=faces[face]
        return {"status":"crosses_unverified_or_protected_face","touches_hard_protection":any(v in protected for v in corners),
                "leaves_registered_region":any(v not in allowed for v in corners),"changes_material_slot":bool(material[face]!=material[registration])}
    last=None
    source_path=[]
    for left,right in zip(sorted(stops),sorted(stops)[1:]):
        winners,_=first_hit((left+right)/2)
        if len(winners)!=1:
            return {"status":"missing_or_multiple_first_surfaces"}
        s=winners[0]
        if not permitted(s[4]):
            return rejected(s[4])
        for t in (left,right):
            seam,height=first_hit(t)
            if height!=s[2]+s[3]*t or not all(permitted(v[4]) and
                    set(faces[v[4]]) & set(faces[s[4]]) for v in seam):
                return {"status":"boundary_not_fully_in_scope"}
        if last is not None and s[4]!=last[4]:
            if (len(set(faces[s[4]]) & set(faces[last[4]]))!=2 or s[2]+s[3]*left!=last[2]+last[3]*left):
                return {"status":"discontinuous_first_skin"}
        if last is None or s[4]!=last[4]:
            source_path.append(s[4])
        last=s
    depths=[];landmarks=[]
    for t in (-radius,F(0),radius):
        winners,h=first_hit(t)
        if len(winners)!=1 or not permitted(winners[0][4]):
            return {"status":"ambiguous_or_unbound_landmark"}
        s=winners[0];depths.append(h)
        landmarks.append({"face":s[4],"barycentric":[float(b+a*t) for b,a in s[5]]})
    if landmarks[1]["face"]!=registration:
        return {"status":"central_first_face_not_registered_skin"}
    sag=(sum(depths[::2])/2-depths[1])*1000
    profile=[]
    for t in sorted(stops):
        h=first_hit(t)[1]
        chord=depths[0]+(depths[2]-depths[0])*(t+radius)/(2*radius)
        profile.append((t,(h-chord)*1000))
    low_t,low_mm=min(profile,key=lambda v:(v[1],v[0]))
    on_low,low_depth=first_hit(low_t)
    low_world=list(anchor)
    low_world[0]=low_depth;low_world[axis]+=low_t
    return {"status":"sampled_subject_surface","offset_from_endpoint_line_mm":float(sag),"landmarks":landmarks,
            "continuous_face_path":source_path,"facing_world_x_m":[float(x) for x in depths],
            "lowest_on_profile":{"offset_mm":float(low_t*1000),"relative_height_mm":float(low_mm),
                                 "world":list(map(float,low_world)),"native_faces":[s[4] for s in on_low]},
            "section_offset_mm_vs_own_endpoint_line_mm":[[float(t*1000),float(h)] for t,h in profile]}


def run():
    pins=index(ARCHIVE,"2431b56bbc0b83281ae56577212a56ec2ae605a1bfd2f94672527aa146f6213b")
    pins.update(index(OTHER,"4d9cf599dc17bcd6c56b72734afd1596eec5cf5288d4613749647c3e4478e25c"))
    assert sha(CONFIG)==pins[CONFIG.resolve()]
    conf=read(CONFIG)["local_refine"]["registration"]
    assert conf["view_direction_outward"]==[1,0,0] and conf["units_m"]==1 and conf["frame"]==[0,0]
    reg=conf["source_triangle"]
    allowed=set(conf["transition_vertices"])
    hard=set(sum(conf["hard_regions"].values(),[]))
    stages={};source_pins={}
    for state in ("before","light","subtle"):
        folder=ARCHIVE/"fixture/independent_visual_002"/state
        for n in ("EVALUATED.npz","NATIVE_REOPEN.json"):
            p=folder/n
            assert sha(p)==pins[p.resolve()]
        source_pins[state]={n:pins[(folder/n).resolve()] for n in ("EVALUATED.npz","NATIVE_REOPEN.json")}
        with np.load(folder/"EVALUATED.npz") as native:
            matrix=native["matrix_world"];faces=native["native_triangles"];material=native["triangle_material_slots"]
            world=native["points"].astype(float)@matrix[:3,:3].T+matrix[:3,3]
        if state=="before":
            original=world.copy();original_faces=faces.copy();original_material=material.copy()
            weights=[F(v) for v in conf["barycentric"]]
            anchor=[sum(w*F(float(value)) for w,value in zip(weights,col,strict=True))/sum(weights)
                    for col in world[faces[reg]].T]
            assert np.linalg.norm(np.array(list(map(float,anchor)))-np.array(conf["point_world"]))<1e-6
        assert np.array_equal(faces,original_faces) and np.array_equal(material,original_material)
        assert faces[reg].tolist()==conf["source_vertices"]
        moved=set(np.flatnonzero(np.any(world!=original,axis=1)).tolist())
        assert moved<=allowed and not moved&hard
        stages[state]={"moved":len(moved),"sections":{}}
        for axis in (1,2):
            for divisor in (4,2):
                radius=F(str(conf["max_radius_m"]))/divisor
                label=f"{'YZ'[axis-1]}_{float(radius*1000):.2f}mm_halfspan"
                stages[state]["sections"][label]=section(world,faces,material,anchor,axis,radius,reg,allowed,hard)
    for state in ("light","subtle"):
        for label,s in stages[state]["sections"].items():
            b=stages["before"]["sections"][label]
            if s["status"]==b["status"]=="sampled_subject_surface":
                assert [a["face"] for a in b["landmarks"]]==[a["face"] for a in s["landmarks"]]
                # This is a fixed projected section. Record, do not conceal, the small
                # possible shift of material coordinates under the frozen sight lines.
                drift=[]
                for a,z in zip(b["landmarks"],s["landmarks"],strict=True):
                    diff=np.array(a["barycentric"])-np.array(z["barycentric"])
                    drift.append(float(np.linalg.norm(diff@original[faces[a["face"]]])*1000))
                s["max_landmark_material_drift_mm"]=max(drift)
                s["change_before_minus_current_mm"]=b["offset_from_endpoint_line_mm"]-s["offset_from_endpoint_line_mm"]
                s["center_motion_mm"]=(s["facing_world_x_m"][1]-b["facing_world_x_m"][1])*1000
    return {"registered_face":reg,"input_hashes":source_pins,"local_axis":[1,0,0],"stages":stages,
            "scope":"Subject mesh only. No other scene occluders tested. No anatomical target or quality judgment."}


if __name__=="__main__":
    data=run()
    (HERE/"WIND_SECTIONS.json").write_bytes((json.dumps(data,indent=2)+"\n").encode())
    for state,entry in data["stages"].items():
        print(state,entry["moved"],[(k,round(s["offset_from_endpoint_line_mm"],5) if "offset_from_endpoint_line_mm" in s else s["status"]) for k,s in entry["sections"].items()])
