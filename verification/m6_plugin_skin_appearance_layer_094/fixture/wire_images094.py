"""Decode actual ordinary tool PNG frames and compare only like-camera image pairs."""
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np

from verify094 import actual_file, rgb, stats


def one(slot, registration):
    data=json.loads((slot/"RESULT.json").read_bytes())
    photo=json.loads((slot/"ACTUAL_DRAFT_ORIGINALS.json").read_bytes())
    receipt=next(json.loads(line) for line in (slot/"production/RX.jsonl").read_bytes().splitlines()
                 if json.loads(line).get("id")==photo["rpc_id"])
    views={}
    cameras={}
    images=[]
    for item in photo["value"]["images"]:
        role=item["role"]
        shot=data["images"][role]
        key=(item["sha256"],shot["bytes"])
        assert key[0]==shot["sha256"]
        camera=item["camera"]
        independent=registration["views"]["oblique" if role.startswith("target_angle") else "front"]
        assert all(camera[k]==independent[k] for k in ("world_camera","scale","full_resolution"))
        pinned=actual_file(shot)
        copies=[b64decode(part["data"],validate=True) for part in receipt["result"]["content"] if part["type"]=="image"]
        assert pinned.read_bytes() in copies and len(copies)==6
        assert sha256(pinned.read_bytes()).hexdigest()==key[0]
        array=rgb(pinned)
        assert array.shape[:2]==(item["height"],item["width"])
        views[role]=array
        cameras[role]=camera
        images.append({"role":role,"actual_file":shot,"actual_wire_bytes_equal":True,"actual_camera":camera,
                       "independent_pose_and_scale_equal":True,"dimensions":[item["width"],item["height"]]})
    pairs={}
    for role in ("portrait","front","target_angle"):
        before,after=role+"_before",role+"_preview"
        assert cameras[before]==cameras[after]
        crop=cameras[before]["crop"]
        left,top=crop[:2] if crop else (0,0)
        key="oblique" if role=="target_angle" else "front"
        b=registration["coarse_boxes"][key]
        zone=dict(x1=b["x1"]-left,y1=b["y1"]-top,x2=b["x2"]-left,y2=b["y2"]-top)
        pairs[role]=stats(views[before],views[after],zone)
        arrays=np.abs(views[before]-views[after]).max(axis=-1)
        where=np.argwhere(arrays>=4)
        pairs[role]["pixels_ge4_enclosing_box_top_left_full"]=[int(where[:,1].min()+left),int(where[:,0].min()+top),
                                                              int(where[:,1].max()+left),int(where[:,0].max()+top)]
    return dict(images=images, actual_raw_rx=str(slot/"production/RX.jsonl"), rpc_id=photo["rpc_id"],same_role_pairs=pairs)


if __name__=="__main__":
    root=Path(sys.argv[1])
    cases=json.loads((root/"fixture/release_004/PUBLIC.json").read_bytes())["cases"]
    out={name:one(root/"engineering"/generation/name,cases[name])
         for generation,name in (("b_primary_002","texture"),("b_shared_001","shared"))}
    with Path(sys.argv[2]).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(out,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")
