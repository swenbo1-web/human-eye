"""Recompute the 035 decision from pixels, native triangles and camera samples."""
from collections import deque
from hashlib import sha256
from pathlib import Path
import json
import subprocess

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-NEIGHBOR-APPEARANCE-035")
PRIOR = ROOT.parent / "M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001"
FOLDER = "verification/m6_plugin_refine_neighbor_appearance_035"
DELIVERY = "08597d92e7e4b5e1033a98318ae580b6da2a80e4"
PARENT = "3d875ca9d9770b0235b04b23403e62dedebc9de3"
MANIFEST = "f11ea5e2b59e90193f4f7cf358bbaccba630b3f09ac0f5653ea67834a15627d8"


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.check_output(["git", "-C", str(IMPL), *args])


def checked(pin):
    path = Path(pin["path"])
    assert path.stat().st_size == (pin["bytes"] if "bytes" in pin else pin["encoded_bytes"])
    assert sha256(path.read_bytes()).hexdigest() == pin["sha256"]
    return path


def rgba(pin):
    with Image.open(checked(pin)) as image:
        return np.array(image.convert("RGBA"))


def inventory():
    assert git("rev-parse", DELIVERY+"^").decode().strip() == PARENT
    changed = git("diff", "--name-only", PARENT, DELIVERY).decode().splitlines()
    assert changed and all(s.startswith(FOLDER+"/") for s in changed)
    index = json.loads(git("show", f"{DELIVERY}:{FOLDER}/EVIDENCE.json"))
    assert git("rev-parse", index["contract"]).decode().strip() == "864470cf1094afd0643e8ccff2ad2090e1eed2ea"
    for row in index["source_files"]:
        assert checked(row).read_bytes() == git("show", f"{DELIVERY}:{FOLDER}/"+row["relative"])
    manifest = checked(index["inventory"])
    assert manifest == ROOT/"RAW_INVENTORY.json" and index["inventory"]["sha256"] == MANIFEST
    raw = read(manifest)
    records = {r["relative"]: checked(r) for r in raw["files"]}
    assert all(p.resolve() == (ROOT/n).resolve() and p.resolve().is_relative_to(ROOT.resolve()) for n,p in records.items())
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p != manifest}
    extras = sorted(actual-set(records))
    assert extras in ([], ["coordination/CALLBACK_RECEIPT.json"])
    assert set(records) <= actual and len(records) == len(raw["files"]) == raw["entries"] == 138
    assert sum(p.stat().st_size for p in records.values()) == raw["file_bytes"] == 45195240
    for name, pin in index["primary_evidence"].items():
        assert records[name] == checked(pin)
    return {"commit": DELIVERY, "parent": PARENT, "files": len(records), "bytes": raw["file_bytes"],
            "manifest_sha256": MANIFEST, "post_seal_coordination_files": extras}


def largest_group(coordinates):
    remaining = set(coordinates)
    largest = 0
    while remaining:
        queue = deque([remaining.pop()])
        members = 0
        while queue:
            x,y = queue.popleft()
            members += 1
            for ax in range(x-1,x+2):
                for ay in range(y-1,y+2):
                    if (ax,ay) in remaining:
                        remaining.remove((ax,ay))
                        queue.append((ax,ay))
        largest = max(members, largest)
    return largest


def windows(faces, triangles):
    count, covered = 0, set()
    for x,y in faces:
        patch = [(x+i,y+j) for i in range(3) for j in range(3)]
        if not all(p in faces for p in patch):
            continue
        adjacent = [(p,(p[0]+dx,p[1]+dy)) for p in patch for dx,dy in ((1,0),(0,1))
                    if p[0]+dx<x+3 and p[1]+dy<y+3]
        if any(faces[p] != faces[q] and len(set(triangles[faces[p]]) & set(triangles[faces[q]])) < 2
               for p,q in adjacent):
            continue
        count += 1
        covered.update(patch)
    return count, len(covered)


def screen(record, arrays, triangles, moved, allowed, protected, in_roi, comparable):
    before, after = (rgba(record[key]) for key in ("before_png","after_png"))
    for original, repeat in zip((before,after),record["same_state_repeats"],strict=True):
        assert np.array_equal(original, rgba(repeat["repeat"]))
    delta = np.abs(before[:,:,:3].astype(np.int16)-after[:,:,:3]).max(axis=2)
    xy = arrays["xy"]
    x,y = xy.T
    first, last = arrays["before_hits"], arrays["after_hits"]
    face = first[:,0]
    stable = (face>=0) & (first==face[:,None]).all(axis=1) & (last==face[:,None]).all(axis=1)
    stable &= (before[y,x,3]==255) & (after[y,x,3]==255)
    known = stable & in_roi
    assert int(known.sum()) == record["scope_and_coverage"]["roi_attributed_native_skin"]
    corners = triangles[np.maximum(face,0)]
    changed = delta[y,x]>=4
    threshold_counts = {str(k):int((delta>=k).sum()) for k in (1,2,4,8)}
    assert threshold_counts == record["full_frame_rgb_delta_counts"]
    outside = stable & changed & ~(allowed[corners]|protected[corners]|moved[corners]).any(axis=1)
    outside_set = [tuple(row) for row in xy[outside].tolist()]
    assert len(outside_set) == record["fixed_outside_replication"]["pixel_count"]
    largest = largest_group(outside_set)
    assert largest == record["fixed_outside_replication"]["largest_8_connected_group"]
    eligible = known & ~moved[corners].any(axis=1) & changed & comparable
    count, unique = windows(dict(zip(map(tuple,xy[eligible]),face[eligible],strict=True)),triangles)
    assert (count,unique) == (record["local_rule"]["qualifying_windows"],record["local_rule"]["qualifying_pixels"])
    return {"windows":count, "union_pixels":unique, "mapped_roi_pixels":int(known.sum()),
            "screened_full_frame":threshold_counts["4"],"fixed_outside":len(outside_set),"largest_outside_group":largest}


def ordinary():
    saved = read(ROOT/"scoring/ordinary_001/RESULT.json")
    historical = read(HERE.parent/"m6_after_stroke_visibility_034_review/PICTURE_READBACK.json")
    result = {}
    for name, evidence in saved["actual_cases"].items():
        prior = PRIOR/(name+"_open")
        with np.load(prior/"SELECTED_MEDIUM_ARRAYS.npz") as a, np.load(prior/"ACTUAL_TRIAL_ARRAYS.npz") as b:
            old, new = a["world"], b["world"]
            moved = np.any(old!=new,axis=1)
            assert np.array_equal(moved, np.any(np.ascontiguousarray(old).view(np.uint8).reshape(len(old),-1)
                                               !=np.ascontiguousarray(new).view(np.uint8).reshape(len(new),-1),axis=1))
            tris = a["triangles"]
            assert np.array_equal(tris,b["triangles"])
        config = read(prior/"LIVE_CENTER_TRANSITION_032.json")["local_refine"]
        allowed = np.isin(np.arange(len(moved)),config["center_permission"]["vertices"])
        hard = np.isin(np.arange(len(moved)),sum(config["registration"]["hard_regions"].values(),[]))
        assert not moved[~allowed|hard].any()
        result[name] = {"actual_moved":int(moved.sum()),"protected_or_outside_moved":0,"views":{}}
        for role,record in evidence["three_views"].items():
            root = ROOT/"captures/ordinary_001"/name
            with np.load(root/"maps"/(role+"_MAP.npz")) as rays, np.load(root/(role+"_INPUTS.npz")) as frozen:
                assert all(np.array_equal(rays[k],frozen[k]) for k in ("xy","roi_mask","roi_faces"))
                x,y = rays["xy"].T
                in_roi = frozen["roi_mask"][y,x] & frozen["roi_faces"][np.maximum(rays["before_hits"][:,0],0)]
                result[name]["views"][role] = screen(record,rays,tris,moved,allowed,hard,in_roi,True)
                independent = historical[name]["views"][role]
                assert historical[name]["moved"] == int(moved.sum())
                assert independent["png_sha256"] == [record[k]["sha256"] for k in ("before_png","after_png")]
                assert independent["pixel_counts"] == record["full_frame_rgb_delta_counts"]
                assert independent["counts"].get("fixed_face_all_vertices_outside_permitted_stroke",0) == result[name]["views"][role]["fixed_outside"]
                assert independent["largest_8_connected_fixed_outside_group"] == result[name]["views"][role]["largest_outside_group"]
                result[name]["views"][role]["hard_protected_face_screened_pixels"] = independent["counts"].get("fixed_face_all_vertices_hard_protected",0)
                assert all(v["same_png_bytes"] and checked(v["repeat"]).read_bytes() == checked(record[k]).read_bytes()
                           for v,k in zip(record["same_state_repeats"],("before_png","after_png"),strict=True))
    pairs = {}
    for key,row in saved["real_025_negative"]["run"].items():
        diff = np.abs(rgba(row["pngs"]["before"])[:,:,:3].astype(int)-rgba(row["pngs"]["after"])[:,:,:3])
        pairs[key] = {"changed":int(diff.any(axis=2).sum()),"largest_channel":int(diff.max())}
        expected = {"s03": (11,3), "s04": (0,0)}
        assert (pairs[key]["changed"],pairs[key]["largest_channel"]) == expected[key]
    return result, pairs


def independent_family():
    root = ROOT/"yunhex_001"
    freeze = read(root/"FROZEN.json")
    result = {}
    capture = root/"capture_001"
    original = read(capture/"normal/REOPEN.json")
    with np.load(checked(original["geometry_identity"]["input_native"])) as base, np.load(root/"controls/metadata.npz") as meta:
        for condition,state in (("same_state","normal"),("normal_only","normal_only"),("lighting_only","lighting_only"),("occluded","occluded")):
            reopen = read(capture/state/"REOPEN.json")
            assert reopen["geometry_identity"]["all_arrays_exact"] and reopen["same_input_on_disk"]
            assert (original["actual_lights"] == reopen["actual_lights"]) == (state!="lighting_only")
            with np.load(checked(reopen["geometry_identity"]["input_native"])) as cur:
                assert len(base["world"])==26819 and np.array_equal(base["triangles"],meta["triangles"])
                if state=="occluded":
                    assert len(cur["world"])==24911
                else:
                    assert np.array_equal(base["world"],cur["world"]) and np.array_equal(base["triangles"],cur["triangles"])
                    assert np.array_equal(base["world_shading_corner"],cur["world_shading_corner"]) == (state!="normal_only")
            result[condition]={}
            for role in ("front","oblique"):
                record = read(root/"score_001"/(condition+"_"+role+".json"))
                rect = freeze["windows"][role]["rect_xyxy_half_open"]
                expected = {(x,y) for x in range(rect[0],rect[2]) for y in range(rect[1],rect[3])}
                with np.load(root/"controls"/condition/(role+".npz")) as rays:
                    assert len(rays["xy"])==375 and set(map(tuple,rays["xy"]))==expected
                    for side,source in (("before","normal"),("after",state)):
                        with np.load(capture/source/(role+"_RAYS.npz")) as native:
                            assert np.array_equal(native["xy"],rays["xy"])
                            for prop in ("hits","owners","polygons"):
                                assert np.array_equal(native[prop],rays[side+"_"+prop])
                            if state=="occluded" and side=="after":
                                assert (native["hits"]<0).all() and np.all(native["owners"]=="Layer")
                    result[condition][role]=screen(record,rays,meta["triangles"],meta["moved"],meta["writable"],
                                                   meta["protected"],np.ones(375,dtype=bool),
                                                   condition in ("same_state","normal_only"))
    return result


if __name__ == "__main__":
    audit = {"inventory":inventory()}
    audit["ordinary"],audit["real_zero_025"] = ordinary()
    audit["yunhex"] = independent_family()
    assert [audit["yunhex"]["normal_only"][v]["windows"] for v in ("front","oblique")] == [66,50]
    assert not any(v["windows"] for s in audit["ordinary"].values() for v in s["views"].values())
    assert not any(v["windows"] for k,s in audit["yunhex"].items() if k!="normal_only" for v in s.values())
    audit["decision"] = "no_product_change"
    (HERE/"RESULTS.json").write_bytes((json.dumps(audit,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    print(audit["decision"], audit["inventory"]["files"])
