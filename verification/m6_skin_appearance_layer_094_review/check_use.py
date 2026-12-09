"""Re-read engineering controls, actual formal calls and the post-cleanup images."""
import json
from pathlib import Path

from PIL import Image

from review import HERE, RUN, checked, formal_rpc, read


def scan_controls():
    expected = {
        "texture": ("base_colour", 5), "normals": ("corner_normals", 5),
        "light": ("lighting", 5), "geometry": ("geometry", 5),
        "healthy": ("no_measured_difference", 5),
        "foreground": ("unknown", 0), "wrong_layer": ("unknown", 1),
    }
    output = {}
    for name, (layer, pairs) in expected.items():
        group = "b_primary_002" if name == "texture" else "b_guards_001"
        path = RUN / "engineering" / group / name / "ACTUAL_READ_SELECTION.json"
        receipt = read(path)
        value = receipt["value"]
        assert value["classification"] == layer and value["coverage"] == {"paired": pairs, "attempted": 5}
        output[name] = dict(file=str(path.relative_to(RUN)), rpc=receipt["rpc_id"],
                            classification=layer, coverage=value["coverage"])
    return output


def scan_formal():
    folder = RUN / "consumer/formal_001"
    audited = read(folder / "AUDITED.json")["shots"]
    assert len(audited) == 2
    result = {}
    for i, (shot, expect) in enumerate(zip(audited, ("base_colour", "corner_normals")), 1):
        slot = f"s{i:02d}"
        raw, wire = formal_rpc(slot)
        assert raw["classification"] == expect and raw["coverage"]["paired"] == 5
        counts = read(folder / slot / "FORMAL_STOCK_AND_CLOCKS.json")
        assert counts["formal_outer_sent"] == counts["formal_outer_returned"] == len(shot["calls"]) == 2
        assert not shot["preview_requests"] and not list((folder / slot / "delivery").glob("*.blend"))
        terminal = checked(shot["terminal_answer"]).read_text(encoding="utf-8")
        pics = []
        for row in shot["openable_links_verified"]:
            assert row["literal_path"] in terminal
            path = checked(row["actual_disclosed_file"])
            with Image.open(path) as pic:
                pic.load()
                pics.append(dict(sha256=row["actual_disclosed_file"]["sha256"], size=pic.size))
        assert len(pics) == 2 and all(shot["native_scene_scope"].values())
        result[slot] = dict(wire=wire, classification=expect, coverage=raw["coverage"],
                            published_layers=raw["layers"], actual_calls=len(shot["calls"]),
                            previews=0, delivered_blends=0, terminal_links_verified=pics)
    assert result["s02"]["published_layers"]["corner_normals"]["measured_selected_corners"] == 105
    return result


def reopened():
    rows = read(RUN / "cleanup_094_receipts/CLEANUP_RESULT.json")
    counts = dict(current_png_decoded=0, current_blend_hashes=0, shared_blend_hashes=0)
    for row in rows["reopened"] + rows["shared_read_only"]:
        path = checked(dict(row["receipt"], path=row["path"]))
        if path.suffix.lower() == ".png":
            with Image.open(path) as pic:
                pic.load()
            counts["current_png_decoded"] += 1
        elif path.suffix.lower() == ".blend":
            counts["current_blend_hashes" if path.is_relative_to(RUN) else "shared_blend_hashes"] += 1
    assert list(counts.values()) == [130, 11, 3]
    return counts


if __name__ == "__main__":
    result = dict(controls=scan_controls(), formal=scan_formal(), cleanup_retained=reopened())
    (HERE / "ORDINARY.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
