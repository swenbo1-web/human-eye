"""Independently verify the blind preflight fixture from native reopened triangles."""
from decimal import Decimal, ROUND_HALF_EVEN
from fractions import Fraction

from freeze import RAW, file_pin, read, save, verify


def triangle(row):
    if row["triangles"] != [[0, 1, 2]] or not row["visible"]:
        raise ValueError("expected one visible native triangle per object")
    points = tuple(tuple(Fraction.from_float(float(value)) for value in p) for p in row["vertices_world"])
    if len(points) != 3 or len({p[2] for p in points}) != 1:
        raise ValueError("parallel triangle proof does not apply")
    return tuple(sorted(p[:2] for p in points)), points[0][2]


def verify_fixture():
    folder = RAW / "fixture"
    receipt = read(folder / "FREEZE.json")
    for key in ("asset", "public_spec", "native_readback", "driver_truth", "independent_reopen"):
        verify(receipt[key])
    public = read(receipt["public_spec"]["path"])
    native = read(receipt["native_readback"]["path"])
    truth = read(receipt["driver_truth"]["path"])
    if not receipt["source_immutable_after_reopen"] or public["focal"] != truth["focal"]:
        raise ValueError("fixture source or focal identity not bound")
    if native["scale"] != 1.0 or native["frame"] != public["scene_frame"]:
        raise ValueError("unexpected Blender scale or frame")
    meshes = {name: triangle(data) for name, data in native["objects"].items()}
    xy, focal_z = meshes.pop(public["focal"])
    v = tuple(x - y for x, y in zip(xy[1], xy[0]))
    w = tuple(x - y for x, y in zip(xy[2], xy[0]))
    if v[0] * w[1] == v[1] * w[0]:
        raise ValueError("plane fixture is degenerate")
    if any(footprint != xy for footprint, _ in meshes.values()):
        raise ValueError("parallel gap alone does not attain distance")
    distances = {name: abs(z - focal_z) for name, (_, z) in meshes.items()}
    best = min(distances.values())
    nearest = [name for name, gap in distances.items() if gap == best]
    if nearest != truth["nearest_all"] or len(nearest) != 1 or best != Fraction(truth["distance_fraction_m"]):
        raise ValueError("independent exact nearest answer disagrees")
    if best * best != Fraction(truth["distance_squared_m"]) or best <= 0:
        raise ValueError("unexpected exact squared distance")
    mm = Decimal(best.numerator * 1000) / Decimal(best.denominator)
    if mm.quantize(Decimal("0.001"), rounding=ROUND_HALF_EVEN) != Decimal(truth["rounded_mm"]):
        raise ValueError("independent requested unit/quantization disagrees")
    if any(name in public["prompt"] for name in meshes):
        raise ValueError("preflight prompt leaks an answer candidate")
    return save(RAW / "FIXTURE_CHECK.json", {
        "status": "pass", "fixture_freeze": file_pin(folder / "FREEZE.json"),
        "logic": "On all native visible triangles, the identical projection footprint gives exact lower bound and attained upper bound from vertical gap; independently checked unique nearest and model units.",
        "tested_meshes_including_target": len(meshes) + 1, "public_prompt_contains_only_focal_identity": True,
        "answer_material_in_this_receipt": False,
    })


if __name__ == "__main__":
    print(verify_fixture())

