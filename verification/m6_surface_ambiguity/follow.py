"""A direct, independent current measurement at the disclosed material witness.

Only the new precommitted diagnostic files of contrast.py are accepted. Each
target is re-registered as a separate current object in a fresh host. The M4
anchoring call and two diagnostic readings are explicitly distinguished.
"""
import json
from math import dist
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent/"m4_m6_current_point_113"
sys.path[:0] = [str(HERE), str(HARNESS)]
from kit_acceptance import pin, checked, templates, check_kit, need, put, MEASURE
from host_lab import KIT_INDEX


def load(ref):
    return json.loads(checked(ref))


def run(path, expected, kind, root):
    begin = perf_counter()
    lock = pin(path)
    need(lock["sha256"] == expected and kind in ("current", "target", "low"), "unregistered_test")
    manifest = load(lock)
    for script in manifest["scripts"].values():
        checked(script)
    q = load(manifest["plans"][kind])
    need(q["evidence"] == manifest["compare"] and q["kind"] == kind, "unrelated_check")
    marker = load(q["evidence"])["checks"]["first+second"]["verdict"]["effect"]["witness"]
    need(q["pixel"] == marker["origin_xy_px"] and q["face"] == marker["face"], "point_changed")
    reg = load(q["source"])
    cur = reg["current"]
    box, kit = q["region"], Path(q["kit"]).resolve(strict=True)
    need(reg["schema"] == "m4.current_registration.v1" and q["kit_sha256"] == KIT_INDEX, "bad_source")
    meta, _, _ = check_kit(kit, KIT_INDEX)
    install = load(q["installation"])
    site = Path(install["installation"]).resolve(strict=True)
    need(install["kit_sha256"] == KIT_INDEX and install["source_sha256"] == meta["source_sha256"],
         "bad_installation")
    sys.path[:0] = [str(kit), str(site)]
    import commission_current
    import owner_session
    import joint
    import joint_acceptance as ja
    for module in (commission_current, owner_session, joint):
        need(Path(module.__file__).resolve().parent == kit, "bad_package")
    root.mkdir(exist_ok=False)
    binding = commission_current.commission(root/"registration", cur, capture=reg["capture"],
              closed=reg["closed"], installation=q["installation"],
              focus_policy="assisted_horizontal", region_xyxy_px=box)
    spec, current = owner_session._inputs(binding)
    owner_session._site(spec)
    need(current == cur, "changed_registration")
    original = ja.copy_pin(cur["source"], root/"input.blend")
    (root/"delivery").mkdir()
    for role, view in cur["views"].items():
        ja.copy_pin(view["file"], root/(role+".png"))
    settings = owner_session._configuration(root, cur, install, box, 12345, ja.SESSION)
    item = dict(session_id=ja.SESSION, registration={}, output_root=str(root/"delivery"),
                armed_input=original["path"], expected_input_sha256=original["sha256"], op=MEASURE,
                current_reference=settings["local_refine"]["current_reference"])
    fixture = pin(HARNESS/"joint_fixture.py")
    plan = dict(current=original, owner=binding, spec=item, fixture=fixture, source=lock,
                launcher=pin(Path(__file__).resolve()), installation=q["installation"],
                templates=templates(site, root, original, item))
    put(root/"PLAN.json", plan)

    def choose(menu, png):
        need(png == checked(cur["views"]["front"]["file"]), "source_image_changed")
        return {"menu_id": menu["menu_id"], "choice": menu["rows"][1][1]}

    with ja.blender(root, q["blender"], fixture) as port, ja.stdio(root, install, plan, port) as call:
        primary = joint.review_current(binding_pin=binding, current_file=Path(original["path"]),
                    host_port=port, session_id=ja.SESSION, call_tool=call, out=root/"m4_actual",
                    region_xyxy_px=box, include_profile=False, choose=choose)
        put(root/"ANCHOR.json", primary)
        need((primary.get("point") or {}).get("pixel") == [320., 320.] and not primary["writes"],
             "primary_unavailable")
        pts = []
        for p in (q["pixel"], list(map(round, q["pixel"]))):
            base = dict(op=MEASURE, session_id=ja.SESSION)
            photo = json.loads(call(owner_session.TOOL, base)["content"][0]["text"])
            need(photo["status"] == "photo_ready" and not photo["writes"], "no_current_image")
            point = json.loads(call(owner_session.TOOL, dict(base, photo_ref=photo["photo_ref"],
                                                            pixel=p))["content"][0]["text"])
            need(point["status"] == "observed" and point["pixel"] == p
                 and point["source_sha256"] == cur["source"]["sha256"]
                 and point["binding_sha256"] == photo["binding_sha256"]
                 and point["region_xyxy_px"] == box and not point["writes"]
                 and point["read_only"] and not point["geometry_edit_authorized"]
                 and point["repair_direction"] == point["historical_correspondence"] == "unknown",
                 "changed_point")
            pts.append(point)
    checked(original)
    checked(cur["source"])
    read = lambda title: json.loads((root/(title+".json")).read_bytes())
    wire = read("WIRE")
    before, after = read("BEFORE"), read("AFTER")
    need(wire["eof"] and len(wire["records"]) == 8 and after == dict(before, requests=11)
         and not any((root/"delivery").iterdir()) and not (root/"STATE.json").exists(), "bad_session")
    for key in ("BLENDER_CLOSED", "M6_CLOSED"):
        closed = read(key)
        need(not closed["forced"] and closed["exit_code"] == 0, "not_closed")
    exact, rounded = pts
    need(exact["triangle"] == marker["face"] and exact["ordered_vertices"] == marker["ordered_vertices"]
         and dist(exact["barycentric"], marker["barycentric"]) <= 1e-8, "wrong_face")
    key = {"current": ("left", "current"), "target": ("left", "history"), "low": ("right", "history")}[kind]
    source = marker[key[0]]["reprojections"][key[1]]
    for role in ("front", "oblique"):
        need(exact[role]["triangle"] == marker["face"]
             and dist(exact[role]["pixel"], source[role]["pixel"]) < .0001
             and abs(exact[role]["depth_m"]*1000-source[role]["depth_mm"]) < .0001, "reprojection_error")
    result = dict(source=kind, anchor_calls=dict(m4=2, m6=2), additional_m6=4, elapsed_s=perf_counter()-begin,
                  exact=exact, rounded=rounded, difference_mm=1000*dist(exact["world_m"], rounded["world_m"]),
                  writes=0, authorization=False)
    put(root/"RESULT.json", result)
    print(kind, exact["triangle"], rounded["triangle"], result["difference_mm"])


if __name__ == "__main__":
    need(sys.flags.isolated and sys.flags.dont_write_bytecode, "private_interpreter_required")
    p, key, label, out = sys.argv[1:]
    run(Path(p).resolve(strict=True), key, label, Path(out).resolve())
