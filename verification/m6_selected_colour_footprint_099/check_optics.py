"""Compare the native camera, first-visible colour, original studio image, and a boundary-cut selection."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

sys.dont_write_bytecode = True
from qualify import BLENDER, HERE, PUB, blender, checked, differences, formal_rpc, membership, projected, read, rgb


def box_mask(shape, box):
    mask = np.zeros(shape, bool)
    mask[box["y1"]:box["y2"], box["x1"]:box["x2"]] = True
    return mask


def extent(points):
    y, x = np.where(points)
    return [int(x.min()), int(y.min()), int(x.max()+1), int(y.max()+1)] if x.size else None


def score_images(before, after, mask):
    delta = np.abs(before.astype(np.int16)-after).max(axis=2)
    return dict(inside=differences(before, after, mask), outside=differences(before, after, ~mask),
                nonzero_box=extent(delta > 0), outside_ge4_box=extent((delta >= 4) & ~mask))


def centre_only_candidates(data, rows, shape, view, sub):
    """An explicit unsafe comparator. Test only the point at the middle of each source texel."""
    h, w = shape
    tex = data["uv"].astype(float)*[w,h]
    tex[:,:,1] = h-tex[:,:,1]
    screen = projected(data["world"][data["tri"]], view)
    selected = []
    for row in rows:
        if not row["eligible"]:
            continue
        mid = np.array([row["x"]+.5,row["y"]+.5])
        points = []
        for face in row["faces"]:
            t = tex[face]
            edge_matrix = (t[1:]-t[0]).T
            if np.linalg.det(edge_matrix) == 0:
                continue
            u, v = np.linalg.solve(edge_matrix,mid-t[0])
            weights = np.array([1-u-v,u,v])
            if weights.min() >= 0:
                points.append(weights @ screen[face])
        if points and all(sub["x1"] < x < sub["x2"] and sub["y1"] < y < sub["y2"] for x,y in points):
            selected.append(row)
    return selected


def direct_scoped_render(work, job, rows, atlas, reference, mask):
    changed = atlas.copy()
    for row in rows:
        y, x = row["y"],row["x"]
        changed[y,x] = reference[y,x]
    Image.fromarray(changed).save(work/"partial.png")
    owners = sorted({i for row in rows for i in row["faces"]})
    blender(work,"render",dict(job,new_owners=owners,max_bounces=0,views=["front"]))
    before = rgb(work/"original_front.png")
    after = rgb(work/"partial_front.png")
    return dict(texels=len(rows),faces=len(owners),front=score_images(before,after,mask))


def audit(work):
    cases = read(PUB)["cases"]
    spec = cases["texture"]
    front = spec["views"]["front"]
    raw, wire = formal_rpc("s01")
    box = raw["selection"]["box"]
    flag = read(HERE.parent / "m6_skin_appearance_layer_094_review" / "DELIVERIES.json")["cases"]["texture"]
    delivery = Path(flag["path"])
    assert sha256(delivery.read_bytes()).hexdigest() == flag["sha256"]
    original = rgb(checked(front["file"]))
    healthy = rgb(checked(cases["healthy"]["views"]["front"]["file"]))
    mask = box_mask(original.shape[:2], box)
    owners = flag["ownership"]["surface_owners_actual"]
    job = dict(file=str(delivery), object=spec["object_name"], camera=front, owners=owners)
    (work / "job.json").write_text(json.dumps(job), encoding="utf-8")
    proc = subprocess.run(
        [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "-t", "3", "--python-exit-code", "13",
         "-P", str(HERE/"optics.py"), "--", str(work)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=160, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    assert proc.returncode == 0, proc.stdout.decode(errors="replace")[-2500:]
    modes = {}
    for mode in ("studio", "zero_bounces", "visible_colour"):
        before = rgb(work / f"{mode}_source.png")
        after = rgb(work / f"{mode}_restored.png")
        modes[mode] = score_images(before, after, mask)
        if mode == "studio":
            assert np.array_equal(before, original) and np.array_equal(after, healthy)
        modes[mode]["rgb_sha256"] = [sha256(a.tobytes()).hexdigest() for a in (before, after)]
    camera = read(work/"optics.json")

    # Set the right half of the original selection before computing membership.
    sub = dict(box, x1=(box["x1"] + box["x2"] + 1)//2)
    atlas = rgb(checked(spec["colour_source"]["current"]["image"]))
    reference = rgb(checked(spec["colour_source"]["reference"]["image"]))
    changed = np.argwhere(np.any(atlas != reference, axis=2))
    blender(work, "extract", dict(blend=str(checked(spec["blend"])), object=spec["object_name"],
                                 camera=front, archive=str(checked(spec["native"]))))
    with np.load(work/"surface.npz",allow_pickle=False) as data:
        rows, old, whole = membership(data,spec,changed,sub,atlas.shape[:2])
        centres = centre_only_candidates(data,rows,atlas.shape[:2],front,sub)
    chosen = [r for r in rows if r["eligible"] and r["margin"] > 2.]
    assert old == owners and 0 < len(chosen) < len(changed)
    result_atlas = atlas.copy()
    for item in chosen:
        y, x = item["y"], item["x"]
        result_atlas[y,x] = reference[y,x]
    Image.fromarray(result_atlas).save(work/"partial.png")
    living = sorted({i for r in chosen for i in r["faces"]})
    subjob = dict(blend=str(delivery),object=spec["object_name"],slot=spec["material_slot"],
                  old_owners=owners,new_owners=living)
    native = blender(work,"render",subjob)
    selection = {}
    for role in ("front","oblique"):
        before = rgb(work/f"original_{role}.png")
        after = rgb(work/f"partial_{role}.png")
        assert np.array_equal(before, rgb(checked(spec["views"][role]["file"])))
        ref = rgb(checked(cases["healthy"]["views"][role]["file"]))
        a = np.abs(before.astype(np.int16)-ref)
        b = np.abs(after.astype(np.int16)-ref)
        values = dict(changed=differences(before,after,np.ones(a.shape[:2],bool)),
                      remaining_vs_healthy=differences(after,ref,np.ones(a.shape[:2],bool)),
                      changed_previously_equal=differences(before,after,np.all(a==0,axis=2)),
                      pixels_with_any_channel_further=int(np.any(b>a,axis=2).sum()),
                      worst_additional_channel_error=int((b-a).max(initial=0)))
        if role == "front":
            values["by_selected_box"] = score_images(before, after, box_mask(a.shape[:2],sub))
        selection[role]=values
    sub_mask = box_mask(original.shape[:2],sub)
    controls = {name:direct_scoped_render(work,subjob,items,atlas,reference,sub_mask)
                for name,items in (("whole_cell_with_inset",chosen),("centre_only",centres))}
    assert sha256(delivery.read_bytes()).hexdigest() == flag["sha256"]
    return dict(input=wire, original_box=box, source_digest=flag["sha256"], camera=camera,
                photos=modes, right_half=dict(box=sub, eligible=len(chosen), kept_original=len(changed)-len(chosen),
                    wholly_contained_faces=len(whole), corrected_faces=len(living), source_cold_signature=native,
                    photos=selection,direct_colour_control=controls),
                scope="Independent in-memory planning controls, archived engineering layer; no ordinary 099 call.")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="m6-099-optics-") as tmp:
        result = audit(Path(tmp))
    (HERE/"OPTICS.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
