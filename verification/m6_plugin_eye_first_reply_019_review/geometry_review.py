"""Reconstruct the first visible surface and the separate shading and light controls."""

import base64
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_cause_018_review"))
from geometry import rebuild

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019")
RT = ROOT / "runtime"


def read(path):
    return json.loads(path.read_bytes())


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=float)


def counterfactuals():
    root = ROOT / "fixtures"
    truth = read(root / "richie/private/TRUTH_002.json")
    x0, y0, x1, y1 = truth["analysis_box"]
    richie = {}
    for name in ("mixed", "geometry", "normals"):
        case = truth["roles"][name]
        richie[name] = rgb(root / f"richie/private/inspect_{case}_001/front.png")[y0:y1, x0:x1]
    yunhex = {}
    for name, folder in {"mixed": "run_003/read_w731d6830", "geometry": "run_002/read_w2c01d5a4",
                         "normals": "run_003/read_w3f2ddbb1"}.items():
        yunhex[name] = rgb(root / "yunhex" / folder / "front.png")[305:364, 336:409]
    out = {}
    for character, pictures in (("richie", richie), ("yunhex", yunhex)):
        out[character] = {}
        for condition, changed in (("geometry", "shading"), ("normals", "shape")):
            diff = pictures["mixed"] - pictures[condition]
            out[character][changed] = {
                "different_pixels": int(np.any(diff != 0, axis=-1).sum()),
                "max_channel_difference_at_least_four": int((np.abs(diff).max(axis=-1) >= 4).sum()),
                "rms_rgb8": float(np.sqrt(np.mean(diff ** 2))),
            }
    checks = out["richie"]
    assert [checks[k]["max_channel_difference_at_least_four"] for k in ("shading", "shape")] == [2584, 2943]
    assert [out["yunhex"][k]["different_pixels"] for k in ("shading", "shape")] == [2922, 3827]
    return out


def client_body(folder):
    packet = read(folder / "CLIENT_ACTION_01.json")["reply"]["content"]
    body = json.loads(packet[0]["text"])
    images = [base64.b64decode(p["data"], validate=True) for p in packet[1:]]
    return body, images


def decode_light_capture(folder, box):
    body, _ = client_body(folder)
    light = next(s for s in body["sections"] if s["evidence"] == "lighting")
    frame = next(v for v in light["facts"]["frames"] if v["surface"] == "current")
    origin = next((folder / "evidence").rglob("NATIVE.json")).parent
    dx, dy = frame["crop_xyxy"][:2]
    x0, y0, x1, y1 = box
    current, reference = (rgb(origin / f"CROP_CURRENT_{role}.png") for role in ("CURRENT", "REFERENCE"))
    delta = (reference - current)[y0-dy:y1-dy, x0-dx:x1-dx]
    assert delta.shape == (y1-y0, x1-x0, 3)
    return float((delta @ [.2126, .7152, .0722]).mean())


def main():
    plan = read(RT / "FORMAL_PLAN.json")
    groups = {}
    for spec in plan["slots"]:
        groups.setdefault((spec["family"], spec["case"]), {})[spec["arm"]] = spec["id"]
    result = {}
    for (family, case), arms in groups.items():
        control = RT / "engineering_002" / arms["A"]
        candidate = RT / "engineering_002" / arms["B"]
        a, pictures = client_body(control)
        b, attachments = client_body(candidate)
        fa, fb = ({s["evidence"]: s["facts"] for s in body["sections"]} for body in (a, b))
        assert fa == fb
        maps = b["image_delivery"]
        assert len(maps) == len(pictures)
        for row, image in zip(maps, pictures):
            assert image == attachments[row["attachment_index"]]
            assert hashlib.sha256(image).hexdigest() == row["png_sha256"]
        condition = plan["condition_by_case_private"][case]
        rec = rebuild(candidate, fb)
        assert bool(rec["authored_changes"]) == (condition in {"mixed", "normals"})
        if condition == "hidden":
            assert not rec["paired"] and rec["approved_reference_image_withheld"]
        if condition == "light":
            box = [404, 363, 411, 370] if family == "richie" else [360, 327, 385, 342]
            delta = [decode_light_capture(p, box) for p in (control, candidate)]
            assert delta[0] == delta[1] and (delta[0] < 0) == (family == "richie")
            rec["local_reference_minus_current_luma_rgb8"] = delta[0]
        result[f"{family}/{condition}"] = rec
    assert len(result) == 12
    output = {"engineering_cases": result, "mixed_render_controls": counterfactuals()}
    (HERE / "GEOMETRY.json").write_bytes((json.dumps(output, indent=2) + "\n").encode())
    print(json.dumps(output["mixed_render_controls"]))


if __name__ == "__main__":
    main()
