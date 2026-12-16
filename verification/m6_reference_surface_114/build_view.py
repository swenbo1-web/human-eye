"""Build an offline review from the operator's pinned originals. Never upload the output.

Original PNG bytes are passed through intact. Only plot the measured geometry and
conditional arithmetic overlay. No synthesis, no editing and no network requests.
"""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import numpy as np


def require(ok):
    if not ok:
        raise ValueError("unverified review evidence")


def file(item):
    data = Path(item["path"]).read_bytes()
    require(len(data)==item["bytes"] and sha256(data).hexdigest()==item["sha256"])
    return data


def get(path):
    return json.loads(path.read_bytes())


def picture(pin):
    data = file(pin)
    require(data.startswith(b"\x89PNG\r\n\x1a\n"))
    return dict(data="data:image/png;base64,"+b64encode(data).decode("ascii"), sha=pin["sha256"])


def registered(plan):
    root = json.loads(file(plan["reference"]["registration"]))
    inputs = json.loads(file(root["input"]))
    return inputs["sources"]


def coordinates(src):
    with np.load(BytesIO(file(src["native"])), allow_pickle=False) as z:
        xyz, tri = z["world"], z["triangles"]
    f = src["views"]["front"]
    n, h = f["full_resolution"]
    require(n==h and f["crop"] is None)
    m = np.array(f["world_camera"])
    camera = (xyz-m[:3,3])@m[:3,:3]
    uv = n/2 + camera[:,:2]*np.array([1.,-1.])*n/f["scale"]
    return n, tri, uv, -camera[:,2]*1000


def seen(root):
    a = root/"release_001"
    job = json.loads(file(get(a/"PLAN_LOCK.json")["plans"]["profile"]))
    src = registered(job)
    imgs = [picture(src[k]["views"]["front"]["file"]) for k in ("current","historical")]
    n, tri, uv, depth = coordinates(src["current"])
    m, other, old_uv, old_depth = coordinates(src["historical"])
    require(n==m==1440 and np.array_equal(tri,other) and np.array_equal(uv,old_uv))
    folder = a/"profile/workspace"
    records = get(folder/"PROFILE.json")["profile"]["stations"]
    study = get(folder/"STUDY.json")
    require(not study["trial_authorized"] and not study["writes"])
    report = study["report"]
    plan = study["candidate"]
    ids = report["vertices"]
    faces = report["affected_faces"]
    delta = depth-old_depth
    rest = delta.copy()
    rest[ids] *= 1-plan["fraction"]
    box = get(root/"audit_scope_003/AREA.json")["box"]
    require(abs(box["outside_mm2"]-report["outside_mm2"]) < 1.e-8)
    require(set(box["extended_faces"]) == set(report["extended_faces"]))
    stations = []
    for sample, item in zip(records,report["stations"],strict=True):
        point = sample["point"]
        i = point["triangle"]
        coeff = np.array(point["barycentric"])
        require(item["triangle"]==i and np.linalg.norm(coeff@uv[tri[i]]-point["pixel"])<1.e-5)
        require(abs(coeff@delta[tri[i]]-item["current_minus_old_mm"])<1.e-8)
        stations.append(dict(item, xy=point["pixel"], remaining=coeff@rest[tri[i]]))
    def pts(selection):
        return uv[selection].round(6).tolist()
    res = get(root/"audit_scope_003/AREA.json")["results"]
    match = get(root/"matched_001/MATCHED.json")["conditions"]
    edges = get(root/"seam_002/TRANSITIONS.json")["cases"]["lee"]["versions"]
    levels = []
    for k in ("current","saved112","full","continuous","area_only","area_and_gradient"):
        s = (res if k in res else match)[k]
        edge = edges["estimate" if k=="full" else k]
        require(edge["ring"]["edges"]==18 and edge["inside"]["edges"]==51)
        levels.append(dict(name=k, total=s["total_mm"], peak=s["peak_mm"], bend=s["bend_deg"],
                           ring=edge["ring"]["angle_error_deg"]["length_weighted_rms"],
                           inside=edge["inside"]["angle_error_deg"]["length_weighted_rms"],
                           worse=sum(edge[q]["angle_error_deg"]["worse"] for q in ("ring","inside")),
                           fixed=s["scores"]["fixed"], measured=s["scores"]["affected"]))
    return dict(images=imgs, size=n, box=job["region"], faces=[pts(tri[i]) for i in faces],
                boundary=pts(report["fixed_boundary"]), vertices=pts(ids), levels=levels,
                plan=plan, stations=stations, projection=box, before=report["before_rms_mm"])


def controls(root):
    folder = root/"joint_001"
    checked = get(root/"joint_check_001/VERIFIED.json")
    require(checked["current_equal"] and not checked["edits"])
    data = {}
    for label in ("none","toward","away"):
        job = json.loads(file(get(folder/"PLAN_LOCK.json")["plans"][label]))
        src = registered(job)["historical"] if job["reference"] else json.loads(file(job["current"]))["current"]
        w = folder/label/"workspace"
        stats = get(w/"REGION.json")
        require(not stats["writes"] and not stats["geometry_edit_authorized"])
        records = get(w/"PROFILE.json")["profile"]["stations"]
        ref = stats["reference"]
        values = [s["current_minus_old_mm"] for s in ref["report"]["stations"]] if ref else None
        image = picture(src["views"]["front"]["file"])
        data[label] = dict(image=image, actual=[s["point"]["pixel"] for s in records], values=values,
                           trial=ref["candidate"] if ref else None)
    return data


def cases(root):
    record = get(root/"scores_001/SUMMARY.json")["summary"]
    pairs = get(root/"comparison_002/DESCRIPTIVE.json")
    groups = {}
    for group, data in record.items():
        c = data["changed"]
        require(c["cases"]==64 and data["pairs"]["planned"]==32 and
                not any(c["review"].values()) and not any(data["controls"]["review"].values()))
        groups[group] = dict(one=c["raw"], both=data["pairs"]["both"],
                             budgets=pairs["groups"][group]["all_calls"], complete=c["measured"])
    distance = get(root/"distance_001/GROUPS.json")
    require(distance["boundary_mm"]==8 and distance["interpret_as"]=="descriptive_after_reveal_only")
    return dict(groups=groups, overlap=pairs["paired_a_c"], bands=distance["groups"])


if __name__=="__main__":
    source = Path(sys.argv[1]).resolve(strict=True)
    data = dict(seen=seen(source), paired=controls(source), cases=cases(source))
    template = Path(__file__).with_name("view.template.html").read_text("utf-8")
    require(template.count("@@VERIFIED_DATA@@")==1)
    content = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",",":"))
    page = template.replace("@@VERIFIED_DATA@@",content.replace("<",r"\u003c")).encode("utf-8")
    out = Path(sys.argv[2])
    with out.open("xb") as stream:
        stream.write(page)
    print(json.dumps(dict(sha256=sha256(page).hexdigest(), bytes=len(page), images=5)))
