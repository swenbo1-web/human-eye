"""Render an offline review using original development photos and public reports only."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent


def build(primary, assisted, audit, key, target):
    raw = audit.read_bytes()
    if sha256(raw).hexdigest() != key:
        raise ValueError("audit_changed")
    checked = json.loads(raw)
    photos, items = {}, {}
    for group, parent in [("primary", primary), ("assisted", assisted)]:
        for name, case in checked[group].items():
            if not case["numbers_sha256"] or (group == "assisted" and name not in ("offset", "skip")):
                continue
            folder = parent/name
            body = (folder/"NUMBERS.json").read_bytes()
            if sha256(body).hexdigest() != case["numbers_sha256"]:
                raise ValueError("report_changed")
            obs = json.loads((folder/"workspace"/"m4_actual"/"OBSERVATION.json").read_bytes())
            identifiers, pixels = {}, {}
            profile = json.loads((folder/"workspace"/"PROFILE.json").read_bytes())
            rows = (profile.get("profile") or {}).get("stations") or [profile]
            points = [row["point"] for row in rows if row["point"] is not None]
            report = json.loads(body)
            stations = (report["current"] or {}).get("stations", [])
            for point, row in zip(points, stations, strict=True):
                if point["pixel"] != row["pixel"] or point["triangle"] != row["triangle"]:
                    raise ValueError("different_observation")
            for view in ("front", "oblique"):
                photo = obs["current"]["views"][view]["file"]
                data = Path(photo["path"]).read_bytes()
                photo_id = sha256(data).hexdigest()
                if photo_id != photo["sha256"] or len(data) != photo["bytes"]:
                    raise ValueError("photo_changed")
                photos[photo_id] = "data:image/png;base64," + b64encode(data).decode()
                identifiers[view] = photo_id
                pixels[view] = [p[view]["pixel"] for p in points]
            items[name] = dict(photo=identifiers, pixels=pixels, box=obs["request"]["region_xyxy_px"],
                               calls=case["calls"],
                               hash=case["numbers_sha256"], payload=body.decode())
    page = (HERE/"view.html").read_text("utf8")
    blob = json.dumps(dict(photos=photos, items=items), ensure_ascii=True, separators=(",", ":"))
    with target.open("xb") as f:
        f.write(page.replace("__PUBLIC_DATA__",blob.replace("<",r"\u003c")).encode("utf8"))
    print(json.dumps(dict(cases=len(items), photos=len(photos), bytes=target.stat().st_size,
                          sha256=sha256(target.read_bytes()).hexdigest())))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("python -IB build_view.py PRIMARY ASSISTED CHECKED.json SHA256 NEW_VIEW.html")
    _, base, joint, audit, key, target = sys.argv
    build(Path(base),Path(joint),Path(audit),key,Path(target))
