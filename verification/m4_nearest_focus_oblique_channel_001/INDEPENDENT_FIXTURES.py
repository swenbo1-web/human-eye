"""Six fixed mesh inputs for oblique second-eye transfer. Needs the hash-pinned previous fixture builder."""
import argparse
from fractions import Fraction as Q
from hashlib import sha256
import importlib.util
from pathlib import Path

BUILDER_SHA="0b5df10e413866c59c6d2d90dc6a151bb2b8b92756ba679cbdaa00fc7ab825d2"

def load_builder(path):
    assert sha256(path.read_bytes()).hexdigest()==BUILDER_SHA
    spec=importlib.util.spec_from_file_location("previous_throat_fixture",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def outer_polygon(sides):
    return {
        4:[(-6,-6),(6,-6),(6,6),(-6,6)],
        5:[(-6,-6),(4,-7),(7,-1),(4,6),(-6,6)],
        6:[(-6,-6),(6,-6),(7,2),(4,6),(-4,6),(-7,2)],
        8:[(-6,-6),(6,-6),(7,3),(5,6),(2,7),(-2,7),(-5,6),(-7,3)]
    }[sides]

def loft(g,sections):
    vertices=[];triangles=[];index={}
    def vertex(p):
        p=tuple(p)
        if p not in index:
            index[p]=len(vertices);vertices.append(p)
        return index[p]
    def facet(a,b,c):
        tri=[vertex(p) for p in (a,b,c)]
        assert len(set(tri))==3
        triangles.append(tri)
    def band(a,b,phase):
        n=len(a);assert n==len(b)
        for i in range(n):
            j=(i+1)%n
            if (i+phase)%2:
                facet(a[i],a[j],b[i]);facet(a[j],b[j],b[i])
            else:
                facet(a[i],a[j],b[j]);facet(a[i],b[j],b[i])
    rings=[g.rim_points(s) for s in sections]
    exterior=outer_polygon(len(rings[0]))
    for k,scale,floor,phase in ((-1,Q(1),Q(-2),1),(0,Q(7,8),Q(-3,2),0)):
        sec=sections[k]; ring=rings[k]
        assert sec["tilt_x"]==sec["tilt_y"]==0
        xy=[(scale*x,scale*y) for x,y in exterior]
        roof=[(x,y,sec["depth"]) for x,y in xy]
        base=[(x,y,floor) for x,y in xy]
        band(roof,ring,phase);band(roof,base,phase+1)
        for i,b in enumerate(base):
            facet(b,base[(i+1)%len(base)],(0,0,floor))
    for i,(first,second) in enumerate(zip(rings,rings[1:])):
        band(first,second,i)
    triangles=g.orient_closed(triangles)
    def determinant(a,b,c):
        return sum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-b[(i+2)%3]*c[(i+1)%3]) for i in range(3))
    vol=sum(determinant(*(vertices[i] for i in tri)) for tri in triangles)/6
    assert vol
    if vol<0:triangles=[r[::-1] for r in triangles]
    edges=g.incidences(triangles)
    assert all(len(adj)==2 and sum(sign for _,sign in adj)==0 for adj in edges.values())
    return vertices,triangles,dict(triangles=len(triangles),edges=len(edges),one_sided_edges=0,connected_oriented=True,material_volume_m3=float(abs(vol)))

def cases(g):
    turn=[[0,0,-1],[-1,0,0],[0,1,0]]
    side=[[0,1,0],[0,0,-1],[-1,0,0]]
    def grid_list(points):return [g.grid(x,y) for x,y in points]
    def translated(x,y,offsets):return grid_list([(x+a,y+b) for a,b in offsets])
    def hexagon(x,y,rx,ry):
        return translated(x,y,[(-rx,-ry),(rx,-ry),(rx+3,0),(rx//2,ry),(-rx//2,ry),(-rx-3,0)])
    def arch(x,y,rx,ry):
        return translated(x,y,[(-rx,-ry),(rx,-ry),(rx,ry-4),(rx//2,ry),
                               (rx//5,ry+1),(-rx//5,ry+1),(-rx//2,ry),(-rx,ry-4)])
    def u(x0,x1,y0,y1,left,right,floor):
        return grid_list([(x0,y0),(x1,y0),(x1,y1),(right,y1),(right,floor),(left,floor),(left,y1),(x0,y1)])
    wide1=g.rectangle(-119,3,-53,63)
    k1=[g.ring("9/16",wide1),g.ring("3/4",g.rectangle(-118,43,-99,66),"3/64","-1/32"),
        g.ring("15/16",g.rectangle(-116,45,-97,60),"-3/128","1/16"),g.ring("9/8",wide1)]
    wide2=hexagon(85,-60,32,33)
    elbow=grid_list([(99,-55),(124,-55),(124,-42),(112,-42),(112,-19),(99,-19)])
    k2=[g.ring("5/8",wide2),g.ring("13/16",elbow,"-1/32","1/64"),g.ring(1,wide2)]
    wide3=arch(66,57,38,39)
    k3=[g.ring("5/8",wide3),g.ring("13/16",u(89,117,61,96,97,106,68)),g.ring(1,wide3)]
    mouth=arch(80,-34,5,5)
    k5=[g.ring("5/8",mouth),g.ring("13/16",u(40,121,-78,-3,63,97,-56)),g.ring(1,mouth)]
    wide6=g.pentagon(-78,-52,33,27)
    k6=[g.ring("9/16",wide6),g.ring("3/4",g.pentagon(-103,-48,8,13),"-1/32","1/64"),
        g.ring("15/16",g.pentagon(-59,-52,8,13),"1/32","-1/64"),g.ring("9/8",wide6)]
    return [
        ("k1","two_differently_tilted_quadrilateral_throats",g.UP,k1,g.grid(-107,52)),
        ("k2","offset_oblique_reentrant_elbow",g.SIDE,k2,g.grid(105,-48)),
        ("k3","open_arm_of_a_U_throat",g.UP,k3,g.grid(93,81)),
        ("k4","rigid_reorientation_and_reindexing_of_k2",turn,k2,g.grid(105,-48)),
        ("k5","both_mouths_face_the_missing_notch_of_a_U",side,k5,None),
        ("k6","two_disjoint_tilted_windows",turn,k6,None)]

def generate(builder,output):
    g=load_builder(builder)
    g.material=lambda sections:loft(g,sections)
    output.mkdir(parents=True,exist_ok=False)
    index={}
    for key,shape,rot,rings,guide in cases(g):
        val=g.build_case(key,shape,rot,rings,guide or g.grid(0,0))
        val["separating_axis"]=None
        val["necessary_angular_intervals"]=None
        if guide is None:val["clear_direction_world"]=None
        val["blockage_certificate"]={"k5":"convex_combination_between_two_mouths_enters_the_empty_notch","k6":"disjoint_angular_x_intervals_from_entire_target"}.get(key)
        body=g.canonical(val);(output/(key+".json")).write_bytes(body)
        index[key]={"sha256":sha256(body).hexdigest(),"shape":shape,"open":guide is not None,"section_count":len(rings),
                    "displayed_mesh_signature":val["capture"]["host_identity"]["document_epoch"]}
    (output/"INDEX.json").write_bytes(g.canonical(index))
    print("index",sha256(g.canonical(index)).hexdigest())

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--builder",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args(); generate(a.builder,a.output)
