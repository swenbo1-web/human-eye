"""Measure exact plane-clipping work for two orderings of the same fixed wall triangles."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from INDEPENDENT_ORACLE import load_kernel, source_region

def bounds(poly):
    xs,ys=zip(*poly)
    return min(xs),max(xs),min(ys),max(ys)

def disjoint(a,b):
    return a[1]<b[0] or b[1]<a[0] or a[3]<b[2] or b[3]<a[2]

def sweep(k,mouth,walls,use_bounds):
    cells=[mouth]
    seen=pruned=0
    for wall in walls:
        box=bounds(wall)
        left=[]
        for cell in cells:
            seen+=1
            if use_bounds and disjoint(bounds(cell),box):
                pruned+=1
                left.append(cell)
            else:
                left.extend(k.subtract(cell,wall))
        cells=left
    return cells,{"total_cell_wall_pairs":seen,"strictly_disjoint_boxes":pruned,"exact_polygon_subtractions":seen-pruned,
                  "final_pieces":len(cells),"open_angular_area_exact":str(sum(k.area2(c) for c in cells)/2)}

def run(k,src):
    data=json.loads(src.read_bytes())
    assert data["id"]=="s3" and sha256(src.read_bytes()).hexdigest()==json.loads((src.parent/"INDEX.json").read_bytes())["s3"]["sha256"]
    rings,tri,strip,others,_=source_region(k,data)
    assert not others
    start=tuple(sum(x[i] for x in tri)/3 for i in range(3))
    mouth=k.clip(k.to_uv(rings[0],start),k.to_uv(rings[-1],start))
    walls=[k.to_uv(block,start) for block in strip]
    canonical=lambda w:tuple(sorted(w))
    assert sorted(walls,key=canonical)==sorted(walls[::-1],key=canonical)
    data={};partitions=[]
    for name,order in (("original",walls),("reversed",walls[::-1]),("geometry_sorted",sorted(walls,key=canonical))):
        full,before=sweep(k,mouth,order,False)
        filtered,after=sweep(k,mouth,order,True)
        assert full==filtered
        data[name]={"ordinary":before,"with_disjoint_bounds":after,"exact_same_ordered_polygons":True}
        partitions.append(full)
    for other in partitions[1:]:
        common=sum(k.area2(k.clip(a,b)) for a in partitions[0] for b in other)
        assert common==sum(k.area2(a) for a in partitions[0])==sum(k.area2(b) for b in other)
    return {"same_open_region_across_orders_by_exact_intersection":True,"wall_triangles":len(walls),"orders":data}

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs",type=Path,required=True)
    cli.add_argument("--kernel",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    d=run(load_kernel(args.kernel),args.inputs/"s3.json")
    with args.output.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(d,f,indent=2);f.write("\n")
    print([(n,v["ordinary"]["total_cell_wall_pairs"],v["with_disjoint_bounds"]["exact_polygon_subtractions"]) for n,v in d["orders"].items()])
