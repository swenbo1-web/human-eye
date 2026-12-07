"""Read pre-existing public inputs. No trial, render, save or private score read."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
PREFIX = "M6_092_NATIVE="
ROLE = {
    "damaged": "build_003/lee_perry_smith/wide",
    "archived_shape": "release_001/lee_perry_smith/healthy",
    "other_light": "release_001/lee_perry_smith/different_light",
}


def meta(p):
    p = Path(p)
    return {"path": p.as_posix(), "bytes": p.stat().st_size,
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}


def read(p):
    return json.loads(Path(p).read_bytes())


def native():
    import bpy
    import numpy as np
    def digest(a):
        return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
    def dump_matrix(o):
        return np.asarray(o.matrix_world, dtype="<f8").tolist()
    scene = bpy.context.scene
    ob = scene.objects["Registered surface"]
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        v = np.empty(3 * len(me.vertices), dtype="<f4")
        t = np.empty(3 * len(me.loop_triangles), dtype="<i4")
        mi = np.empty(len(me.polygons), dtype="<i4")
        cn = np.empty(3 * len(me.corner_normals), dtype="<f4")
        me.vertices.foreach_get("co", v)
        me.loop_triangles.foreach_get("vertices", t)
        me.polygons.foreach_get("material_index", mi)
        me.corner_normals.foreach_get("vector", cn)
        lights = [{"name": o.name, "type": o.data.type, "energy": o.data.energy,
                   "color": list(o.data.color), "matrix": dump_matrix(o)}
                  for o in sorted(scene.objects, key=lambda x: x.name) if o.type == "LIGHT"]
        settings = scene.display.shading
        result = {"version": bpy.app.version_string, "frame": [scene.frame_current, scene.frame_subframe],
                  "vertices": len(me.vertices), "triangles": len(t) // 3,
                  "xyz_local": digest(v), "object_matrix": dump_matrix(ev), "triangle_order": digest(t),
                  "material_assignment": digest(mi), "material_slots": [m.name if m else None for m in me.materials],
                  "display_colors": [list(m.diffuse_color) if m else None for m in me.materials],
                  "evaluated_corner_normals": digest(cn),
                  "keys": [k.name for k in ob.data.shape_keys.key_blocks] if ob.data.shape_keys else [],
                  "lights": lights, "display": {"light": settings.light, "studio_light": settings.studio_light,
                  "rotation": settings.studiolight_rotate_z}, "engine": scene.render.engine}
        print(PREFIX + json.dumps(result, allow_nan=False, sort_keys=True))
    finally:
        ev.to_mesh_clear()


def outer():
    import numpy as np
    from PIL import Image
    args = argparse.ArgumentParser()
    args.add_argument("--blender", type=Path, default=Path("D:/Tools/blender5.2/blender.exe"))
    args.add_argument("--verify", action="store_true")
    opts = args.parse_args()
    base = RUNS / "M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input"
    evidence, packets = {}, {}
    for role, folder in ROLE.items():
        f = base / folder
        packet = packets[role] = read(f / "PACKET.json")
        original = meta(f / "CURRENT.blend")
        assert original["sha256"] == packet["copy"]["sha256"]
        cmd = [str(opts.blender), "-b", "--factory-startup", "--disable-autoexec", str(f / "CURRENT.blend"),
               "--python-exit-code", "11", "-P", str(Path(__file__).resolve()), "--", "native"]
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             check=True, timeout=90)
        rec, = [json.loads(line[len(PREFIX):]) for line in out.stdout.splitlines() if line.startswith(PREFIX)]
        assert meta(f / "CURRENT.blend") == original
        imgs = {view: meta(f / (view + ".png")) for view in ("front", "left", "right")}
        for view, desc in imgs.items():
            assert desc["sha256"] == packet["pictures"][view]["file"]["sha256"]
        assert meta(f / "CURRENT.npz")["sha256"] == packet["real_arrays"]["sha256"]
        assert meta(f / "REGISTRATION.json")["sha256"] == packet["registration"]["sha256"]
        evidence[role] = dict(scene=original, cold_read=rec, public_packet=meta(f / "PACKET.json"),
                              registration=meta(f / "REGISTRATION.json"), arrays=meta(f / "CURRENT.npz"),
                              photos=imgs, prior_authority=packet["approval_status"])
    a, b, c = [evidence[x]["cold_read"] for x in ROLE]
    for k in ("frame", "vertices", "triangles", "object_matrix", "triangle_order", "material_assignment",
              "material_slots", "keys"):
        assert a[k] == b[k] == c[k], k
    assert a["xyz_local"] != b["xyz_local"] == c["xyz_local"]
    assert a["lights"] == b["lights"]
    assert b["evaluated_corner_normals"] == c["evaluated_corner_normals"]
    assert b["display_colors"] == c["display_colors"] and b["display"] != c["display"]
    pics = {}
    for view in ("front", "left", "right"):
        arrays = []
        for role in ROLE:
            vv = packets[role]["pictures"][view]
            assert (vv["camera"], vv["scale"]) == (packets["archived_shape"]["pictures"][view]["camera"],
                                                    packets["archived_shape"]["pictures"][view]["scale"])
            with Image.open(evidence[role]["photos"][view]["path"]) as im:
                im.load()
                assert im.size == (1440, 1440)
                arrays.append(np.asarray(im.convert("RGB"), dtype=np.int16))
        dif = np.abs(arrays[1] - arrays[2]).max(axis=2)
        assert int(np.count_nonzero(dif)) > 0
        pics[view] = {"width": 1440, "height": 1440, "same_camera_in_all_three": True,
                      "reference_vs_other_light_RGB_pixels_changed": int(np.count_nonzero(dif)),
                      "reference_vs_other_light_peak_DN": int(dif.max())}
    with np.load(evidence["damaged"]["arrays"]["path"]) as z:
        mask = z["target"] & z["valid"]
        support = {"current_target_stations": int(mask.sum()),
                   "distinct_target_triangles": int(np.unique(z["source_ids"][mask]).size),
                   "public_hard_protection_sites": int(z["hard_protection"].sum()),
                   "target_triangle_ids_before_any_trial_sha256": hashlib.sha256(
                       np.unique(z["source_ids"][mask]).astype("<i8").tobytes()).hexdigest(),
                   "public_lines": {name: {"valid_stations": int((z[name] & z["valid"]).sum()),
                       "distinct_faces": int(np.unique(z["source_ids"][z[name] & z["valid"]]).size)}
                       for name in ("line_h", "line_v", "line_p")}}
    assert support["current_target_stations"] == 285 and support["distinct_target_triangles"] == 68
    artec_p = HERE.parent / "m6_continuous_stroke_midpoint_091_review/RESULT.json"
    artec = read(artec_p)
    assert artec["custody"]["candidate"] == "aaa07d3dc734b15d62c7b54e36535ebbd838224f"
    am = artec["native"]["model"]
    near_far = am["score_domain_visibility"]["components"]
    assert (am["face"], am["score"]["unmarked_faces"], near_far["near"]["triangles"],
            near_far["far"]["triangles"]) == (73242, 524, 243, 281)
    w1 = RUNS / "M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050/CANDIDATE_INDEPENDENT_AUDIT_002.json"
    w2 = RUNS / "M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089/scoring/INDEPENDENT_WIND_089.json"
    reg = read(w1)["ordinary_native_and_numbers"]["base"]["independent"]
    hist = read(w2)["actual_wind_lineage"]
    assert (reg["cover"], reg["total"]) == (251, 377)
    assert hist["active_current_registered_skin_in_retained_faces"] == 0
    groups = hist["actual_two_view_selection"]["current"]["control_box"]
    gg = hist["actual_two_view_selection"]["current"]["grouped"]
    assert sum(gg.values()) == 81
    result = dict(cycle="M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092",
                  scope="Input qualification only. No new production query, trial, save or model session.",
                  lee=list(ROLE), lee_public_inputs=evidence,
                  lee_mesh_evidence={"same_topology_and_pose": True, "damaged_differs_from_reference": True,
                                     "relit_identical_evaluated_positions": True,
                                     "lighting_objects_differ_on_disk": b["lights"] != c["lights"],
                                     "display_lighting_differs_on_disk": b["display"] != c["display"],
                                     "comparison_uses_artificial_eye_span_U": True,
                                     "scene_units_per_U": packets["damaged"]["study"]["scene_units_per_U"],
                                     "old_repeat_U": packets["damaged"]["repeat_u"], **support},
                  images=pics,
                  wind={"bilateral_same_draft": {"comparable": reg["cover"], "total": reg["total"],
                                                "audit": meta(w1)},
                        "cross_version_different_material_claim": {"box": groups, "current": gg,
                            "same_material_matches": 0, "total": sum(gg.values()),
                            "historical_skin_registered": hist["historical_face_material_registered"],
                            "audit": meta(w2)}},
                  artec_prior={"review": dict(path="../m6_continuous_stroke_midpoint_091_review/RESULT.json",
                                             sha256=meta(artec_p)["sha256"]),
                               "positive_selected_face": am["face"], "frozen_score_faces": am["score"]["unmarked_faces"],
                               "near": near_far["near"]["triangles"], "far": near_far["far"]["triangles"]},
                  new_scene_authority=False)
    serial = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    path = HERE / "CASEBOOK.json"
    if opts.verify:
        assert json.loads(path.read_bytes()) == result
    else:
        path.write_bytes(serial)
    print(json.dumps({"casebook": meta(path)["sha256"], "lee_mesh": result["lee_mesh_evidence"], "photos": pics}))


if __name__ == "__main__":
    if sys.argv[-2:] == ["--", "native"]:
        native()
    else:
        outer()
