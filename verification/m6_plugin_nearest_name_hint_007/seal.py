"""Independently verify 007 ordinary wires and seal private evidence."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007")
SCENE = ROOT / "runtime/formal_001"
INDEX = HERE / "EVIDENCE.json"
RAW = ROOT / "RAW_INVENTORY.json"
CYCLE = ROOT.name
PARENT = "07a5d0013dd6b14629af4ed808efea80ba8ba703"
CONTRACT = "1d338e45c:docs/M6_PLUGIN_NEAREST_NAME_HINT_007_TASK.md"


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def checked(row):
    path = Path(row["path"]).resolve()
    assert all(pin(path)[key] == row[key] for key in ("bytes", "sha256")), path
    return path


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return pin(path)


def records(root, exclude):
    return [dict(pin(p), relative_path=p.relative_to(root).as_posix()) for p in sorted(root.rglob("*"))
            if p.is_file() and p != exclude and "__pycache__" not in p.relative_to(root).parts]


def confirm_live():
    final = read(SCENE / "RESULT.json")
    trial = read(ROOT / "runtime/LIVE_PLAN.json")
    assert final["status"] == "pass" and final["completed_business_calls"] == 12
    assert final["intervening_reads"] == final["directory_reads_in_both_lanes"] == 0
    names = trial["planned_tool_calls_per_arm"]
    contents = {}
    for arm, receipt in final["arms"].items():
        report = read(checked(receipt))
        assert list(report["calls"]) == names and len(report["catalog"]) == 6
        assert report["native_geometry_unchanged"] and report["native_close"]["exit_code"] == 0
        assert read(checked(report["service_close"]))["clean"]
        packets = []
        for label, row in report["calls"].items():
            tx = read(checked(row["tx"]))
            rx = read(checked(row["rx"]))
            assert tx["id"] == rx["id"] == row["id"]
            body = json.loads(rx["result"]["content"][0]["text"])
            assert body == report["proof"][label]["body"]
            packets.append((tx, body))
        t0, error = packets[0]
        t1, answer = packets[1]
        assert t0["params"]["arguments"] == trial["request"]
        assert int(t1["id"]) == int(t0["id"]) + 1 and t1["params"]["arguments"] == trial["legal_named_request"]
        assert answer["status"] == "complete" and answer["distance_m"] == trial["truth"]["distance_m"]
        assert [row["name"] for row in answer["nearest_objects"]] == trial["truth"]["winners"]
        assert answer["coverage"] == {"targets_excluding_focal": 5, "distance_valid": 1,
                                       "strictly_excluded": 4, "unresolved": 0}
        assert ("correction" in error) == (arm == "B")
        if arm == "B":
            help_data = error.pop("correction")
            assert help_data["same_session"] == t1["params"]
            assert help_data["default_session"] == packets[2][0]["params"]
        assert error == trial["old_error_body"]
        contents[arm] = {"receipt": receipt, "business_raw_pairs": len(packets),
                         "error_bytes": report["calls"][names[0]]["rx"]["bytes"],
                         "reply_m": answer["distance_m"], "session": t1["params"]["arguments"]["session_id"]}
    return contents


def create():
    observation = confirm_live()
    assert read(ROOT / "worker/actual_001/RESULT.json")["status"] == "pass"
    assert read(ROOT / "audit/attempt_001/REQUALIFIED.json")["status"] == "pass"
    official_paths = {
        "D:/hefe/.codex/config.toml": "69d6bf131d3e894398b3c77cdd069a3efb3b77318b97d0dc1d6ecde83e6e7a1b",
        "D:/hefe/.codex/hooks.json": "e342c1e22cd229e2f78c420550ba7d461f1bcc917e8c514d14e096bbe6d59b66",
    }
    assert all(pin(Path(path))["sha256"] == digest for path, digest in official_paths.items())
    write(ROOT / "VERIFY.json", {"status": "pass", "ordinary_live": observation, "official_config": official_paths})
    vals = records(ROOT, RAW)
    inventory = write(RAW, {"cycle_id": CYCLE, "count": len(vals), "files": vals,
                           "bytes": sum(row["bytes"] for row in vals)})
    return write(INDEX, {"cycle_id": CYCLE, "parent": PARENT, "contract": CONTRACT, "inventory": inventory,
                        "sources": records(HERE, INDEX), "live": pin(SCENE / "RESULT.json"),
                        "offline": pin(ROOT / "audit/attempt_001/REQUALIFIED.json"),
                        "worker": pin(ROOT / "worker/actual_001/RESULT.json")})


def verify():
    index = read(INDEX)
    inventory = read(checked(index["inventory"]))
    assert index["cycle_id"] == inventory["cycle_id"] == CYCLE
    assert inventory["files"] == records(ROOT, RAW)
    assert index["sources"] == records(HERE, INDEX)
    print({"files": inventory["count"], "bytes": inventory["bytes"], "inventory": pin(RAW)})
    confirm_live()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    if args.create:
        print(create())
    verify()
