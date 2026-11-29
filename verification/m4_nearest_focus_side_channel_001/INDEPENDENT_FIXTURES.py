"""Build seven deterministic tests for finding a view along the side of a reentrant channel."""
import argparse
from fractions import Fraction as Q
from hashlib import sha256
import importlib.util
from pathlib import Path

OBLIQUE_SHA = "ab449810f1e1fbb1c29a2fb9625f1a85f6aae8632b13ddc70f82b1b1ea4aaba3"

def load_builders(oblique, throat):
    assert sha256(oblique.read_bytes()).hexdigest() == OBLIQUE_SHA
    spec = importlib.util.spec_from_file_location("held_oblique_shapes", oblique)
    shapes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shapes)
    base = shapes.load_builder(throat)
    previous_outer = shapes.outer_polygon
    def outer(n):
        if n != 12:
            return previous_outer(n)
        return [(-7,-6),(7,-6),(8,2),(7,4),(6,5),(4,Q(13,2)),(2,Q(15,2)),(0,8),
                (-2,Q(15,2)),(-4,Q(13,2)),(-6,5),(-7,3)]
    shapes.outer_polygon = outer
    base.material = lambda sections:shapes.loft(base,sections)
    return base

def shapes(g):
    def pts(values):
        return [g.grid(x,y) for x,y in values]
    def arch(x,y,rx,ry):
        return pts([(x-rx,y-ry),(x+rx,y-ry),(x+rx,y+ry-6),(x+rx//2,y+ry),(x+rx//5,y+ry+2),
                    (x-rx//5,y+ry+2),(x-rx//2,y+ry),(x-rx,y+ry-6)])
    def u(x0,x1,y0,y1,left,right,bottom):
        return pts([(x0,y0),(x1,y0),(x1,y1),(right,y1),(right,bottom),(left,bottom),(left,y1),(x0,y1)])
    def arch12(x,y):
        offsets=[(-40,-36),(40,-36),(42,14),(38,23),(31,31),(22,37),(12,41),(0,44),
                 (-12,41),(-22,37),(-31,31),(-40,20)]
        return pts([(x+a,y+b) for a,b in offsets])
    def comb():
        return pts([(-112,-80),(-58,-80),(-58,-32),(-67,-32),(-67,-65),(-78,-65),
                    (-78,-32),(-93,-32),(-93,-69),(-103,-69),(-103,-32),(-112,-32)])
    first=[g.ring("9/16",arch(-86,64,43,40)),g.ring("13/16",u(-125,-73,57,101,-112,-87,65)),
           g.ring("17/16",arch(-93,61,39,38))]
    second=[g.ring("9/16",arch(69,-78,38,36)),g.ring("3/4",u(35,96,-109,-43,48,83,-99)),
            g.ring("15/16",u(43,104,-105,-47,58,91,-95)),g.ring("9/8",arch(70,-76,36,35))]
    third=[g.ring("19/32",arch12(-82,-53)),g.ring("27/32",comb()),g.ring("35/32",arch12(-80,-54))]
    mouth=arch(73,63,5,5)
    absent=[g.ring("5/8",mouth),g.ring("7/8",u(38,112,32,99,56,91,45)),g.ring("9/8",mouth)]
    turn=[[0,-1,0],[0,0,-1],[1,0,0]]
    return [("s1","asymmetric_single_U_with_displaced_exit",g.UP,first,True,None),
            ("s2","two_distinct_U_throats_at_separate_depths",g.SIDE,second,True,None),
            ("s3","three_arm_comb_with_two_reentrant_notches",turn,third,True,None),
            ("s4","rigid_rotation_and_reindexing_of_s2",turn,second,True,None),
            ("s5","s1_with_visible_foreground_mask_covering_the_centre_ray_fan",g.UP,first,True,"centre"),
            ("s6","two_small_mouths_point_into_missing_U_notch",g.SIDE,absent,False,None),
            ("s7","s1_with_foreground_mask_covering_the_entire_target_ray_fan",g.UP,first,False,"all")]

def mask(g,data,sections,mode):
    capture=data["capture"]
    z=Q(1,64)
    ring=g.rim_points(sections[0])
    assert len({p[2] for p in ring})==1
    target=g.TARGET
    centre=tuple(sum(p[i] for p in target)/3 for i in (0,1))
    starts=[centre] if mode=="centre" else target
    projected=[tuple(t[i]+(z/v[2])*(v[i]-t[i]) for i in (0,1)) for t in starts for v in ring]
    pad=Q(1,2048)
    x0,y0=[min(v[i] for v in projected)-pad for i in (0,1)]
    x1,y1=[max(v[i] for v in projected)+pad for i in (0,1)]
    vs=[(x0,y0,z),(x1,y0,z),(x1,y1,z),(x0,y1,z)]
    rot=data["rotation"]
    world=[[float(g.ORIGIN[i]+sum(Q(n)*k for n,k in zip(row,v))) for i,row in enumerate(rot)] for v in vs]
    capture["meshes"].append({"object_id":"D","name":"Shield","vertices":world,"faces":[[0,1,2],[0,2,3]]})
    sig=sha256(g.canonical(capture["meshes"])).hexdigest()
    capture["revision"]="offline:"+sig
    host=capture["host_identity"]
    host["document_epoch"]=sig
    host["object_instances"]["D"]="4"
    capture["capture_state"]["instance_id"]="capt-"+sig[:16]
    display=capture["display_snapshot"]
    display["objects"].append({"host_id":"D","instance_id":"4","visible_get":True})
    del display["sha256"]
    display["sha256"]=sha256(g.canonical(display)).hexdigest()

def generate(g,folder):
    folder.mkdir(parents=True,exist_ok=False)
    index={}
    for ident,description,rotation,regions,opening,shield in shapes(g):
        data=g.build_case(ident,description,rotation,regions,g.grid(0,0))
        data["clear_direction_world"]=None
        data["separating_axis"]=None
        data["necessary_angular_intervals"]=None
        if shield:
            mask(g,data,regions,shield)
        body=g.canonical(data)
        (folder/(ident+".json")).write_bytes(body)
        index[ident]={"sha256":sha256(body).hexdigest(),"shape":description,"open":opening,
                      "section_count":len(regions),"shield":shield,"displayed_mesh_signature":data["capture"]["host_identity"]["document_epoch"]}
    payload=g.canonical(index)
    (folder/"INDEX.json").write_bytes(payload)
    print(sha256(payload).hexdigest())

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oblique-builder",type=Path,required=True)
    parser.add_argument("--throat-builder",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    generate(load_builders(args.oblique_builder,args.throat_builder),args.output)
