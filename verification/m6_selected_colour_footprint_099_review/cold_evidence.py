"""Cold-open the actual 099 saved or withdrawn drafts. Score material support and full-size photos."""
from hashlib import sha256, file_digest
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
PILOT = HERE.parent / "m6_selected_colour_footprint_099"
BASE = HERE.parent / "m6_skin_appearance_layer_094_review"
sys.path.insert(0,str(PILOT))
from qualify import BLENDER, PUB, checked, membership, read, rgb
from check_optics import box_mask, score_images

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099")
CASES = [
    ("full","b_final_full_revert_004/texture","texture"),
    ("half","b_final_half_004/texture","texture"),
    ("holdout","b_final_saved_holdout_004/holdout","holdout"),
    ("shared","b_shared_004/shared","shared"),
]


def digest(p):
    with p.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def blender(script, job, tmp):
    (tmp/"job.json").write_text(json.dumps(job),encoding="utf-8")
    p = subprocess.run([BLENDER,"-b","--factory-startup","--disable-autoexec","-t","3",
                        "--python-exit-code","13","-P",str(script),"--",str(tmp)],
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240,
                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    assert p.returncode == 0, p.stdout.decode(errors="replace")[-2500:]


def compare_health(before, after, health):
    a = np.abs(before.astype(np.int16)-health)
    b = np.abs(after.astype(np.int16)-health)
    return dict(before_different=int(a.any(2).sum()),remaining=int(b.any(2).sum()),
                previously_equal_now_different=int((~a.any(2)&b.any(2)).sum()),
                pixels_with_channel_worse=int((b>a).any(2).sum()),max_extra_dn=int((b-a).max()))


def case(label, slot, kind, work):
    directory = ROOT/"engineering"/slot
    outcome = read(directory/"RESULT.json")
    selection = read(directory/"SELECTION.json")["value"]
    source = checked(outcome["asset"])
    asset, = (list((directory/"delivery").glob("*.blend")) if label in {"shared","holdout"}
              else list((directory/"qa_independent_preview").glob("*.blend")))
    start = digest(asset)
    specbook = ROOT/"fixture/holdout_001_corrected/PUBLIC.json" if kind == "holdout" else PUB
    catalog = read(specbook)["cases"]
    spec = catalog[kind]
    allowed = set(spec["writable_faces"])-set(spec["protected_faces"])
    blender(BASE/"cold.py",dict(source=str(source),trial=str(asset),allowed=sorted(allowed)),work)
    cold = read(work/"cold.json")
    owners = cold["material_slot_changed_faces"]
    assert set(owners) <= allowed
    atlas = rgb(checked(spec["colour_source"]["current"]["image"]))
    reference = rgb(checked(spec["colour_source"]["reference"]["image"]))
    changed = np.argwhere(np.any(atlas!=reference,axis=2))
    entries = list(cold["native_slot_sources"].values())
    assert all(np.array_equal(rgb(work/(v["original"]+".png")),atlas) for v in entries)
    packed, = [rgb(work/(v["correction"]+".png")) for v in entries if "correction" in v]
    actual = {tuple(row) for row in np.argwhere((atlas!=packed).any(2)).tolist()}
    published = {tuple(reversed(v["texel_top_left"])):set(v["native_faces"]) for v in selection["footprint"]["proposed"]}
    assert actual==published.keys()
    assert np.all(np.any(packed!=atlas,axis=2) <= np.all(packed==reference,axis=2))
    box = selection["selection"]["box"]
    with np.load(work/"mesh.npz",allow_pickle=False) as raw:
        transform = raw["world"]
        world = raw["xyz"].astype(float)@transform[:3,:3].T+transform[:3,3]
        rows, _, _ = membership(dict(uv=raw["uv"],tri=raw["faces"],world=world),spec,changed,box,atlas.shape[:2])
    selected = [r for r in rows if (r["y"],r["x"]) in actual]
    assert all(r["eligible"] and r["margin"] >= 2 and set(r["faces"])==published[(r["y"],r["x"])] for r in selected)
    assert set(owners)==set.union(*published.values())
    ordinary = {v["role"]:checked(v) for v in outcome["review_originals"]}
    pictures = {}
    for role in ("front","oblique"):
        before = rgb(work/("off_"+role+".png"))
        after = rgb(work/("on_"+role+".png"))
        assert np.array_equal(after,rgb(work/("back_on_"+role+".png")))
        assert np.array_equal(before,rgb(checked(spec["views"][role]["file"])))
        prefix = "target-angle" if role=="oblique" else "front"
        for state, expected in (("before",before),("preview",after)):
            actual_path = next(v for k,v in ordinary.items() if v.name.startswith(prefix+"-"+state))
            assert np.array_equal(expected,rgb(actual_path))
        table = dict(before_rgb_sha256=sha256(before.tobytes()).hexdigest(),after_rgb_sha256=sha256(after.tobytes()).hexdigest())
        if label != "shared":
            table["health"] = compare_health(before,after,rgb(checked(catalog["healthy"]["views"][role]["file"])))
        if role=="front":
            table["original_studio"] = score_images(before,after,box_mask(before.shape[:2],box))
        pictures[role]=table
    if label != "shared":
        job=dict(file=str(asset),object=spec["object_name"],camera=spec["views"]["front"],owners=owners)
        blender(PILOT/"optics.py",job,work)
        for mode in ("studio","zero_bounces","visible_colour"):
            a,b=[rgb(work/(mode+"_"+state+".png")) for state in ("source","restored")]
            new=score_images(a,b,box_mask(a.shape[:2],box))
            if mode=="studio":
                assert new==pictures["front"]["original_studio"]
            else:
                assert new["outside"]["changed"]==0
            pictures["front"][mode]=new
    elif cold["verified_shared"]:
        from qualify import projected
        for role in ("front","oblique"):
            xy=projected(np.array(cold["shared_world"]),spec["views"][role])
            center=xy.mean(0)
            xy=xy[np.argsort(np.arctan2(xy[:,1]-center[1],xy[:,0]-center[0]))]
            a,b=[rgb(work/(state+"_"+role+".png")) for state in ("off","on")]
            yy,xx=np.ogrid[:a.shape[0],:a.shape[1]]
            mask=np.ones(a.shape[:2],bool)
            for u,v in zip(xy,np.roll(xy,-1,axis=0)):
                dx,dy=v-u
                mask &= dx*(yy+.5-u[1])-dy*(xx+.5-u[0])>np.hypot(dx,dy)
            assert np.array_equal(a[mask],b[mask])
            pictures[role]["shared_user_pixels_unchanged"]=int(mask.sum())
    assert start==digest(asset) and source==checked(outcome["asset"])
    return dict(path=str(asset),sha256=start,artifact="saved" if label in {"holdout","shared"} else "QA copy of live preview before revert",
                rectangle=box,atlas_difference=len(changed),native_restored=len(actual),remaining=len(changed)-len(actual),
                native_faces=owners,min_margin_px=min(v["margin"] for v in selected),native_data=cold["geometry"],
                scope_recheck="Exact UV cell clipping, committed native owners, registered camera and original studio renders",
                pictures=pictures)


if __name__=="__main__":
    results={}
    for label,slot,kind in CASES:
        with TemporaryDirectory(prefix="m6-plan-099-cold-") as tmp:
            results[label]=case(label,slot,kind,Path(tmp))
    (HERE/"COLD.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8",newline="\n")
