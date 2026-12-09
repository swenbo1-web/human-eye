"""Small generated controls for UV support, native seams and finite occlusion."""

from types import SimpleNamespace

import numpy as np

from human_eye_plugin.local_refine_colour_footprint import check_visibility, selection


SUBJECT = ("object", "source_skin")
FRONT = SimpleNamespace(position=np.array([0., 0., 3.]), right=np.array([1., 0., 0.]), up=np.array([0., 1., 0.]),
                        back=np.array([0., 0., 1.]), size=100, world_per_pixel=.02)
OBLIQUE = SimpleNamespace(position=np.array([1.8, 0., 2.4]), right=np.array([.8, 0., -.6]), up=np.array([0., 1., 0.]),
                          back=np.array([.6, 0., .8]), size=100, world_per_pixel=.02)
CAMERAS = {"front": FRONT, "oblique": OBLIQUE}
POINTS = [[-1., -1., 0.], [1., -1., 0.], [-1., 1., 0.], [1., 1., 0.]]
UV = [[0., 0.], [1., 0.], [0., 1.]]
WHOLE_MODELED_RECT = ([0., 0.], [100., 100.])
SMALL_RECT = ([22., 60.], [41., 78.])


def state(points=POINTS, faces=((0, 1, 2),), uv=UV):
    native = np.asarray(faces, dtype=np.int32)
    return {"points": np.asarray(points, dtype=np.float32), "faces": native, "loops": np.arange(native.size).reshape(native.shape),
            "uv": np.asarray(uv, dtype=np.float32), "world": np.eye(4)}


def mesh(points, rows):
    coords = np.asarray(points, dtype=np.float64)
    triangles = np.asarray(rows, dtype=np.int32)
    bank = coords[triangles]
    return {"points": coords, "triangles": triangles, "matrix": np.eye(4),
            "lower": np.nextafter(bank.min(axis=1), -np.inf), "upper": np.nextafter(bank.max(axis=1), np.inf)}


def audit(current, cell=(2, 2), *, editable=(0,), rectangle=SMALL_RECT, **options):
    mask = np.zeros((8, 8), dtype=bool)
    mask[cell] = True
    return selection(current, mask, range(len(current["faces"])), editable, CAMERAS, "front", *rectangle, **options)


def finite_ownership():
    result = audit(state())
    assert result["complete"] and result["associated"] == 1
    assert list(result["qualified"]) == [(2, 2)]
    piece, = result["qualified"][(2, 2)]
    assert all(sum(vertex) == 1 and min(vertex) >= 0 for vertex in piece["barycentric"])
    assert min(piece["ray_barycentric"]) > 0

    # A sampler-center witness lies inside this rectangle, but its footprint
    # crosses the left edge. Its right-side area still counts as associated.
    cut = audit(state(), rectangle=([28., 61.], [39., 76.]))
    assert cut["associated"] == 1 and not cut["qualified"]
    assert cut["rejected"][(2, 2)]["reason"] == "footprint_crosses_selection_edge"
    margin = audit(state(), rectangle=([24., 61.], [40., 76.]), photo_guard=2.)
    assert margin["associated"] == 1 and not margin["qualified"]
    assert margin["rejected"][(2, 2)]["reason"] == "footprint_within_render_filter_margin"
    empty = audit(state(), (7, 7), rectangle=WHOLE_MODELED_RECT)
    assert empty["complete"] and empty["unassigned"] == 1 and not empty["rejected"]

    duplicate = state([*POINTS, *[[x + 2., y, z] for x, y, z in POINTS[:3]]], ((0, 1, 2), (4, 5, 6)), [*UV, *UV])
    shared = audit(duplicate)
    assert shared["associated"] == 1 and shared["owner_rows"][(2, 2)] == [0, 1] and not shared["qualified"]
    assert shared["rejected"][(2, 2)]["reason"] == "shared_with_unpermitted_face"

    duplicate["uv"][3:] = [.3125, .3125]
    collapsed = audit(duplicate, editable=(0, 1))
    assert collapsed["associated"] == 1 and not collapsed["qualified"]
    assert collapsed["rejected"][(2, 2)]["reason"] == "degenerate_or_boundary_only_uv_overlap"


def visibility_scope():
    current = state()
    selected = audit(current)["qualified"]
    record = {SUBJECT: mesh(current["points"], current["faces"])}
    other = ("object", "foreground")
    record[other] = mesh([[-.95, -.2, .25], [-.85, -.2, .25], [-.9, -.1, .25]], [(0, 1, 2)])
    outside = check_visibility({"meshes": record}, SUBJECT, selected, CAMERAS, 1e-6)
    assert outside["complete"] and outside["clear"] == {(2, 2)}, outside

    # The small foreground plate hits a corner of the actual footprint, well
    # away from its only representative ray. Moving it behind restores proof.
    plate = [[-.49, -.49, .25], [-.47, -.49, .25], [-.49, -.47, .25]]
    record[other] = mesh(plate, [(0, 1, 2)])
    blocked = check_visibility({"meshes": record}, SUBJECT, selected, CAMERAS, 1e-6)
    assert blocked["complete"] and not blocked["clear"], blocked
    assert blocked["rejected"][(2, 2)]["reason"] == "foreground_inside_texel_footprint"
    record[other] = mesh([[x, y, -z] for x, y, z in plate], [(0, 1, 2)])
    behind = check_visibility({"meshes": record}, SUBJECT, selected, CAMERAS, 1e-6)
    assert behind["complete"] and behind["clear"] == {(2, 2)}, behind
    incomplete = check_visibility({"meshes": record, "issues": ["unobserved"]}, SUBJECT, selected, CAMERAS, 1e-6)
    assert not incomplete["complete"] and not incomplete["clear"]


def genuine_seam():
    current = state(faces=((0, 1, 2), (1, 3, 2)), uv=[*UV, [1., 0.], [1., 1.], [0., 1.]])
    row = audit(current, (3, 4), editable=(0, 1), rectangle=WHOLE_MODELED_RECT)
    assert len(row["qualified"][(3, 4)]) == 2
    selected = row["qualified"]
    record = {SUBJECT: mesh(current["points"], current["faces"])}
    proof = check_visibility({"meshes": record}, SUBJECT, selected, CAMERAS, 1e-6)
    assert proof["complete"] and proof["clear"] == {(3, 4)}, proof


if __name__ == "__main__":
    finite_ownership()
    visibility_scope()
    genuine_seam()
    print("099 closed texel support, shared-use, border, seam and foreground controls passed")
