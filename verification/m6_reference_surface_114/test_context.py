"""Current-context fixtures. All generated in memory, no Blender or network needed."""
import copy
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_points import evaluate
from human_eye_plugin.reference_neighbourhood import analyse_current, review_summary
from human_eye_plugin.reference_snapshot import Surface, digest, open_snapshot


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def pin(blob):
    return dict(bytes=len(blob), sha256=sha256(blob).hexdigest())


def camera(name, angle):
    c, s = math.cos(angle), math.sin(angle)
    return dict(projection="ORTHO", world_camera=[[c, 0., s, .2*s], [0., 1., 0., 0.],
              [-s, 0., c, .2*c], [0., 0., 0., 1.]], scale=.1, clip=[.01, .5],
              dof=False, name=name, shift=[0., 0.])


def mesh(deformation=0., *, curve=0., screen=False, subdivisions=56):
    # A regular open patch offset away from pixel-centre grid lines.
    axis = np.linspace(-.04, .04, subdivisions+1)
    x, y = np.meshgrid(axis+.000143, axis+.000299)
    z = .015*x + .023*y + curve*(x*x + .5*x*y) + deformation*np.exp(-(x*x+y*y)/.000038)
    world = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
    faces = []
    for i in range(subdivisions):
        for j in range(subdivisions):
            a = i*(subdivisions+1)+j
            b = a+subdivisions+1
            faces.extend(((a, a+1, b+1), (a, b+1, b)))
    if screen:
        k = len(world)
        # A disconnected foreground triangle inside the support circle.
        world = np.vstack([world, [[.006, -.003, .004], [.009, -.003, .004], [.007, .001, .004]]])
        faces.append((k, k+1, k+2))
    return dict(world=world, triangles=np.asarray(faces, dtype="<i4"),
                triangle_loops=np.arange(len(faces)*3, dtype="<i4").reshape(-1, 3),
                polygons=np.arange(len(faces), dtype="<i4"), material_slots=np.zeros(len(faces), dtype="<i4"))


def capture(arrays, *, primary=(320., 320.), profile=True, box=(144,144,496,496), source_id="a"):
    cameras = dict(front=camera("front", 0.), oblique=camera("side", .43))
    stream = BytesIO()
    np.savez(stream, **arrays)
    raw = stream.getvalue()
    views = {role: dict(world_camera=c["world_camera"], scale=c["scale"], crop=None,
                        file=pin(role.encode()), full_resolution=[640, 640]) for role, c in cameras.items()}
    src = dict(object_name="Synthetic", rendered_meshes=["Synthetic"], frame=[1, 0.],
               units_m=1., native=pin(raw), views=views, skin_material_slots=[0],
               source=pin(source_id.encode()+raw), appearance_sha256="e"*64, geometry_sha256="d"*64)
    bound = dict(schema="m4.live_registration.v1", read_only=True, execution_authority=False,
                 frame=src["frame"], object_name=src["object_name"], units_m=1., mesh_instance=1,
                 identity=dict(document_epoch="synthetic"), materials=[dict(rgba=[1, 1, 1, 1], cull=False)],
                 resolution=[640, 640], cameras=list(cameras.values()), active_camera="front",
                 source_bytes=src["source"]["bytes"], source_sha256=src["source"]["sha256"],
                 arrays={key: dict(shape=list(a.shape), dtype=a.dtype.str,
                                   sha256=sha256(a.tobytes()).hexdigest()) for key, a in arrays.items()})
    obj = Surface(arrays, src, cameras)
    def point(xy):
        i, w, depth, uv, d = obj.dual_hit(xy)
        proof = dict(barycentric=w.tolist(), triangle=i, native_hit_error_mm=0.)
        return dict(pixel=xy, triangle=i, polygon=int(arrays["polygons"][i]),
                    ordered_vertices=obj.faces[i].tolist(), material_slot=0, barycentric=w.tolist(),
                    loop_indices=arrays["triangle_loops"][i].tolist(),
                    world_m=(w @ obj.world[obj.faces[i]]).tolist(),
                    front=dict(proof, pixel=xy, depth_m=depth),
                    oblique=dict(proof, pixel=uv.tolist(), depth_m=d))
    points = [point([primary[0]+i*352/13, primary[1]]) for i in (-2,-1,0,1,2)]
    m4 = copy.deepcopy(points[2])
    m4["role"] = "primary"
    for role in ("front", "oblique"):
        m4[role].pop("native_hit_error_mm")
        m4[role].update(first_layer=True, projection_error_m=0.)
    safe = dict(read_only=True, geometry_edit_authorized=False, writes=0)
    evidence = dict(safe, schema="m4.current_surface_focus.v1", execution_authority=False,
                    status="observed", purpose="reinspect_current_only", request=dict(region_xyxy_px=list(box)),
                    current=src, point=m4, profile=dict(image_axis="x", stations=[
                        dict(pixel=p["pixel"], triangle=p["triangle"], depth_m=p["front"]["depth_m"]) for p in points]))
    live = dict(safe, selection=list(box), source=src["source"], registered_photo=views["front"]["file"],
                binding=bound, binding_sha256=digest(bound), evidence_sha256=digest(evidence))
    result = dict(safe, status="confirmed_current_point", point=points[2], binding_sha256=digest(bound),
                  historical_correspondence="unknown", repair_direction="unknown")
    if profile:
        result["profile"] = dict(status="five_current_points", stations=[
            dict(origin="primary" if i==2 else "front_station", point=p) for i, p in enumerate(points)],
            image_axis="x")
    return dict(observation=encode(evidence), live=encode(live), profile=encode(result), native=raw,
                profile_sha256=digest(result), live_sha256=digest(live), binding_sha256=digest(bound),
                region_xyxy_px=list(box))


def alter(bundle, change):
    result = json.loads(bundle["profile"])
    change(result)
    return dict(bundle, profile=encode(result), profile_sha256=digest(result))


class Context(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args = capture(mesh(-.002))

    def review(self, data):
        result = analyse_current(**data)
        self.assertFalse(result["geometry_edit_authorized"])
        self.assertEqual(result["writes"], 0)
        for key in ("target_surface", "strength_mm", "repair_boundary", "repair_direction"):
            self.assertIsNone(result[key])
        self.assertNotIn("path", json.dumps(review_summary(result)))
        self.assertNotIn("samples", json.dumps(review_summary(result)))
        return result

    def test_dent(self):
        out = self.review(self.args)
        self.assertEqual(out["stations"][2]["review_sign"], 1)
        self.assertEqual(out["context_rays"], {"front":180, "oblique":180})

    def test_bump(self):
        out = self.review(capture(mesh(.002), profile=False))
        self.assertEqual(out["stations"][0]["review_sign"], -1)
        self.assertEqual(out["measured"], 1)
        self.assertEqual(out["context_rays"], {"front":36, "oblique":36})

    def test_quadratic_unmarked(self):
        out = self.review(capture(mesh(curve=3.)))
        self.assertEqual(out["status"], "inconclusive")
        self.assertEqual(out["priority_indices"], [])

    def test_clip(self):
        out = self.review(capture(mesh(-.002), box=[144, 307, 496, 496]))
        self.assertEqual(out["status"], "unknown")
        self.assertEqual(out["stations"][2]["reason"], "insufficient_box_extent")

    def test_obstacle(self):
        out = self.review(capture(mesh(-.002, screen=True)))
        self.assertEqual(out["stations"][2]["status"], "unknown")

    def test_wrong_receipt(self):
        for k in ["profile_sha256", "binding_sha256", "live_sha256"]:
            self.assertEqual(self.review(dict(self.args, **{k:"0"*64}))["stations"], [])
        for k in ["profile", "observation", "live", "native"]:
            self.assertEqual(self.review(dict(self.args, **{k:self.args[k]+b"x"}))["stations"], [])

    def test_same_face_shift(self):
        bad = alter(self.args, lambda p: p["profile"]["stations"][0]["point"]["pixel"].__setitem__(0, 265.9))
        self.assertEqual(self.review(bad)["stations"], [])

    def test_wrong_source(self):
        for field in ("ordered_vertices","loop_indices","world_m"):
            bad = alter(self.args, lambda p: p["profile"]["stations"][4]["point"][field].reverse())
            self.assertEqual(self.review(bad)["stations"], [])

    def test_no_replacement(self):
        bad = alter(self.args, lambda p: p["profile"]["stations"].pop())
        self.assertEqual(self.review(bad)["stations"], [])

    def test_unknown(self):
        bad = alter(self.args, lambda p: p.update(status="unknown", point=None))
        self.assertEqual(self.review(bad)["reason"], "no_confirmed_primary")

    def test_independent_point(self):
        surface, points = open_snapshot(**self.args)
        for p in points:
            xyz = np.array(p["world_m"])
            self.assertAlmostEqual((.2-xyz[2]), p["front"]["depth_m"], places=12)
            self.assertAlmostEqual(320+6400*xyz[0], p["pixel"][0], places=9)
            self.assertAlmostEqual(320-6400*xyz[1], p["pixel"][1], places=9)
            self.assertEqual(surface.faces[p["triangle"]].tolist(),p["ordered_vertices"])

    def test_unobserved(self):
        bad = alter(self.args, lambda p: p.update(status="unknown", point=None))
        live = dict(json.loads(bad["live"]), binding=None, binding_sha256=None, evidence_sha256=None)
        bad.update(live=encode(live), live_sha256=digest(live), binding_sha256=None, native=None)
        self.assertEqual(self.review(bad)["reason"], "no_confirmed_primary")

    def test_scoring_uses_actual_weighted_shift(self):
        real, points = open_snapshot(**self.args)
        old = mesh()
        delta = (old["world"][:,2]-real.world[:,2])*1000
        summary = self.review(self.args)
        truth = evaluate(summary, points, delta, direction=1)
        self.assertTrue(truth["confirmed"]["primary"])
        self.assertGreater(truth["actual_mm"][2],1.92)
        clean = evaluate(summary, points, delta*0, direction=0)
        self.assertFalse(clean["confirmed"]["any"])
        self.assertTrue(clean["review"]["any"])
        self.assertFalse(evaluate(summary, points, -delta, direction=-1)["confirmed"]["primary"])

    def test_scoring_limits(self):
        test = {"stations": [dict(pixel=[0,0], triangle=2, review_sign=1)]}
        points = [dict(pixel=[0,0], triangle=2, ordered_vertices=[0,1,2], barycentric=[.25,.25,.5])]
        self.assertFalse(evaluate(test,points,[0,0,.016],direction=1)["raw"]["primary"])
        self.assertTrue(evaluate(test,points,[0,0,.020],direction=1)["raw"]["primary"])
        self.assertFalse(evaluate(test,points,[.020,0,0],direction=1)["raw"]["primary"])


if __name__ == "__main__":
    unittest.main()
