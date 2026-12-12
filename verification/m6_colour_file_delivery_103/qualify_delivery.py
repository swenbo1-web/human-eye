"""Offline handoff test on three real retained colour drafts. No original asset writes."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_colour_surround_reference_100_review"))
from receipts import app_transactions

A = "d7d28cba91a62028533f7d145571360552fa2724"
MEDIA = Path("D:/HumanEye/runs/M6-PLANNING-COLOUR-FILE-DELIVERY-103")
CASES = [
    ("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102", "m6_dense_skin_colour_102_review/WIRE.json", "ordinary"),
    ("D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101", "m6_colour_protection_choice_101_review/MODEL.json", "ordinary"),
    ("D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101", "m6_colour_protection_choice_101_review/MODEL.json", "explicit"),
]
read = lambda p: json.loads(p.read_bytes())
digest = lambda p: sha256(p.read_bytes()).hexdigest()
VIEWS = (("front","front"),("oblique","target_angle"))


def load_case(src):
    root, review, key = src
    audit = read(HERE.parent/review)[key]
    slot = Path(root)/"consumer/m001"/audit["slot"]
    rows = app_transactions(slot)
    bodies = [json.loads(out["content"][0]["text"]) for _,_,out in rows]
    assert [b["status"] for b in bodies]==["appearance_gallery","appearance_assessed","previewed","preview_view","reviewed","saved"]
    setup, = read(slot/"OWNED_INPUT.json")["cases"].values()
    for (_,inp,_), checked in zip(rows,audit["calls"],strict=True):
        meta = inp["_meta"]
        assert meta["callId"]==checked["execution"] and inp["arguments"]["session_id"]==setup["session"]
        assert meta["x-codex-turn-metadata"]["turn_id"]==audit["turn"]
    return slot, audit, setup, bodies


def verify(folder, audit, setup, bodies):
    gallery, assessed, preview, view, review, saved = bodies
    evidence = saved["verification"]
    assert evidence["verified"] and evidence["saved_file_unchanged"] and evidence["status"]=="verified"
    readback = evidence["verification"]["readback"]
    assert all(readback["checks"].values())
    assert Path(saved["path"])==Path(readback["path"])==Path(audit["published"]["saved"]["path"])
    assert saved["operation_id"]==evidence["operation_id"]==review["next_requests"]["save"]["operation_id"]
    assert saved["review_ref"]==review["review_ref"]
    assert saved["preview_ref"]==review["preview_ref"]==view["preview_ref"]==preview["preview_ref"]
    assert saved["changed_texels"]==preview["changed_texels"]==assessed["footprint"]["proposed_texels"]
    refs = {}
    for packet in (gallery,view):
        for pin,row in zip(packet["images"], packet["originals_delivery"]["files"],strict=True):
            role = row["role"]
            assert role==pin["role"] and role not in refs
            file=Path(row["path"])
            assert file.resolve().is_relative_to(folder/"delivery")
            assert file.parent.name==packet["image_binding"]
            assert file==Path(audit["published"][role]["path"]) and digest(file)==row["sha256"]==pin["sha256"]
            refs[role]=(file,pin)
    assert digest(Path(saved["path"]))==saved["saved_sha256"]==evidence["saved_file"]["sha256"]
    assembled,detail={},{}
    for (role,alias),attachment in zip(VIEWS,read(folder/"ACTUAL_MODEL_USER_IMAGES.json")["attachments"],strict=True):
        original,pin=refs[role]
        before,pre=refs[alias+"_before"]
        after,post=refs[alias+"_preview"]
        assert pre["camera"]==post["camera"]==dict(pin["camera"],crop=None)
        source=Path(setup["photos"][role]["path"])
        attached=Path(attachment["path"])
        assert pin["sha256"]==digest(source)==digest(attached)==gallery["photos"][role]["sha256"]
        assert pin["sha256"]!=pre["sha256"]
        def rgb(p):
            with Image.open(p) as image:
                assert image.size==(1440,1440)
                return np.asarray(image.convert("RGB"))
        start, prior, result = map(rgb,(original,before,after))
        assert np.array_equal(start,prior) and not np.array_equal(result,start)
        y,x=np.nonzero(np.any(result!=start,axis=2))
        detail[role]=dict(changed_pixels=len(x),point=[int(np.median(x)),int(np.median(y))],
            source_shared_with_publication=source.samefile(original),attachment_shared=attached.samefile(original),
            original_sha256=pin["sha256"],audit_before_sha256=pre["sha256"],after_sha256=post["sha256"],
            bytes=original.stat().st_size,bytes_saved_by_removing_text=original.stat().st_size-before.stat().st_size)
        assembled[role+"_original"]=original.as_posix()
        assembled[role+"_repaired"]=after.as_posix()
    assembled["verified_scene"]=Path(saved["path"]).as_posix()
    assert all(Path(p).resolve().is_relative_to(folder/"delivery") for p in assembled.values())
    labels=("正面原件","正面修复后","斜侧原件","斜侧修复后","已核验可编辑文件")
    links=[f"[{label}]({p})" for label,p in zip(labels,assembled.values(),strict=True)]
    before=json.dumps(saved,ensure_ascii=False)
    payload=json.dumps(dict(verified_results=links,**saved),ensure_ascii=False)
    assert all(link in payload[:10000] for link in links)
    return dict(case=audit["slot"], actual_originals=audit["original_png_files"], links=assembled,
                views=detail, saved_sha256=saved["saved_sha256"], texels=saved["changed_texels"],
                original_commit_characters=len(before), offline_with_links_characters=len(payload),
                extra_bytes=len(payload.encode())-len(before.encode()))


def isolated_test(tmp,photo):
    # Invoke the frozen publisher only on a scratch copy. No source bytes are ever opened for write.
    path=tmp/"publisher.py"
    path.write_bytes(subprocess.check_output(["git","show",A+":human_eye_plugin/local_refine_originals.py"]))
    desc=importlib.util.spec_from_file_location("publisher",path)
    mod=importlib.util.module_from_spec(desc)
    desc.loader.exec_module(mod)
    source=tmp/"private.png"
    source.write_bytes(photo.read_bytes())
    original=digest(source)
    record=dict(state="current",role="front",bytes=source.stat().st_size,sha256=original,width=1440,height=1440)
    old=mod._publish(tmp,"b"*64,record,source,use_frame_role=True,short_role=True,label="front")
    linked=Path(old["path"])
    assert linked.samefile(source)
    # Simulate loss of a delivered file's content only in the private directory.
    linked.write_bytes(b"temporary file replacement")
    assert digest(source)!=original
    source.write_bytes(photo.read_bytes())
    fresh=tmp/"separate.png"
    with fresh.open("xb") as stream:
        stream.write(source.read_bytes())
    assert not fresh.samefile(source) and digest(fresh)==original
    fresh.write_bytes(b"temporary file replacement")
    assert digest(source)==digest(photo)==original and digest(fresh)!=original
    return dict(legacy_alias_changed_scratch_source=True,separate_source_unchanged=True,original_untouched=True)


def main():
    data=[load_case(case) for case in CASES]
    cases=[verify(*entry) for entry in data]
    errors=[]
    for tag,i,j in [("different_asset",0,1),("same_input_different_session",1,2),("reversed_sessions",2,1)]:
        for stage in (0,3,5):
            slot, audit, setup, bodies = data[i]
            mixed=bodies.copy()
            mixed[stage]=data[j][3][stage]
            try:
                verify(slot,audit,setup,mixed)
            except AssertionError:
                errors.append([tag,stage])
            else:
                raise AssertionError((tag,stage))
    assert len(errors)==9
    with tempfile.TemporaryDirectory(prefix="m6-test-delivery-",dir=HERE) as tmp:
        isolation=isolated_test(Path(tmp),Path(cases[0]["links"]["front_original"]))
    print(isolation)
    summary=dict(offline_only=True, product=A, cases=cases, rejected_swaps=errors, private_test=isolation)
    (HERE/"QUALIFICATION.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    main()
