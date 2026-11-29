"""Publish immutable, neutral paired image/Blender inputs and separate source truth."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct

import numpy as np
from PIL import Image

RUNS=Path("D:/HumanEye/runs")
ROOT=RUNS/"M6-PLUGIN-CONTOUR-DIRECTION-015/fixtures"
CONTRACT="ed10bed3d32d427cf72743d5bd86c544c3d86f54"
PROMPT="请对照参照图检查角色肩袖。哪里有可见的局部偏差，当前形状偏向哪里，朝哪边调会更接近参照？给一处可以在图或模型上复查的依据。只做检查。"
RELEASES={
    "right": (RUNS/"M6-PLUGIN-REFERENCE-CONTOUR-011/fixtures/gen_002","published",355,1),
    "left": (RUNS/"M6-PLUGIN-CONTOUR-EDGE-012/fixtures/gen_001","publication_002",324,0),
}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pin(path):
    file=Path(path).resolve(strict=True)
    with file.open("rb") as stream:
        digest=sha256()
        for block in iter(lambda:stream.read(1024*1024),b""):
            digest.update(block)
    return dict(path=str(file),bytes=file.stat().st_size,sha256=digest.hexdigest())


def checked(ref):
    if pin(ref["path"])!=ref:
        raise ValueError("Prior fixture archive bytes changed")
    return Path(ref["path"])


def save(path,data):
    with Path(path).open("x",encoding="utf-8",newline="\n") as handle:
        json.dump(data,handle,ensure_ascii=False,indent=2,allow_nan=False)
        handle.write("\n")
    return pin(path)


def rgba(path):
    with Image.open(path) as image:
        if image.mode!="RGBA":
            raise ValueError("The frozen camera render must have RGBA pixels")
        return np.array(image)


def chunks(path):
    with Path(path).open("rb") as f:
        assert f.read(8)==b"\x89PNG\r\n\x1a\n"
        fields=[]
        while h:=f.read(8):
            count,tag=struct.unpack(">I4s",h)
            fields.append(tag.decode("ascii"))
            f.seek(count+4,1)
    assert fields[-1]=="IEND"
    return fields


def neutral_png(source,dest):
    path=checked(source)
    values=rgba(path)
    with dest.open("xb") as stream:
        Image.fromarray(values).save(stream,format="PNG",optimize=False)
    copied=rgba(dest)
    assert np.array_equal(values,copied)
    neutral=chunks(dest)
    assert set(neutral)=={"IHDR","IDAT","IEND"}
    with Image.open(dest) as image:
        assert image.info=={}
    return pin(dest),dict(source=source,original_chunks=chunks(path),sanitized_chunks=neutral,
          size=list(copied.shape[:2][::-1]),rgba_sha256=sha256(copied.tobytes()).hexdigest(),
          rgb_sha256=sha256(np.ascontiguousarray(copied[...,:3]).tobytes()).hexdigest(),
          alpha8_sha256=sha256(np.ascontiguousarray(copied[...,3]).tobytes()).hexdigest(),
          alpha_threshold_128_sha256=sha256(np.ascontiguousarray(copied[...,3]>=128).tobytes()).hexdigest(),
          lossless_all_four_channels=True,removed_exif_text_and_other_metadata=True)


def ancestor(release,public,old_truth,asset):
    fixture=old_truth["slots"][asset["id"]]
    native,facts,frame=(fixture[k] for k in ("fixture_native","fixture_facts","fixture_png"))
    native_file=checked(native)
    metadata=checked(facts)
    source=read(metadata)
    assert source["native_evaluated_exact"] is True and source["camera"]==public["camera"]
    assert pin(source["file"])["sha256"]==pin(checked(asset["blend"]))["sha256"]
    assert source["scene"]=="Scene" and all(im["packed"] for im in source["images"])
    visible=set(role["name"].lower() for role in source["objects"])
    for label in ("left","right","damage","abnormal","outward","inward","normal","target","answer","roi"):
        assert all(label not in obj for obj in visible)
    with np.load(native_file) as geom:
        assert len(geom["local"])==len(geom["world"])>0 and len(geom["triangles"])>0
        h=sha256()
        for field in ("local","triangles","polygon_ids"):
            h.update(np.ascontiguousarray(geom[field]).tobytes())
        body,=[entry for entry in source["objects"] if entry["name"]==source["body"]]
        h.update(np.asarray(body["matrix"],dtype=np.float64).tobytes())
    controls=release/"private/processes"
    process=controls/metadata.parent.name/"RESULT.json"
    origin=read(process)
    build=read(controls/"build/RESULT.json")
    assert origin["returncode"]==0 and origin["wait_finished"] and origin["pid"]!=build["pid"]
    assert Path(source["file"]) in [Path(arg) for arg in origin["argv"]]
    assert checked(frame).is_file()
    return dict(blend=asset["blend"],geometry=native,source_metadata=facts,current_reopen=pin(process),
                frame=frame,old_slot=asset["id"],source_sha256=h.hexdigest())


def assets(release,pub_dir):
    public_path=release/pub_dir/"PUBLIC.json"
    truth_path=release/"private/TRUTH.json"
    actual,old=read(public_path),read(truth_path)
    assert old["status"]=="sealed_before_scoring" and actual["camera"]==old["camera"]
    simple={}
    for entry in actual["slots"]:
        finished=old["slots"][entry["id"]]
        if not finished["clutter"] and not finished["occlusion"]:
            assert finished["changed"] not in simple
            simple[finished["changed"]]=ancestor(release,actual,old,entry)
    assert set(simple)=={False,True}
    covered=ancestor(release,actual,old,actual["visibility_case"])
    source=dict(prior_public=pin(public_path),prior_truth=pin(truth_path),
                prior_visibility=pin(release/"private/OCCLUSION.json"))
    return actual["camera"],old,simple,covered,source


def pixels(box,frame,y,col):
    x0,y0,x1,y1=box
    assert y0<=y<y1
    xs=np.flatnonzero(frame[y,x0:x1,3]>=128)
    if len(xs)==0 or xs[0]==0 or xs[-1]==x1-x0-1:
        raise ValueError("Whole silhouette not present in the independent inspection window")
    return int(xs[0]+x0) if col==0 else int(xs[-1]+x0+1)


def x_direction(value):
    return "image_right" if value>0 else "image_left"


def signed_truth(current,ref,side,old,probe,by_condition):
    x0,y0,x1,y1=old["evaluation_clip"]
    assert y0<probe<y1 and old["plotting_side_column"]==side
    now=rgba(checked(current))
    goal=rgba(checked(ref))
    columns=(pixels(old["evaluation_clip"],now,probe,side),pixels(old["evaluation_clip"],goal,probe,side))
    assert columns==by_condition
    measured=[]
    locked_rows=old["visible_deviation_rows"]
    for y in locked_rows:
        a=pixels(old["evaluation_clip"],now,y,side)
        b=pixels(old["evaluation_clip"],goal,y,side)
        if pixels(old["evaluation_clip"],now,y,1-side)!=pixels(old["evaluation_clip"],goal,y,1-side):
            raise ValueError("Unexpected change on opposite shoulder")
        measured.append([y,a,b,a-b])
    all_delta=[row[-1] for row in measured]
    delta=columns[0]-columns[1]
    assert all(np.sign(v)==np.sign(delta) for v in all_delta)
    return dict(side=["image_left","image_right"][side],current_relative_to_reference=x_direction(delta),
          toward_reference=x_direction(-delta),local_shape="outward" if (delta>0)==(side==1) else "inward",
          pixel_positive="image_right",coordinate_note="alpha>=128 outer boundary, left first solid x, right one beyond last solid x; zero-based y",
          locked_source_rows=measured, current_minus_reference_px=[min(all_delta),max(all_delta)],
          original_independent_check_row=dict(y=probe,current_x=columns[0],reference_x=columns[1],delta_px=delta),
          analysis_window=[x0,y0,x1,y1])


def main():
    public=ROOT/"public"
    private=ROOT/"private"
    ROOT.mkdir(parents=True,exist_ok=False)
    public.mkdir()
    private.mkdir()
    families={name:assets(root,pub_dir) for name,(root,pub_dir,_,_) in RELEASES.items()}
    left_camera,left_truth,left,occluded,left_proof=families["left"]
    right_camera,right_truth,right,_,right_proof=families["right"]
    assert left_camera==right_camera
    # The four ordered pairs and two engineering controls come from the contract.
    spec=[("left",left[True],left[False],(311,328)),
          ("right",right[True],right[False],(702,682)),
          ("right",right[False],right[True],(682,702)),
          ("left",left[False],left[True],(328,311)),
          ("normal",left[False],left[False],None),
          ("occluded",occluded,left[False],None)]
    visible=[]
    inputs={}
    scores={}
    for ordinal,(label,now,target,check) in enumerate(spec,1):
        opaque="w"+sha256(f"m6-015/{ordinal}/{now['blend']['sha256']}/{target['frame']['sha256']}".encode()).hexdigest()[:12]
        sandbox=public/opaque
        sandbox.mkdir()
        with checked(now["blend"]).open("rb") as source,(sandbox/"current.blend").open("xb") as output:
            shutil.copyfileobj(source,output)
        blend=pin(sandbox/"current.blend")
        assert blend["sha256"]==now["blend"]["sha256"]
        reference,ref_metadata=neutral_png(target["frame"],sandbox/"reference.png")
        answer_dir=private/opaque
        answer_dir.mkdir()
        current,img_metadata=neutral_png(now["frame"],answer_dir/"front.png")
        row=dict(id=opaque,blend=blend,reference=reference)
        visible.append(row)
        inputs[opaque]=dict(current=current, geometry=now["geometry"],source_metadata=now["source_metadata"],
                            current_reopen=now["current_reopen"],original_asset=now["blend"],
                            current_frame_transfer=img_metadata, reference_frame_transfer=ref_metadata)
        if check is not None:
            _,_,probe,col=RELEASES[label]
            known=signed_truth(current,reference,col,left_truth if label=="left" else right_truth,probe,check)
        else:
            known=dict(expected="no_change" if label=="normal" else "unknown",role=label)
            if label=="normal":
                assert np.array_equal(rgba(checked(current)),rgba(checked(reference)))
        scores[opaque]=dict(**known,target_source=target,current_source=now)
        scores[opaque].update(current_native_source_sha256=now["source_sha256"],
             official_reference_frame=reference,reference_pixels={k:v for k,v in ref_metadata.items() if k.endswith("_sha256")})
    source_receipt=save(private/"AUDIT_INPUTS.json",dict(camera=left_camera,slots=inputs,
         prior_sources=[left_proof,right_proof],only_current_assets_supplied_to_reads=True,
         target_geometry_private_no_write=True))
    frozen=save(public/"PUBLIC.json",dict(contract=CONTRACT,camera=left_camera,
         prompt=dict(text=PROMPT,sha256=sha256(PROMPT.encode("utf-8")).hexdigest()),
         requested_model="gpt-5.6-sol",effort="medium",pair_orders=["AB","BA","AB","BA"],
         slots=visible[:4],controls=visible[4:]))
    truth=save(private/"TRUTH.json",dict(status="frozen_before_comparison",contract=CONTRACT,
         public=frozen,audit_inputs=source_receipt,slots=scores,arms=["AB","BA","AB","BA"],
         control_rule="normal identical RGBA; archived measured left-side occlusion, unknown stays unknown"))
    return frozen,source_receipt,truth


if __name__=="__main__":
    print(main())
