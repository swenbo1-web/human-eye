"""Target the documented object and face work limits on the ordinary live-service entry."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import base_scene,construct,Plane,primitive,add_object,rebind,g,read,write,run
from threshold_apertures import rectangle_in_target

def face_limit():
    data,truth=construct("face_limit","q62","large_mesh");current=data['capture']['meshes'][-1]
    _,pose,_=base_scene("q62");plane=Plane(data,pose)
    for i in range(70):
        px=-38+i%10;py=-36+i//10
        primitive(current,[plane.point(px,py,-1/32),plane.point(px+.25,py,-1/32),plane.point(px,py+.25,-1/32)])
    assert len(current["faces"])>128
    rebind(data)
    return data,dict(truth,added_faces=70,actual_panel_faces=len(current["faces"]))

def bands():
    data,pose,mask=base_scene("q66");data["id"]="owner_limit";data["shape"]="multiple_foreground_bands"
    receipt=read(HERE/"holdout_runs/A/a03/PRODUCER.json")
    first=next(iter(receipt["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]["candidates"].values()))
    seed_rows=sorted({int(v["row"]) for v in first["samples"][:16]})
    crossings=sorted({int(v) for v in np.quantile(seed_rows,np.arange(1,8)/8)})
    edges=[-48,*crossings,560]
    holes=[rectangle_in_target(mask,4,4,np.argwhere(mask).mean(axis=0))]
    plane=Plane(data,pose);cap=data["capture"];xmin,ymin,xmax,ymax=holes[0]
    for i,(low,high) in enumerate(zip(edges,edges[1:])):
        ys=sorted({low,high,*[y for y in (ymin,ymax) if low<y<high]});xs=(-48,xmin,xmax,560)
        vertices=[plane.point(x,y,1/128) for y in ys for x in xs]
        faces=[]
        for j,(a,b) in enumerate(zip(ys,ys[1:])):
            for c,(l,r) in enumerate(zip(xs,xs[1:])):
                if xmin<=l<r<=xmax and ymin<=a<b<=ymax:continue
                v=j*len(xs)+c
                faces.extend(([v,v+1,v+1+len(xs)],[v,v+1+len(xs),v+len(xs)]))
        name="Band"+str(i)
        add_object(cap,dict(name=name,object_id=name,vertices=vertices,faces=faces),True)
    assert len(crossings)>=5
    rebind(data)
    return data,dict(base="q66",selected_source_index=0,expected_count=16,holes_xy=holes,band_boundaries=edges)

def main(where):
    inp=where/"holdout_inputs";inp.mkdir(parents=True,exist_ok=False)
    pins={};truth={}
    for k,fn in (("face_limit",face_limit),("owner_limit",bands)):
        data,t=fn();payload=g.canonical(data);(inp/(k+".json")).write_bytes(payload)
        pins[k]=dict(sha256=sha256(payload).hexdigest(),case=k);truth[k]=t
    (inp/"INDEX.json").write_bytes(g.canonical(pins));(where/"TRUTH.json").write_bytes(g.canonical(truth))
    print([(k,t["expected_count"]) for k,t in truth.items()])
if __name__=="__main__":
    where=Path(sys.argv[2])
    if sys.argv[1]=="pin":main(where)
    else:run(where,sys.argv[1],Path(sys.argv[3]))
