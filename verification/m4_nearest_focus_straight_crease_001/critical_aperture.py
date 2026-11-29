"""Pair the thirteen-section open bore with one new limiting cut and one disjoint cut."""
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import crease_holdouts as fx
from truth_and_apertures import caps,local_vertex
from exact_surfaces import classify,read
HERE=fx.HERE/"critical_section"
def generate():
    folder=HERE/"holdout_inputs";folder.mkdir(parents=True,exist_ok=False)
    index={};out={}
    for key,left,guide in (("v71",53,(Q(113,128),Q(-98,64))),("v72",70,None)):
        secs,old_guide=fx.many_sections(13);j=7
        sec=dict(secs[j])
        a,b,c,d=sec["slopes"]
        sec["slopes"]=fx.g.rectangle(left,int(a[1]*64),max(left+10,int(c[0]*64)),int(c[1]*64))
        secs[j]=sec
        data=fx.g.build_case(key,"same_outer_two_with_changed_middle",fx.g.around_y,secs,guide)
        assert not caps(data)
        coarse=classify(data);assert coarse["after_plane_and_straight_crease_interiors"]==13
        target=data["capture"]["meshes"][0]
        verts=[local_vertex(target["vertices"][i],data) for i in target["faces"][0]]
        rows=[];loose=[]
        for s in data["sections"]:
            corners=s["local_ring_xyz"];z=Q(s["plane"][0])
            x=[Q(p[0]) for p in corners];v=[p[0] for p in verts]
            rows.append([(min(x)-min(v))/z,(max(x)-max(v))/z]);loose.append([(min(x)-max(v))/z,(max(x)-min(v))/z])
        bounds=lambda tab:[max(x[0] for x in tab),min(x[1] for x in tab)]
        strict=bounds(rows);possible=bounds(loose)
        other=bounds([r for i,r in enumerate(rows) if i!=j])
        assert other==[Q(549,704),Q(57,64)] and strict[0]==rows[j][0]
        if guide:
            assert strict[0]<guide[0]<strict[1] and old_guide[0]<strict[0]
        else:assert possible[0]>possible[1]
        out[key]=dict(full_target_slope_x=list(map(str,strict)),necessary_x_for_any_target_point=list(map(str,possible)),
                      without_changed_section=list(map(str,other)),changed_section_index=j,changed_depth_m=str(sec["depth"]),
                      geometry=fx.harness().verify_geometry(data))
        blob=fx.g.canonical(data);(folder/(key+".json")).write_bytes(blob)
        index[key]=dict(sha256=sha256(blob).hexdigest(),open=guide is not None,section_count=len(secs),shape=data["shape"])
    (folder/"INDEX.json").write_bytes(fx.g.canonical(index));fx.harness().runner.write(HERE/"GROUND_TRUTH.json",out)
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("action");cli.add_argument("arm",nargs="?")
    cli.add_argument("site",nargs="?",type=Path);opt=cli.parse_args()
    if opt.action=="generate":generate()
    else:
        h=fx.harness(HERE)
        if opt.action=="run":h.run(opt.arm,opt.site)
        else:h.checks.cases(opt.arm)
