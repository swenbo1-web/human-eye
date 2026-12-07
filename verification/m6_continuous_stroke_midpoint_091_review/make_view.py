"""Build a small offline comparison from exact RGB crops. Do not copy full original photographs."""
from base64 import b64encode
from io import BytesIO
from pathlib import Path
import json

import numpy as np
from PIL import Image
from audit_091 import HERE,R,old,read_view

DEST=Path("C:/Users/Administrator/.codex/visualizations/2026/11/14/01a1d986-24a4-73f1-9689-6845d1f01ef3/artec-eye-surface-review.html")
images={}
def add(key,p):
    with Image.open(p) as im:
        assert im.size==(1440,1440)
        tile=im.convert("RGB").crop((480,540,960,900))
    fp=BytesIO()
    tile.save(fp,format="WEBP",lossless=True,method=4)
    with Image.open(BytesIO(fp.getvalue())) as img:
        assert np.array_equal(np.asarray(img.convert("RGB")),np.asarray(tile))
    images[key]=b64encode(fp.getvalue()).decode("ascii")

for name,leaf,model in [("model",R/"consumer/formal_001/s01",True),("main",R/"engineering/b01/B_main",False),("second",R/"engineering/b01/B_second",False)]:
    _,_,links=read_view(leaf,model)
    add(name+"Before",links["closeup_before"])
    add(name+"After",links["closeup_preview"])
for name,leaf,model in [("main",old.R/"consumer/formal_001/s01",True),("second",R/"engineering/a02/A_second",False)]:
    add(name+"Old",read_view(leaf,model)[2]["closeup_preview"])
template=(HERE/"viewer.template.html").read_text(encoding="utf-8")
assert template.count("__VERIFIED_RGB_CROPS__")==1
data=template.replace("__VERIFIED_RGB_CROPS__",json.dumps(images,separators=(",",":"))).encode("utf-8")
assert len(data)<1_000_000 and DEST.parent.is_dir()
DEST.write_bytes(data)
print(DEST,len(data))
