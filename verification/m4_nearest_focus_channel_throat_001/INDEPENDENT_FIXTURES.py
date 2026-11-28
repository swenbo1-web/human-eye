"""Generate six closed passages for the independent intermediate-section camera trial."""
import argparse
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
import random

ORIGIN = (Q(3,2), Q(-1,4), Q(5,8))
TARGET = [(-Q(1,32),-Q(1,32)),(Q(1,32),-Q(1,32)),(0,Q(1,32))]
UP = [[1,0,0],[0,1,0],[0,0,1]]
SIDE = [[0,0,1],[1,0,0],[0,1,0]]
TILTED = [[Q(4,5),0,Q(3,5)],[0,1,0],[-Q(3,5),0,Q(4,5)]]

def grid(x,y):
    return (Q(x,64),Q(y,64))

def rectangle(x0,y0,x1,y1):
    return [grid(x0,y0),grid(x1,y0),grid(x1,y1),grid(x0,y1)]

def ring(depth,slopes,tilt_x=0,tilt_y=0):
    return {"depth":Q(depth),"tilt_x":Q(tilt_x),"tilt_y":Q(tilt_y),"slopes":slopes}

def pentagon(cx,cy,rx,ry):
    return [grid(x,y) for x,y in ((cx-rx,cy-ry//2),(cx-rx//2,cy-ry),
                                 (cx+rx,cy-ry),(cx+rx,cy+ry),(cx-rx,cy+ry))]

def diagonal_slot(cx,cy):
    long,short=18,3
    return [grid(cx+a*long+b*short,cy-a*long+b*short)
            for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]

# All coordinates describe input meshes. Calibration directions are consumed
# only in the independent oracle and are absent from the service requests.
wide1=rectangle(52,-56,100,-16)
single=[ring("5/8",wide1),ring("13/16",rectangle(92,-29,106,-12)),ring(1,wide1)]
wide2=rectangle(24,-116,68,-62)
double=[ring("9/16",wide2),ring("3/4",rectangle(50,-112,76,-88)),
        ring("15/16",rectangle(38,-125,60,-103)),ring("9/8",wide2)]
wide3=pentagon(-78,-49,27,25)
skew=[ring("5/8",wide3),ring("13/16",pentagon(-99,-30,10,9),"1/32","-1/64"),ring(1,wide3)]
around_y=[[0,-1,0],[0,0,1],[-1,0,0]]
negative_width=rectangle(-120,12,-60,52)
blocked_twice=[ring("5/8",negative_width),ring("3/4",rectangle(-117,17,-96,45)),
               ring("15/16",rectangle(-82,19,-63,46)),ring("9/8",negative_width)]
wide6=rectangle(31,0,97,70)
diagonal=[ring("5/8",wide6),ring("3/4",diagonal_slot(54,25)),
          ring("15/16",diagonal_slot(65,37)),ring("9/8",wide6)]
CASES=[
    ("j1","one_displaced_throat",UP,single,grid(96,-22)),
    ("j2","two_different_bottlenecks",SIDE,double,grid(55,-108)),
    ("j3","tilted_pentagonal_internal_section",around_y,skew,grid(-98,-30)),
    ("j4","same_solid_as_j1_with_refined_bore_walls",UP,single,grid(96,-22)),
    ("j5","two_incompatible_internal_sections",UP,blocked_twice,None),
    ("j6","oblique_angular_intervals_are_disjoint",SIDE,diagonal,None),
]

def canonical(value):
    return json.dumps(value,separators=(",",":"),sort_keys=True,allow_nan=False).encode()

def incidences(faces):
    directions=defaultdict(list)
    for index,face in enumerate(faces):
        for a,b in zip(face,face[1:]+face[:1]):
            directions[min(a,b),max(a,b)].append((index,1 if a<b else -1))
    return directions

def orient_closed(faces):
    edges=incidences(faces)
    assert all(len(entries)==2 for entries in edges.values())
    neighbours=defaultdict(list)
    for (a,sa),(b,sb) in edges.values():
        neighbours[a].append((b,-sa*sb)); neighbours[b].append((a,-sa*sb))
    sign={0:1}; pending=[0]
    while pending:
        a=pending.pop()
        for b,multiplier in neighbours[a]:
            expected=sign[a]*multiplier
            if b in sign:
                assert sign[b]==expected
            else:
                sign[b]=expected
                pending.append(b)
    assert len(sign)==len(faces)
    return [face if sign[i]==1 else list(reversed(face)) for i,face in enumerate(faces)]

def rim_points(section):
    pts=[]
    for u,v in section["slopes"]:
        depth=section["depth"]/(1-section["tilt_x"]*u-section["tilt_y"]*v)
        pts.append((depth*u,depth*v,depth))
    return pts

def material(sections):
    vertices=[]; faces=[]; index={}
    def vertex(point):
        point=tuple(point)
        if point not in index:
            index[point]=len(vertices); vertices.append(point)
        return index[point]
    def tri(a,b,c):
        face=[vertex(a),vertex(b),vertex(c)]
        assert len(set(face))==3
        faces.append(face)
    def strip(a,b,phase):
        assert len(a)==len(b)
        for i in range(len(a)):
            j=(i+1)%len(a)
            if (i+phase)%2:
                tri(a[i],a[j],b[i]);tri(a[j],b[j],b[i])
            else:
                tri(a[i],a[j],b[j]);tri(a[i],b[j],b[i])
    rims=[rim_points(section) for section in sections]
    if len(rims[0])==4:
        exterior=[(-6,-6),(6,-6),(6,6),(-6,6)]
    else:
        exterior=[(-6,-6),(4,-7),(7,-1),(4,6),(-6,6)]
    def chamber(section,rim,scale,floor,phase):
        xy=[(scale*x,scale*y) for x,y in exterior]
        roof=[(x,y,section["depth"]+section["tilt_x"]*x+section["tilt_y"]*y) for x,y in xy]
        bottom=[(x,y,floor) for x,y in xy]
        strip(roof,rim,phase)
        strip(roof,bottom,phase+1)
        for a,b in zip(bottom,bottom[1:]+bottom[:1]):
            tri(a,b,(0,0,floor))
    chamber(sections[-1],rims[-1],Q(1),Q(-2),1)
    chamber(sections[0],rims[0],Q(7,8),Q(-3,2),0)
    for i,(a,b) in enumerate(zip(rims,rims[1:])):
        strip(a,b,i)
    faces=orient_closed(faces)
    def det(a,b,c):
        return sum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-b[(i+2)%3]*c[(i+1)%3]) for i in range(3))
    volume=sum(det(*[vertices[i] for i in face]) for face in faces)/6
    assert volume
    if volume<0:faces=[f[::-1] for f in faces]
    incid=incidences(faces)
    assert all(len(v)==2 and sum(s for _,s in v)==0 for v in incid.values())
    return vertices,faces,{"triangles":len(faces),"edges":len(incid),"one_sided_edges":0,
                           "connected_oriented":True,"material_volume_m3":float(abs(volume))}

def shuffle_rows(vertices,faces,seed):
    rng=random.Random(seed)
    permutation=list(range(len(vertices)));rng.shuffle(permutation)
    position={old:new for new,old in enumerate(permutation)}
    reordered=[]
    for tri in faces:
        idx=[position[i] for i in tri]
        shift=rng.randrange(3);reordered.append(idx[shift:]+idx[:shift])
    rng.shuffle(reordered)
    return [vertices[old] for old in permutation],reordered

def necessary_intervals(sections,axis):
    a,b=axis
    t=[a*x+b*y for x,y in TARGET]
    limits=[]
    for sec in sections:
        assert sec["tilt_x"]==sec["tilt_y"]==0
        h=sec["depth"]
        points=[a*x+b*y for x,y in sec["slopes"]]
        limits.append((min(points)-max(t)/h,max(points)-min(t)/h))
    assert max(lo for lo,hi in limits)>min(hi for lo,hi in limits)
    return [[float(lo),float(hi)] for lo,hi in limits]

def refine_bore(vertices,faces,sections):
    rims={v for sec in sections for v in rim_points(sec)}
    result=[]
    count=0
    for face in faces:
        a,b,c=[vertices[i] for i in face]
        if all(v in rims for v in (a,b,c)):
            point=tuple((2*x+y+z)/4 for x,y,z in zip(a,b,c))
            assert point not in vertices
            j=len(vertices);vertices.append(point)
            ia,ib,ic=face
            result.extend(([ia,ib,j],[ib,ic,j],[ic,ia,j]))
            count+=1
        else: result.append(face)
    assert count==16
    incidence=incidences(result)
    assert all(len(adj)==2 and adj[0][1]==-adj[1][1] for adj in incidence.values())
    return result,count

def build_case(key,description,rotation,sections,witness):
    def world(v):
        return [float(origin+sum(a*b for a,b in zip(row,v))) for origin,row in zip(ORIGIN,rotation)]
    shell,faces,topology=material(sections)
    if key=="j4":
        faces,split=refine_bore(shell,faces,sections)
        topology.update(triangles=len(faces),edges=len(incidences(faces)),subdivided_wall_faces=split)
    shell,faces=shuffle_rows(shell,faces,1195+int(key[1:]))
    target=[world((*p,z)) for z in (0,Q(-7,8)) for p in TARGET]
    ref=[world((*p,Q(-1,4))) for p in TARGET]
    meshes=[{"object_id":"A","name":"Piece","vertices":target,"faces":[[0,1,2],[3,4,5]]},
            {"object_id":"B","name":"Reference","vertices":ref,"faces":[[0,1,2]]},
            {"object_id":"C","name":"Shell","vertices":[world(p) for p in shell],"faces":faces}]
    sig=sha256(canonical(meshes)).hexdigest()
    display={"schema":"blender-viewport-display-v1","scope":"active_view_layer","status":"captured",
             "view_layer":{"name":"Layer","instance_id":"v1"},"objects":[{"host_id":m["object_id"],"instance_id":str(i),
              "visible_get":i!=2} for i,m in enumerate(meshes,start=1)]}
    display["sha256"]=sha256(canonical(display)).hexdigest()
    cap={"unit":"m","coordinate_frame":"world","source":"blender","revision":"offline:"+sig,
         "host_identity":{"schema_version":"1.0","capture_scope":"complete_scene_meshes","document_epoch":sig,
                          "object_instances":{"A":"1","B":"2","C":"3"}},
         "capture_state":{"instance_id":"capt-"+sig[:16],"epoch":1,"revision":1,"selection_key":"scene"},
         "display_snapshot":display,"meshes":meshes}
    sections_data=[]
    for section in sections:
        points=rim_points(section)
        sections_data.append({"plane":[float(section[k]) for k in ("depth","tilt_x","tilt_y")],
                         "local_ring_xyz":[[float(x) for x in p] for p in points]})
    direction=None if witness is None else [float(sum(a*b for a,b in zip(row,(*witness,1)))) for row in rotation]
    return {"id":key,"shape":description,"capture":cap,"origin":list(map(float,ORIGIN)),
            "rotation":[list(map(float,row)) for row in rotation],"sections":sections_data,"topology":topology,
            "separating_axis":None if witness else ([1,1] if key=="j6" else [1,0]),
            "necessary_angular_intervals":None if witness else necessary_intervals(sections,(1,1) if key=="j6" else (1,0)),
            "clear_direction_world":direction,"expected_gap_m":.25,
            "arguments":{"query":{"mode":"active_observation","objects":[{"name":"Piece"}],
                "focus":{"task_region":{"reference":{"name":"Reference"},"relation":"nearest_surface"}}},
                "response_detail":"full","include_image":True}}

def generate(output):
    output.mkdir(parents=True,exist_ok=False);items={}
    for spec in CASES:
        row=build_case(*spec);payload=canonical(row)
        (output/(row["id"]+".json")).write_bytes(payload)
        items[row["id"]]={"sha256":sha256(payload).hexdigest(),"shape":row["shape"],"open":row["clear_direction_world"] is not None,
                          "section_count":len(row["sections"]),"displayed_mesh_signature":row["capture"]["host_identity"]["document_epoch"]}
    (output/"INDEX.json").write_bytes(canonical(items))
    print("Six input files;",sha256(canonical(items)).hexdigest())
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,required=True,help="a new directory in your experiment root")
    generate(cli.parse_args().output)
