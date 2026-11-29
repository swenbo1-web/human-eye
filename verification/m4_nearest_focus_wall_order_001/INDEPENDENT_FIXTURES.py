"""Rebuild twelve frozen inputs covering five scenes under changes to wall-mesh storage."""
import argparse
import copy
from fractions import Fraction
from hashlib import sha256
import importlib.util
from pathlib import Path
import random

OBLIQUE_SHA = "ab449810f1e1fbb1c29a2fb9625f1a85f6aae8632b13ddc70f82b1b1ea4aaba3"
MOUTH12 = [(-40,-36),(40,-36),(42,14),(38,23),(31,31),(22,37),
           (12,41),(0,44),(-12,41),(-22,37),(-31,31),(-40,20)]
MOUTH16 = [(-40,-32),(40,-32),(47,-12),(48,4),(45,18),(39,27),(31,35),(20,41),
           (7,44),(-8,44),(-20,42),(-31,36),(-39,28),(-45,17),(-48,5),(-47,-12)]
TURN = [[0,-1,0],[0,0,-1],[1,0,0]]

def load_builder(oblique, throat):
    assert sha256(oblique.read_bytes()).hexdigest() == OBLIQUE_SHA
    spec = importlib.util.spec_from_file_location("frozen_loft", oblique)
    shape = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shape)
    base = shape.load_builder(throat)
    def exterior(n):
        outline = {12:MOUTH12, 16:MOUTH16}[n]
        return [(Fraction(x,6), Fraction(y,6)) for x,y in outline]
    shape.outer_polygon = exterior
    base.material = lambda sections: shape.loft(base, sections)
    return base

def geometry(base):
    def ring(z, centre, offsets):
        a,b = centre
        return base.ring(z, [base.grid(a+x,b+y) for x,y in offsets])
    three = [(-33,-31),(28,-31),(28,27),(16,27),(16,-13),(5,-13),
             (5,27),(-6,27),(-6,-20),(-20,-20),(-20,27),(-33,27)]
    four = [(-35,-27),(34,-27),(34,24),(27,24),(27,-14),(17,-14),(17,24),(6,24),
            (6,-18),(-4,-18),(-4,24),(-14,24),(-14,-10),(-25,-10),(-25,24),(-35,24)]
    asymmetric = [ring("9/16",(-90,-56),MOUTH12), ring("13/16",(-93,-53),three),
                  ring("35/32",(-84,-58),MOUTH12)]
    staggered = [ring("19/32",(-78,-60),MOUTH12),ring("25/32",(-84,-55),three),
                 ring("15/16",(-79,-59),three),ring("37/32",(-76,-58),MOUTH12)]
    four_arms = [ring("17/32",(-93,-65),MOUTH16),ring("27/32",(-87,-62),four),
                 ring("39/32",(-82,-60),MOUTH16)]
    return {"uneven_three_arms":asymmetric, "staggered_two_combs":staggered,
            "four_arms":four_arms, "centre_mask":asymmetric, "full_mask":asymmetric}

def put_mask(base, scene, sections, full):
    depth = Fraction(1,64)
    mouth = base.rim_points(sections[0])
    starts = base.TARGET if full else [tuple(sum(v[i] for v in base.TARGET)/3 for i in (0,1))]
    footprint = [tuple(t[i]+depth*(m[i]-t[i])/m[2] for i in (0,1)) for t in starts for m in mouth]
    margin = Fraction(1,2048)
    left, bottom = [min(p[i] for p in footprint)-margin for i in (0,1)]
    right, top = [max(p[i] for p in footprint)+margin for i in (0,1)]
    local = [(left,bottom,depth),(right,bottom,depth),(right,top,depth),(left,top,depth)]
    world = [[float(o+sum(a*b for a,b in zip(axis,p))) for o,axis in zip(base.ORIGIN,TURN)] for p in local]
    cap = scene["capture"]
    cap["meshes"].append({"name":"Shield","object_id":"D","vertices":world,"faces":[[0,1,2],[0,2,3]]})
    cap["host_identity"]["object_instances"]["D"] = "4"
    display = cap["display_snapshot"]
    display["objects"].append({"host_id":"D","instance_id":"4","visible_get":True})
    del display["sha256"]
    display["sha256"] = sha256(base.canonical(display)).hexdigest()

def change_storage(mesh, style):
    faces = mesh["faces"]
    if style == "original":
        return
    if style == "reverse_rows":
        faces.reverse()
        return
    seed = {"permute_rows":83513, "vertex_rows_and_cycles":26317}[style]
    rng = random.Random(seed)
    if style == "vertex_rows_and_cycles":
        verts = mesh["vertices"]
        new_to_old = list(range(len(verts)))
        rng.shuffle(new_to_old)
        old_to_new = {old:new for new,old in enumerate(new_to_old)}
        mesh["vertices"] = [verts[i] for i in new_to_old]
        for index,face in enumerate(faces):
            shift = rng.randrange(3)
            faces[index] = [old_to_new[i] for i in face[shift:]+face[:shift]]
    rng.shuffle(faces)

def generate(base, output):
    variants = {"uneven_three_arms":["original","reverse_rows","permute_rows","vertex_rows_and_cycles"],
                "staggered_two_combs":["original","vertex_rows_and_cycles"],
                "four_arms":["original","vertex_rows_and_cycles"],
                "centre_mask":["original","vertex_rows_and_cycles"],
                "full_mask":["original","vertex_rows_and_cycles"]}
    output.mkdir(parents=True,exist_ok=False)
    index = {}
    for family,sections in geometry(base).items():
        # Use one triangulation per shape. Published indices, ordering and cyclic starts can then differ.
        template = base.build_case("o17",family,TURN,sections,base.grid(0,0))
        template["clear_direction_world"] = None
        if family in ("centre_mask","full_mask"):
            put_mask(base,template,sections,family=="full_mask")
        for style in variants[family]:
            data = copy.deepcopy(template)
            cap = data["capture"]
            change_storage(cap["meshes"][2],style)
            signature = sha256(base.canonical(cap["meshes"])).hexdigest()
            cap["revision"] = "offline:"+signature
            cap["host_identity"]["document_epoch"] = signature
            cap["capture_state"]["instance_id"] = "capt-"+signature[:16]
            ident = "o"+str(len(index)+1)
            data["id"] = ident
            body = base.canonical(data)
            (output/(ident+".json")).write_bytes(body)
            index[ident] = {"shape":family,"storage":style,"open":family!="full_mask",
                            "sha256":sha256(body).hexdigest(),"section_count":len(sections),
                            "shield":{"centre_mask":"centre","full_mask":"all"}.get(family)}
    body = base.canonical(index)
    (output/"INDEX.json").write_bytes(body)
    print(sha256(body).hexdigest())

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--oblique-builder",type=Path,required=True)
    cli.add_argument("--throat-builder",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args = cli.parse_args()
    generate(load_builder(args.oblique_builder,args.throat_builder),args.output)
