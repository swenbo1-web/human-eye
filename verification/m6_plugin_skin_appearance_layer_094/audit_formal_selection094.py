"""Independently explain the natural texture slot's actual selection from saved wire and native fixture."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094").resolve()


def load(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size, "sha256": file_digest(stream, "sha256").hexdigest()}


def replay():
    formal = ROOT / "consumer/formal_001/s01/FORMAL_STOCK_AND_CLOCKS.json"
    measurement, = [row for row in load(formal)["formal_requests"] if row["status"] == "appearance_assessed"]
    in_path, out_path = (Path(measurement[name]).resolve(strict=True) for name in ("request_path", "response_path"))
    assert all(path.is_relative_to(ROOT / "consumer/formal_001/s01") for path in (in_path, out_path))
    with in_path.open("rb") as stream:
        wire = [json.loads(line) for line in stream]
    request, = [row for row in wire if row.get("method") == "tools/call"
                and "box" in row["params"]["arguments"]]
    args = request["params"]["arguments"]
    with out_path.open("rb") as stream:
        response, = [json.loads(line)["result"] for line in stream if json.loads(line).get("id") == request["id"]]
    actual = json.loads(response["content"][0]["text"])
    assert actual["selection"]["picture_ref"] == args["picture_ref"]
    assert actual["selection"]["box"] == args["box"]
    release = ROOT / "fixture/release_004"
    public = release / "PUBLIC.json"
    scene = load(public)["cases"]["texture"]
    view, = [role for role, row in scene["views"].items()
             if row["file"]["sha256"] == actual["selection"]["photo_sha256"]]
    stable, expected = Path(scene["native"]["path"]), release / "private/EXPECTED_PIXELS.json"
    assert pin(stable) == scene["native"]
    texels = load(expected)["damage"]
    owners = sorted({face for texel in texels for face in texel["conservative_source_faces"]})
    assert set(owners) <= set(scene["writable_faces"])
    with np.load(stable, allow_pickle=False) as n:
        xyz = n["points"][n["faces"][owners]] @ n["world"][:3, :3].T + n["world"][:3, 3]
    camera = scene["views"][view]
    world = np.asarray(camera["world_camera"])
    basis = world[:3, :3]
    width = camera["full_resolution"][0]
    local = (xyz - world[:3, 3]) @ basis
    visible = (local[:, :, :2] * (width / camera["scale"])) * [1, -1] + width / 2
    low = np.array([args["box"]["x1"], args["box"]["y1"]])
    high = np.array([args["box"]["x2"], args["box"]["y2"]])
    inside = ((visible > low + 1e-6) & (visible < high - 1e-6)).all(axis=(1, 2))
    wholly = set(np.asarray(owners)[inside].tolist())
    assert len(texels) == 197 and actual["layers"]["base_colour"]["proposed_texels"] == 0 and not wholly
    return {
        "actual_request": args, "actual_classification": actual["classification"], "actual_reason": actual["reason"],
        "actual_layers": actual["layers"], "actual_two_view_probes": actual["coverage"],
        "proposed_owner_triangles_entirely_inside_actual_box": sorted(wholly),
        "independent_projected_owners": [{"face": face, "inside_whole": bool(valid), "pixel": xy.tolist()}
                                        for face, valid, xy in zip(owners, inside, visible, strict=True)],
        "sources": [pin(path) for path in (formal, in_path, out_path, public, stable, expected)],
        "conclusion": "All frozen changed-texture owners cross the actual user-selected boundary. "
                      "The working permit admits them in the engineering box, while this submitted tighter box "
                      "leaves no whole owner. No product or model call was made for this replay.",
    }


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    path = args.out.resolve()
    assert path.parent == ROOT / "consumer" and not path.exists()
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(replay(), stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(pin(path))
