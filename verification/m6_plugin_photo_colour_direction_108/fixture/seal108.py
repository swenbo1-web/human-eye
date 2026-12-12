"""Immutable measurement-lock constructor. Never accesses vault files or product output."""
from pathlib import Path
from hashlib import sha256
import sys
import subprocess
import json
import time
import zipfile
import platform

import numpy as np
import PIL
from context108 import HERE,FIX,ROOT,LAST,BASE,PRIOR,PREV,SCORING_CONTRACT,OLD_PRODUCT,FIXED_BASE,BOX,VIEW,ORIGINAL_VIEWS,read,pin,save,exact
from spawn108 import BLENDER

WORK=HERE.parents[2]
LOCK_ARGS={
    "gradient":"non-wrapping x to right, y down, signed RGB8 first differences against clean target, summed absolute error over entire atlas",
    "partition":"both endpoints actually changed, XOR, neither; edge growth by net RGB L1 and by any channel separately",
    "colour":"all RGB8 texels L1 at least 10 percent lower, no channel worse, no normal changes",
    "render":"actual original-light full frames both strictly better and no channel worse; strict condition outside box unchanged",
    "shadow_controls":"direct colour and zero-bounce unchanged outside front box",
    "no_substitute":"read-only isolated measurements or archived 107 measurement. No 108 delivery or modification allowed",
    "atlas_gate":"gradient total <= prior; UV discontinuity samples descriptive only",
    "uv_seams":"all reassigned triangle edges, ordered native vertices, both sides at 0,.25,.5,.75,1, encoded RGB8 Linear samples",
    "views":list(VIEW),"legacy_frame_top_left_half_open":BOX,"actual_box":"read and assert registered box or lee_box per source manifest","remote_qa":ORIGINAL_VIEWS,
    "float32":"old Lee cases only, save original oblique Render Result before any edits to output configuration; RGB8 is authoritative",
    "controls":"new no-write and exposure controls plus prior independent ordinary controls by signed replay",
    "guard":"Linear 0.5 texel beyond nearest square + 2^-20 UV; two-pixel front margin",
    "ordinary_proposal":"actual request rectangle, footprint.proposed native_faces and texel_top_left + delta_rgb; full_delta_rgb only in supplementary first-step diagnostics",
    "cpu_threads":2,"private_process_limit_s":260,
    "cold_provenance":"A and first candidate on known subjects require exact archived 106 inputs and original-light RGB agreement. Reuse contains no claim of another physical delivery.",
    "gating":"Full signed proposal, current path, centre, uncalibrated, calibrated and final. No writes. Gate direct and zero-bounce, original light including exact pixels, plus independent material direction and edge checks. Check product-specific direction and budget in separate implementation receipts.",
    "variant_contract":"frame top-left integer x,y and signed RGB8 delta on identical, sealed support; +255 upper, 0 lower code value. Report clamp violations separately. Centre may be tested on underdetermined samples, whose other three estimates remain zero.",
    "direction":"For every RGB channel, count strict moves opposite the hidden correction, prior exact values changed, crossing beyond target and remaining errors independently.",
    "read_only":"No trial permitted. If sampling is insufficient, keep locked 107 observations. Only reconstruct eligible final estimates in separate Blender memory; resolve full support and render direct, no bounce and original in both views. Historical RGB and prior products checked independently.",
    "native_scope":"Open actual current packed files; no changes to original. Ground truth visible only to grading in a separate process once released.",
    "failure_probes":"all regressions sampled again at identical x,y in independently rendered direct and zero-bounce photographs",
    "inputs":"existing public 105 development+former holdout, prior 106 and 107 public, 108 private declaration by custodian digest only. New public and end results released only after freezes."
}
SUPPLIED={
    "108/FREEZE.json":"d6a79dedc6bdfc1146738354efad6048b7f570f5f8d6b67ed7a23bb9f114cf6b",
    "108/NEW_SCORE.json":"b1a15dc8060e5cc56863916e95d5649622ff4f1114ce591b71be451bfd589952",
    "108/new.npz":"4cbe7ccc62743d0bd587cf144bc41b556eb27923c4b272f491750a057bc2eb75",
    "108/INPUT.png":"055478ce1e7756dfde73dd3f80f4bd2c92c1b9642e8e987310a6bf5f0cb96c43",
    "105/SCORE.json":"49241503724e911895205fbb7c36fd36fef77f2331667fa1706ff611064e48fc",
    "107/NEW_SCORE.json":"0c017a98b480e7a4df4130f8fe8e0ed45b6ef1c20004a7045964dd02427b2a95",
    "107/INPUT.png":"48af45c7c418b476748878c35ef8a41fddb2e04ef1bd64368a528b3565f4b875",
    "107/new.npz":"249b04f0b075373d7f4ba998ee5ac50db04d3d466ead2865b6df858dee1cb8eb","107/FREEZE.json":"ad6950f5069ab1c82614abb004b4838d13d67c096f6a6ecf769262b5ceb01734",
    "106/NEW_SCORE.json":"e4ff52a7d829bc4faa79d21725a1dfbd2f777f3cf17e3ef5783c11114df1c5be",
    "106/new.npz":"017e5938aef2c10a7f6b77ea20370980e891e02c6440aab53151b3ac765146e1",
    "106/FREEZE.json":"0690dca85ca568a6cb14c3c2ad1bece2a45685e8e69a2c91b7b1044944c321c1"}
KNOWN={
    "PUBLIC_002.json":"8df4099e6899f49816ce91317bce30e75c5978196109dc9fa88a42f9987d0a0c",
    "HOLDOUT.json":"13abd3ddc69985dd05cda38cdd879f6b0423d1bc553015b06851e1cf2173c5b6",
    "CONTROLS.json":"86fbe2778c5c0414e1b0e2d15e79ef35cd23e2c127e4118bdd603f6c337553e8"}


def files():
    refs=set(HERE.glob("*.py"))
    # Superset of transitive local QA dependencies, including Blender-only imports.
    for folder in ("m6_plugin_skin_appearance_layer_094","m6_plugin_selected_colour_footprint_099",
                   "m6_plugin_colour_surround_reference_100","m6_plugin_dense_skin_colour_102",
                   "m6_plugin_linear_colour_support_104","m6_plugin_colour_protection_choice_101",
                   "m6_plugin_pose_local_garment_repair_096","m6_plugin_photo_colour_reference_105","m6_plugin_coherent_photo_colour_106","m6_plugin_photo_colour_response_107"):
        refs.update((HERE.parents[1]/folder/"fixture").glob("*.py"))
    refs.update((HERE.parents[1]/"m6_plugin_model_guided_reference_077/cleanup").glob("*.py"))
    for p in sorted(refs):
        if p.parent==HERE:
            compile(p.read_text(encoding='utf8'),str(p),'exec')
    return sorted(refs)


def digest_tree(path):
    h=sha256()
    n=size=0
    for p in sorted(path.rglob("*")):
        if not p.is_file() or p.suffix.lower() in (".pyc",".log") or "__pycache__" in p.parts:
            continue
        sig=pin(p)
        h.update((p.relative_to(path).as_posix()+" "+sig["sha256"]+"\n").encode())
        n+=1
        size+=sig["bytes"]
    assert n
    return dict(path=str(path),files=n,bytes=size,sha256=h.hexdigest())


def runtime():
    app=BLENDER.parent
    lib=app/"5.2"
    roots=[Path(np.__file__).parent,Path(PIL.__file__).parent,lib/"python/lib/site-packages/numpy",
           lib/"scripts/modules/bpy_extras",lib/"datafiles/colormanagement"]
    binaries=[Path(sys.executable),Path(sys._base_executable),BLENDER,app/"python313.dll"]
    return dict(python=sys.version,platform=platform.platform(),numpy=np.__version__,pillow=PIL.__version__,
        binaries=[pin(p) for p in binaries],libraries=[digest_tree(path) for path in roots])


def known_inputs():
    records=[]
    for name in (*KNOWN,"CONTROL_EXTRA.json"):
        path=BASE/"source"/name
        if not path.is_file() and name not in KNOWN:
            continue
        row=pin(path)
        if name in KNOWN:
            assert row["sha256"]==KNOWN[name]
        records.append(row)
        info=read(path)
        for tag in ("cases","lee"):
            for key,entry in info.get(tag,{}).items():
                src=entry["colour_source"]
                assets=[entry["blend"],entry["native"],src["current"]["image"],*(v["file"] for v in entry["views"].values())]
                assets.extend(v["file"] for v in src["reference"].get("photos",{}).values())
                for item in assets:
                    location=Path(item["path"]).resolve(strict=True)
                    assert location.is_relative_to(BASE/"source")
                    actual=pin(location)
                    assert item["sha256"]==actual["sha256"]
                    records.append(actual)
    for source in ("RAW_INVENTORY.json","FIRST_LOCK.json","B_LOCK.json","TEST_LOCK.json","fixture/SCORING_LOCK.json","fixture/SCORING_LOCK.zip","source/NEW.json","source/CONTROL_EXTRA.json"):
        records.append(pin(PRIOR/source))
    assert pin(PRIOR/"RAW_INVENTORY.json")["sha256"]=="7f61b05c85db44de89d923e2100fd1e59d07e31fd7424261b4910a338c30a356"
    source=read(PRIOR/"source/NEW.json")["cases"]["texture"]
    for rec in [source["blend"],source["native"],source["colour_source"]["current"]["image"],*(item["file"] for item in source["views"].values()),*(item["file"] for item in source["colour_source"]["reference"]["photos"].values())]:
        path=Path(rec["path"]).resolve(strict=True)
        assert path.is_relative_to(PRIOR/"source") and pin(path)["sha256"]==rec["sha256"]
        records.append(pin(path))
    for src in ("RAW_INVENTORY.json","B_LOCK.json","TEST_LOCK.json","source/NEW.json","fixture/SCORING_LOCK.json","fixture/SCORING_LOCK.zip"):
        records.append(pin(LAST/src))
    assert pin(LAST/"RAW_INVENTORY.json")["sha256"]=="6966cbb3759a19816098a85b0f4a95900019024b55d864405cc976881bc43764"
    fresh=read(LAST/"source/NEW.json")["cases"]["texture"]
    for rec in [fresh["blend"],fresh["native"],fresh["colour_source"]["current"]["image"],*(v["file"] for v in fresh["views"].values()),*(p["file"] for p in fresh["colour_source"]["reference"]["photos"].values())]:
        path=Path(rec["path"]).resolve(strict=True)
        assert path.is_relative_to(LAST/"source") and pin(path)["sha256"]==rec["sha256"]
        records.append(pin(path))
    return records


def git(*args):
    return subprocess.check_output(["git",*args],cwd=WORK)


def build(name,reason,previous):
    path=(FIX/name).resolve()
    assert path.parent==FIX and not path.exists()
    parent=pin(FIX/previous) if previous else None
    archive=path.with_suffix(".zip")
    sources=files()
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as bundle:
        for p in sources:
            bundle.write(p,p.relative_to(WORK).as_posix())
    rows=[pin(p) for p in sources]
    from gradient108 import selfcheck
    evidence=git("show",SCORING_CONTRACT+":docs/M6_PLUGIN_PHOTO_COLOUR_DIRECTION_108_TASK.md")
    data=dict(base=FIXED_BASE,product_A=OLD_PRODUCT,contract=SCORING_CONTRACT,sha256_contract=sha256(evidence).hexdigest(),
        working_head_at_freeze=git("rev-parse","HEAD").decode().strip(),
        version=name,why=reason,earlier=parent,scripts=rows,immutable_copy=pin(archive),runtime=runtime(),
        data=known_inputs(),private_manifests_as_reported_by_custodian_only=SUPPLIED,
        configuration=LOCK_ARGS,synthetic_arithmetic=selfcheck(),frozen_unix_ns=time.time_ns())
    save(path,data)
    print(pin(path),len(rows),len(data["data"]))


def verified(digest,name="SCORING_LOCK.json"):
    path=(FIX/name).resolve(strict=True)
    assert path.parent==FIX
    key=pin(path)
    assert key["sha256"]==digest
    data=read(path)
    assert data["configuration"]==LOCK_ARGS and SUPPLIED==data["private_manifests_as_reported_by_custodian_only"]
    assert data["runtime"]==runtime()
    for record in data["scripts"]+data["data"]+[data["immutable_copy"]]:
        exact(record)
    return key


if __name__=="__main__":
    if sys.argv[1]=="verify":
        print(verified(sys.argv[2],sys.argv[3] if len(sys.argv)>3 else "SCORING_LOCK.json"))
    else:
        build(*sys.argv[1:4])
