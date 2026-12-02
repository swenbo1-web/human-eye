"""Freeze the reviewed 032 foreground panels and independently inspect their actual front rays."""
from __future__ import annotations

import argparse
from hashlib import file_digest
from heapq import heappop, heappush
import json
from pathlib import Path
import subprocess

import numpy as np


HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-POINT-VISIBILITY-033")
OLD = ROOT.with_name("M6-PLUGIN-REFINE-CENTER-TRANSITION-032")
OUT = ROOT / "fixtures_001"
REVIEW = "ecfdb26d1"
CASES = ("face", "richie")
DEVELOPMENT = {"face": 7310, "richie": 19021}
FOREGROUND = "QA · 033 fixed foreground"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    file = Path(path).resolve(strict=True)
    with file.open("rb") as stream:
        sha = file_digest(stream, "sha256").hexdigest()
    return {"path": str(file), "bytes": file.stat().st_size, "sha256": sha}


def checked(value):
    found = pin(value["path"])
    require(all(value[key] == found[key] for key in ("sha256", "bytes")), "Archived source pin changed")
    return Path(found["path"])


def write(file, data):
    with Path(file).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def review_case(name):
    blob = f"{REVIEW}:verification/m6_center_transition_032_review/{name}_readback.json"
    result = subprocess.run(["git", "show", blob], cwd=WORKTREE, check=True, stdout=subprocess.PIPE)
    return {"git_object": blob, **json.loads(result.stdout)}


def read_arrays(value):
    with np.load(checked(value), allow_pickle=False) as archive:
        return {name: archive[name] for name in ("local", "world", "matrix", "triangles", "loops", "polygons")}


def unit(value):
    direction = np.asarray(value, dtype=float)
    return direction / np.linalg.norm(direction)


def project(value, ray):
    difference = np.asarray(value)
    return difference - (difference @ ray)[..., None] * ray


def frame(ray):
    u = unit(np.cross(np.eye(3)[np.argmin(abs(ray))], ray))
    return u, np.cross(ray, u)


def samples(points, faces, polys, index):
    incident = np.flatnonzero((faces == index).any(axis=1))
    rows = []
    for face in incident:
        ids = faces[face]
        bary = [.02, .02, .02]
        bary[ids.tolist().index(index)] = .96
        tri = points[ids]
        rows.append({"triangle": int(face), "polygon": int(polys[face]), "native_vertices": ids.tolist(),
                     "barycentric": bary, "world": (.94 * points[index] + .06 * tri.mean(axis=0)).tolist(),
                     "triangle_normal": np.cross(tri[1] - tri[0], tri[2] - tri[0]).tolist()})
    return rows


def data_for(name):
    source_path = OLD / "intake" / (name + ".json")
    intake = read(source_path)
    p = OLD / "engineering" / "candidate_002" / name / "LIVE_CENTER_TRANSITION_032.json"
    spec = read(p)["local_refine"]
    declaration = read(checked(intake["source"]))
    registration = read(checked(declaration["registration"]))
    require(registration == spec["registration"] and intake["center_permission"] == spec["center_permission"],
            "Current fixture would change approved permission, source or rays")
    raw_path = OLD / "scoring" / (name+"_candidate_visual") / "preview" / "REQUEST.json"
    raw = read(raw_path)
    states = {key: read_arrays(row) for key, row in raw["assets030"].items()}
    tri = states["accepted"]["triangles"]
    require(tri[registration["source_triangle"]].tolist() == registration["source_vertices"]
            and all(np.array_equal(mesh[k], states["accepted"][k])
                    for mesh in states.values() for k in ("matrix", "triangles", "loops", "polygons")),
            "Three saved 032 states do not preserve one topology and pose")
    registration_pin = declaration["registration"]
    evidence = {"source_intake": pin(source_path), "published_032_host_config": pin(p),
                "native_scenes_and_arrays": pin(raw_path), "all_states": raw["assets030"],
                "prior_input_asset": declaration["asset"], "prior_native_delivery": raw["delivery"],
                "registration": registration_pin, "approved_reference": spec["measurement"]["reference"],
                "center_optics": intake.get("regional_visual"),
                "previous_independent_probe": review_case(name)["git_object"]}
    return registration, spec["center_permission"], states, review_case(name), evidence


def anchor(world, registration):
    return np.asarray(registration["barycentric"]) @ world[registration["source_vertices"]]


def geodesic(world, native_faces, registration):
    vertices = registration["source_vertices"]
    allowed = set(registration["transition_vertices"])
    orig_edges = np.unique(np.sort(native_faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    graph = {}
    for first, second in orig_edges:
        if first in allowed and second in allowed:
            length = float(np.linalg.norm(world[first]-world[second]))
            graph.setdefault(int(first), []).append((int(second), length))
            graph.setdefault(int(second), []).append((int(first), length))
    base = anchor(world, registration)
    best = {index: float(np.linalg.norm(world[index]-base)) for index in vertices}
    work = []
    for index, length in best.items():
        heappush(work,(length, index))
    while work:
        length, index = heappop(work)
        if best[index] != length:
            continue
        for other, segment in graph.get(index, ()):
            walk = length + segment
            if walk < best.get(other, np.inf):
                best[other] = walk
                heappush(work, (walk, other))
    return best


def panel(point, radius, ray, scale, shift=0):
    u, v = frame(ray)
    center = np.asarray(point) - .004 / scale * ray + shift * u
    return {"name": FOREGROUND, "center_world": center.tolist(), "half_width_world": float(radius),
            "half_width_mm": float(radius * scale * 1000),
            "corners_world": [(center + radius * (i*u + j*v)).tolist() for i, j in ((-1,-1), (1,-1), (1,1), (-1,1))],
            "depth_rule": "4 mm toward viewer along registered ray; frozen for both arms and all states",
            "u_world": u.tolist(), "v_world": v.tolist()}


def analytic_intersects(point, box):
    if box is None:
        return False
    relative = np.asarray(point) - box["center_world"]
    uv = [relative @ axis for axis in (box["u_world"], box["v_world"])]
    return bool(max(abs(component) for component in uv) <= box["half_width_world"])


def expectations(reg, states, row):
    box = row["panel"]
    target_id = row["target_vertex"]
    result = {}
    for label, mesh in states.items():
        world, faces, polys = mesh["world"], mesh["triangles"], mesh["polygons"]
        central = anchor(world, reg)
        target = central if target_id is None else world[target_id]
        surrounding = reg["source_vertices"] if target_id is None else [target_id]
        spots = [sample for index in surrounding for sample in samples(world, faces, polys, index)]
        result[label] = {"target_point_world": target.tolist(),
                         "barycentric_center_world": central.tolist(),
                         "target_projection_covered": analytic_intersects(target, box),
                         "center_projection_covered": analytic_intersects(central, box),
                         "covered_incident_near_samples": [s["triangle"] for s in spots if analytic_intersects(s["world"], box)],
                         "incident_near_sample_total": len(spots)}
    return result


def freeze_family(name):
    reg, permit, states, review, source = data_for(name)
    ray = unit(reg["visibility_ray"]["direction_world"])
    scale = reg["units_m"]
    trial = states["preview"]
    world, faces, polys = (trial[tag] for tag in ("world", "triangles", "polygons"))
    development = DEVELOPMENT[name]
    central = anchor(world, reg)
    original_rule = {item["label"]: item for item in review["findings"]}
    shapes = {}

    def row(tag, index, box, note, extra=None):
        record = {"family": name, "variant": tag, "object": reg["object_name"],
                  "target_vertex": index, "panel": box, "rules": note, "holdout": extra,
                  "registered_center": {"triangle": reg["source_triangle"], "polygon": reg["source_polygon"],
                     "native_vertices": reg["source_vertices"], "barycentric": reg["barycentric"]},
                  "ray": reg["visibility_ray"], "units_m": scale}
        record["analytic_projection_expected"] = expectations(reg, states, record)
        return record

    def around(point, targets):
        return [sample for i in targets for sample in samples(world, faces, polys, i)]

    def radius(point, targets, wide=False):
        magnitudes = [np.linalg.norm(project(np.asarray(row["world"])-point, ray)) for row in around(point, targets)]
        require(min(magnitudes) > 0, "Witness projection has no positive separation")
        return float(1.4*max(magnitudes) if wide else min(magnitudes)/3.)

    shapes["open"] = row("open", development, None, "Scene unchanged; exact vertex and source barycentric center")
    for tag, where, target_ids, readback, broad in (
        ("point_only", world[development], [development], "point_only", False),
        ("wide", world[development], [development], "wider_point_control", True),
        ("center_only", central, reg["source_vertices"], "center_only", False)):
        width = radius(where, target_ids, broad)
        old_value = original_rule[readback]["occluder_width_mm"]
        require(abs(width*2*scale*1000-old_value) < 1e-9, f"Review {name} {tag} width was not reproduced")
        shapes[tag] = row(tag, None if tag=="center_only" else development, panel(where, width, ray, scale),
                          "Exact archived 032 point and incidence radius. No change after enrollment.")
        shapes[tag]["prior_native_observation"] = original_rule[readback]

    near_triangle = original_rule["point_only"]["point_witness"]["source_triangle"]
    near_at, = [sample for sample in around(world[development], [development]) if sample["triangle"] == near_triangle]
    near_at = np.asarray(near_at["world"])
    others = [np.asarray(samp["world"]) for samp in around(world[development], [development])
              if samp["triangle"] != near_triangle]
    others += [world[development], central]
    near_radius = min(np.linalg.norm(project(point-near_at, ray)) for point in others)/4
    require(near_radius>0, "The fixed stock neighboring sample is not separated from exact ray")
    shapes["nearby_only"] = row("nearby_only", development, panel(near_at, near_radius, ray, scale),
                                "Center on independently recorded 032 source-face witness; one quarter of nearest distinct projected witness separation.")
    shapes["nearby_only"]["covered_neighbor_triangle"] = near_triangle
    if name == "face":
        source_world, selected_world = states["source"]["world"], states["accepted"]["world"]
        dist = geodesic(source_world, faces, reg)
        ids = set(permit["vertices"])-{development, *reg["source_vertices"]}
        moved = set(np.flatnonzero((states["preview"]["local"] != states["accepted"]["local"]).any(axis=1)))
        choices = [(d, index) for index, d in dist.items() if index in ids & moved and d < reg["max_radius_m"]]
        far, holdout = max(choices, key=lambda item:(item[0], -item[1]))
        point = world[holdout]
        half_width = radius(point, [holdout])
        require(np.linalg.norm(project(point-central, ray)) > 4*half_width, "Frozen holdout shares center ray")
        selection = {"rule": "Greatest original-native geodesic distance inside permitted 8.5 mm 032 trial, limited to actually moved retained 032 Face points. Exclude known development index and the registered center corners; tie by lowest native ID.",
                     "vertex": holdout, "distance_from_original_center_geodesic_mm": float(far*scale*1000),
                     "accepted_point_world": selected_world[holdout].tolist(),
                     "tested_shape": "Two positions of the same square on one recorded edge: u offset 0.75 and 1.25 times its half width."}
        for label, factor in (("boundary_covered", .75), ("boundary_clear", 1.25)):
            shapes[label] = row(label, holdout, panel(point, half_width, ray, scale, shift=factor*half_width),
                                "The 0.25 half-width clearance is fixed on either side of the same filmed native ray.", selection)
    for label, shape in shapes.items():
        expect = shape["analytic_projection_expected"]
        each = list(expect.values())
        if label in ("point_only", "wide", "boundary_covered"):
            require(all(a["target_projection_covered"] and not a["center_projection_covered"] for a in each),
                    f"{name} {label} cannot isolate the registered target vertex")
        elif label=="center_only":
            require(all(a["center_projection_covered"] for a in each), "Exact center fixture has unplanned state drift")
        else:
            require(all(not a["target_projection_covered"] and not a["center_projection_covered"] for a in each),
                    f"{name} {label} does not provide the fixed clear target")
        if label=="nearby_only":
            require(all(near_triangle in a["covered_incident_near_samples"] for a in each),
                    "Nearby-only screen misses its fixed witness")
    return {"cases": shapes, "source": source}


def freeze(out=OUT):
    deck = {name: freeze_family(name) for name in CASES}
    out.mkdir(parents=True, exist_ok=False)
    write(out/"FROZEN.json", {"baseline_review": REVIEW, "families": deck,
          "status": "registered_before_candidate", "processes_required_for_visibility": "Independent Blender ray_cast on actual meshes in each state; analytic projection below concerns only the frozen panel. Shared native edge and vertex candidates are topology- and depth-checked.",
          "writes_into_source_assets": 0})


def plan(file=OUT/"FROZEN.json"):
    data = read(file)
    return {case: block["cases"] for case, block in data["families"].items()}


def decode(output, prefix="RAYS_033="):
    """Decode the one exact receipt from BASE.gui_qa text or its preserved wire row."""
    if isinstance(output, dict):
        output = output["response"]["result"]["result"]
    matches = [line[len(prefix):] for line in output.splitlines() if line.startswith(prefix)]
    require(len(matches) == 1, "Native foreground receipt is missing or duplicated")
    return json.loads(matches[0])


def witness_status(sample, subject, epsilon_mm=.002):
    """Separate real first-layer ownership from near-layer and source ambiguity."""
    gap = sample.get("front_gap_mm")
    if gap is None:
        return "unknown_no_first_hit"
    if gap > epsilon_mm:
        if sample["owner"] == subject:
            return "unknown_same_object_foreground"
        return "unknown_foreign_foreground"
    if (sample["owner"] == subject and sample["polygon"] in sample["expected_native_polygons"]
            and sample["position_mismatch_mm"] <= epsilon_mm and sample["normal_toward_viewer"] > .25):
        return "visible_native_position"
    return "unknown_owner_face_or_depth_unresolved"


def _preamble(row):
    return "import bpy,json,numpy as np\nfrom mathutils import Vector\nfixture="+repr(row)+"\n"


def setup_code(row):
    """Run before any binding. Read-only witnesses use the same retained panel."""
    return _preamble(row) + """
scene=bpy.context.scene
panel=fixture["panel"]
name="QA · 033 fixed foreground"
assert scene.objects.get(name) is None
if panel is not None:
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(panel["corners_world"], [], [(0,1,2,3)])
    mesh.update()
    blocker=bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(blocker)
    bpy.context.view_layer.update()
print("FIXTURE_033="+json.dumps({"variant":fixture["variant"], "foreground":name if panel else None,
      "vertices_world":panel["corners_world"] if panel else [], "created_before_binding":True},ensure_ascii=False))
"""


def witness_code(row):
    """Blender-native independent first rays, using current evaluated vertices and topology."""
    return _preamble(row) + """
target=bpy.context.scene.objects[fixture["object"]]
scene=bpy.context.scene
deps=bpy.context.evaluated_depsgraph_get()
evaluated=target.evaluated_get(deps)
mesh=evaluated.data
mesh.calc_loop_triangles()
scale=fixture["units_m"]*1000
ray=np.asarray(fixture["ray"]["direction_world"],dtype=float)
ray/=np.linalg.norm(ray)
reach=float(fixture["ray"]["max_distance_world"])
m=np.asarray(evaluated.matrix_world,dtype=float)
local=np.empty((len(mesh.vertices),3),dtype=np.float32)
mesh.vertices.foreach_get("co",local.ravel())
world=local@m[:3,:3].T+m[:3,3]
faces=np.empty((len(mesh.loop_triangles),3),dtype=np.int32)
mesh.loop_triangles.foreach_get("vertices",faces.ravel())
polygons=np.empty((len(mesh.loop_triangles),),dtype=np.int32)
mesh.loop_triangles.foreach_get("polygon_index",polygons)
anchor=fixture["registered_center"]
assert faces[anchor["triangle"]].tolist()==anchor["native_vertices"]
assert int(polygons[anchor["triangle"]])==anchor["polygon"]
center=np.asarray(anchor["barycentric"])@world[anchor["native_vertices"]]
panel=fixture["panel"]
if panel is not None:
    blocker=scene.objects.get(panel["name"])
    assert blocker is not None
    vertices_blocker=np.array([tuple(blocker.matrix_world@v.co) for v in blocker.data.vertices])
    assert np.linalg.norm(vertices_blocker-np.asarray(panel["corners_world"]),axis=1).max()*scale <= .001
else:
    assert scene.objects.get("QA · 033 fixed foreground") is None
def first(point, own_polygons):
    origin=point-reach*ray
    hit, location,normal,polygon,owner,_=scene.ray_cast(deps,Vector(origin),Vector(ray),distance=reach+.002/scale)
    delta=(point-np.asarray(location,dtype=float))*scale if hit else None
    return {"point_world":point.tolist(), "owner":owner.original.name if hit else None,
        "polygon":int(polygon) if hit else None, "expected_native_polygons":own_polygons,
        "front_gap_mm":float(delta@ray) if hit else None, "position_mismatch_mm":float(np.linalg.norm(delta)) if hit else None,
        "normal_toward_viewer":float(np.asarray(normal,dtype=float)@-ray) if hit else None,
        "location_world":list(location) if hit else None}
def near(index):
    out=[]
    for face in np.flatnonzero(np.any(faces==index,axis=1)):
        tri=world[faces[face]]
        p=.94*world[index]+.06*tri.mean(axis=0)
        normal=np.cross(tri[1]-tri[0],tri[2]-tri[0])
        normal_toward=float(normal@-ray/np.linalg.norm(normal))
        if normal_toward<=.25:
            continue
        out.append({"triangle":int(face),"vertex":int(index),"ray":first(p,[int(polygons[face])])})
    return out
index=fixture["target_vertex"]
center_hit=first(center,[anchor["polygon"]])
surround=anchor["native_vertices"] if index is None else [index]
target_hit=(center_hit if index is None else first(world[index],sorted(set(int(x) for x in polygons[np.any(faces==index,axis=1)]))))
foreground=np.asarray(panel["corners_world"]).tolist() if panel else None
witnessed=[row for i in surround for row in near(i)]
print("RAYS_033="+json.dumps({"family":fixture["family"],"variant":fixture["variant"],"foreground_expected":foreground,
    "target":target_hit,"center":center_hit,"nearby_facing_incidence":witnessed,
    "units_m":fixture["units_m"],"vertex_count":len(world),"rays":1+int(index is not None)+len(witnessed)},
    ensure_ascii=False,allow_nan=False))
"""


def historical_inputs():
    """Find the exact 032 emitted two-state snapshots. Do not activate either in a live session."""
    sources = {}
    for case in CASES:
        leaf = OLD/"engineering/candidate_002"/case
        stage = read(leaf/"STAGE.json")
        photo_path = leaf/"COMPLETE.json"
        publication = read(photo_path)
        v = publication["body"]
        worker = v["work"]["worker"]
        identity = worker["snapshot_sha256"]
        private_root = (leaf/"delivery/.local_refine_views").resolve(strict=True)
        candidates = [path for path in private_root.rglob("render_snapshot.blend")
                      if pin(path)["sha256"] == identity and (path.parent/"RENDER_PROCESS.json").is_file()
                      and read(path.parent/"RENDER_PROCESS.json")["pid"] == worker["pid"]]
        require(len(candidates)==1, "032 actual current photo has no unique source snapshot")
        trial = candidates[0]
        accepted = trial.parent.parent/"before/render_snapshot.blend"
        selected = stage["source_medium"]
        draft = stage["preview"]
        require(private_root in accepted.parents and accepted.is_file() and accepted != trial
                and v["base_geometry_sha256"] == selected["evaluated_geometry_sha256"]
                and v["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"]
                and v["preview_ref"] == draft["preview_ref"], "032 actual historical scope does not match its two artifacts")
        roster = read(leaf/"LIVE_CENTER_TRANSITION_032.json")["local_refine"]
        sources[case] = {"accepted": pin(accepted), "trial": pin(trial),
            "historical_transition": {"selected_preview_ref": selected["preview_ref"],
                                      "preview_ref": draft["preview_ref"],
                                      "evaluated_geometry_sha256": draft["evaluated_geometry_sha256"]},
            "selected_geometry_sha256": v["base_geometry_sha256"],
            "approved_center_permission": roster["center_permission"],
            "accepted_object_name": roster["registration"]["object_name"],
            "registered_camera_sha256": v["camera_registration_sha256"],
            "has_registered_native_center": roster["registration"]["source_triangle"],
            "appearance_sha256": v["render_appearance_sha256"], "previous_ordinary_publication": pin(photo_path),
            "purpose_033": "Clone the two read-only snapshots, apply the already frozen panel to each clone before any query, and rebind the genuine file hashes. Never open either as editable draft."}
    return {"status": "pinned_previous_ordinary_two_state", "cases": sources, "new_blender_processes": 0}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=OUT)
    cli.add_argument("--historical-only", action="store_true")
    args = cli.parse_args()
    if args.historical_only:
        write(args.output.resolve()/"HISTORICAL_INPUTS.json", historical_inputs())
    else:
        freeze(args.output.resolve())
