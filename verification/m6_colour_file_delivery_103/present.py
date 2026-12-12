"""Deliver independent copies of the four verified pictures, without touching prior publications."""
import hashlib
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path("D:/HumanEye/runs/M6-PLANNING-COLOUR-FILE-DELIVERY-103/Artec")
read=lambda path: json.loads(path.read_bytes())
sha=lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
case=read(HERE/"QUALIFICATION.json")["cases"][0]
assert case["case"]=="1357e946"
audit=read(HERE.parent/"m6_dense_skin_colour_102_review/COLD.json")
scene=Path(case["links"]["verified_scene"])
assert sha(scene)==case["saved_sha256"]==audit["sha256"]
OUT.mkdir(parents=True,exist_ok=True)
assert OUT.resolve()==OUT
links={}
views={}
for v,rec in case["views"].items():
    views[v]=dict(point=rec["point"],pixels=rec["changed_pixels"])
    assert views[v]["pixels"]==audit["views"][v]["regions"]["whole"]["closer_only"]
    for kind,key in (("original","original_sha256"),("repaired","after_sha256")):
        label=v+"_"+kind
        old=Path(case["links"][label])
        path=OUT/(label+".png")
        assert sha(old)==rec[key]
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(old.read_bytes())
        assert not old.samefile(path) and path.resolve()==path and path.stat().st_nlink==1
        assert sha(path)==rec[key]
        links[label]=dict(path=path.as_posix(),sha256=sha(path),bytes=path.stat().st_size)
page=(HERE/"compare.html").read_text("utf-8").replace("__DATA__",json.dumps(views)).replace("__BLEND__",html.escape(scene.as_uri())).encode()
p=OUT/"COMPARE.html"
if not p.exists():
    with p.open("xb") as stream:
        stream.write(page)
assert p.read_bytes()==page
result=dict(view=p.as_posix(),sha256=sha(p),scene=scene.as_posix(),pictures=links,extra_png_bytes=sum(x["bytes"] for x in links.values()))
(HERE/"DELIVERY.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(result["view"],result["extra_png_bytes"])
