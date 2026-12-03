"""Reconcile the actual 047 direction replies, Blender snapshots and input window."""

from hashlib import sha1, sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_explicit_strength_044_review"))
from review044 import check_pin, digest, git, packets, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047")
SEAL = "a29f2d9c2cb6c1a040600a76862b71f3e77c9f71"
CANDIDATE = "ddad16a285f65f2af081fd311d04ee3e56d3ffa4"
STOCK = "cd05c01ebf05628861e4f1c78097bf121c51d232"
FOLDER = "verification/m6_plugin_refine_user_direction_readback_047"


def provenance():
    evidence = json.loads(git("show", f"{SEAL}:{FOLDER}/EVIDENCE.json"))
    assert git("rev-parse", SEAL + "^").decode().strip() == evidence["parent"]
    assert git("rev-parse", evidence["contract"]).decode().strip() == "65590a57e2dabc0973537605e2779907da8f400c"
    for pin in evidence["source_files"]:
        assert check_pin(pin).read_bytes() == git("show", f"{SEAL}:{FOLDER}/{pin['relative']}")
    index_path = check_pin(evidence["inventory"])
    index = read(index_path)
    files = set()
    for pin in index["files"]:
        path = check_pin(pin).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path == (ROOT / pin["relative"]).resolve() and path not in files
        files.add(path)
    assert all(check_pin(pin).resolve() in files for pin in evidence["primary_evidence"].values())
    assert len(files) == index["entries"] == 1377 and sum(pin["bytes"] for pin in index["files"]) == index["file_bytes"]
    assert digest(index_path) == "bfc808aaf912163a9c3d1cd19c02a1c6b0f67c12b85ad493f0e5200b477792dd"
    record = read(ROOT / "candidate/PRODUCT.json")
    identity = record["product"]["identity"]
    tree = {}
    for row in git("ls-tree", "-rz", CANDIDATE).split(b"\0"):
        if row:
            header, filename = row.split(b"\t", 1)
            tree[filename.decode()] = header.split()[-1].decode()
    with tarfile.open(check_pin(record["archive"])) as archive:
        for entry in identity["source_files"]:
            filename = entry["path"]
            content = archive.extractfile(filename).read()
            assert content == (ROOT / "candidate/src" / filename).read_bytes() and sha256(content).hexdigest() == entry["sha256"]
            assert sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest() == tree[filename]
    assert record["commit"] == record["product"]["commit"] == CANDIDATE
    return {"files": len(files), "bytes": index["file_bytes"], "sha256": digest(index_path),
            "identity_source_files": len(identity["source_files"]), "source": identity["source_sha256"]}


def wire(leaf):
    tx = packets(leaf / "production/TX.jsonl")
    rx = packets(leaf / "production/RX.jsonl")
    assert [row["id"] for row in tx] == [row["id"] for row in rx]
    rows = {request["id"]: (request, reply) for request, reply in zip(tx, rx, strict=True)}
    assert len(rows) == len(tx)
    return rows


def actual(leaf, stream, filename):
    capture = read(leaf / filename)
    clock = check_pin(capture["clock"])
    assert clock.parent == leaf / "production"
    request, reply = stream[int(clock.name.split("_")[0])]
    assert request["method"] == "tools/call" and request["params"]["arguments"] == capture["args"]
    assert request["params"]["name"] == capture["tool"]
    assert json.loads(reply["result"]["content"][0]["text"]) == capture["body"]
    return capture["body"], read(clock)


def native_and_close(leaf):
    initial = read(leaf / "READBACK_BEFORE.json")
    for path in sorted(leaf.glob("READBACK_*.json")):
        later = read(path)
        with np.load(check_pin(initial["arrays"])) as a, np.load(check_pin(later["arrays"])) as b:
            assert set(a.files) == set(b.files) == {"world", "local", "triangles", "matrix"}
            assert a["world"].shape == (28318, 3) and a["triangles"].shape == (51048, 3)
            assert all(np.array_equal(a[k], b[k]) for k in a.files)
        assert later["probe"] == initial["probe"] and not later["probe"]["keys"] and not later["delivery_files"]
        if later["scope"]:
            assert later["scope"]["ordinary_attempts"] == 0 and later["scope"]["preview_ref"] is None
    assert not list((leaf / "delivery").glob("*.blend"))
    owner = read(leaf / "OWNER_EXIT.json")
    close = read(leaf / "production/CLOSED.json")
    assert not owner["released_port"]["rows"] and not owner["released_port"]["any_listener"] and owner["process_reaped"]
    assert owner["exit_code"] == close["exit_code"] == 0 and close["reader_closed"] and not close["forced"]
    assert owner["source_unchanged"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
    return owner["released_port"]["observed_ns"]


def human_window(leaf, rows):
    ready = read(leaf / "READY_FOR_USER.json")
    assert digest(leaf / "READY_FOR_USER.json") == "c8c6e3794bf0e220d11d44e4ae02ddd713c66881939a58870dd0236924cfa5fa"
    assert ready["native_sidebar"]["visible_sidebar"] and ready["native_sidebar"]["panel_registered"]
    initial, _ = actual(leaf, rows, "ORDINARY_READY_FOR_SELECTION.json")
    assert initial == ready["ordinary_ready"] and initial["binding"] == ready["native_sidebar"]["scope"]
    assert initial["ui"]["first_draw_ns"] <= initial["read_at_ns"] and initial["binding"]["source_triangle"] == 50570
    assert initial["state"] == "undecided" and initial["event"] is None
    assert ready["window"]["pid"] == read(leaf / "ADMISSION.json")["owner_pid"]
    deadline = ready["accept_until_ns"]
    timings = []
    paths = sorted(leaf.glob("READ_USER_POLL_*.json"))
    for index, path in enumerate(paths, start=1):
        assert path.name == f"READ_USER_POLL_{index:03}.json"
        body, clock = actual(leaf, rows, path.name)
        assert body["state"] == "undecided" and body["binding"] == initial["binding"]
        assert body["event"] is None and body["operation"] is None and body["direction"] is None
        assert body["read_only"] and not body["writes"] and not body["execution_authority"]
        assert clock["start_ns"] <= body["read_at_ns"] <= clock["received_ns"]
        timings.append((clock["start_ns"], clock["received_ns"]))
    assert all(later[0] > earlier[1] for earlier, later in zip(timings[:-1], timings[1:], strict=True))
    before_deadline = sum(received <= deadline for _, received in timings)
    assert len(timings) == 192 and before_deadline == 191 and timings[-1][0] > deadline
    decision = read(leaf / "RESULT.json")
    assert decision["selected"] is None and not decision["human_action_verified"] and decision["ordinary_interactions"] == 0
    confirmed = read(ROOT / "coordination/READINESS_CALLBACK.json")
    assert confirmed["only_ready_notice"] and confirmed["generation"] == leaf.name
    return {"waiting_reads": len(timings), "received_by_deadline": before_deadline,
            "last_received_after_deadline_s": (timings[-1][1]-deadline) / 1e9,
            "total_round_trip_s": sum(end-start for start, end in timings) / 1e9,
            "ready_read_to_cutoff_s": (deadline-initial["read_at_ns"]) / 1e9,
            "native_selection_events_observed": 0, "human_choice": None}


def controls():
    empty = ROOT / "bench/no_choice_001"
    stream = wire(empty)
    for tag in ("DIRECTION_UNDECIDED", "DIRECTION_SUBTLE", "DIRECTION_LIGHT", "IGNORE_CLIENT_DIRECTION_METADATA",
                "DIRECTION_AFTER_044_REPLAYS"):
        body, _ = actual(empty, stream, tag + ".json")
        assert body["state"] == "undecided" and body["event"] is None
    for tag in ("DENY_044_S02", "DENY_044_S05"):
        body, _ = actual(empty, stream, tag + ".json")
        assert body["error"] == "local_refine_direction_demo_read_only" and not body["host_mutation_started"]
    simulated = ROOT / "bench/protocol_001"
    stream = wire(simulated)
    outward = [actual(simulated, stream, f"REUSE_FIXTURE_{level}.json")[0] for level in ("SUBTLE", "LIGHT")]
    assert [body["requested_strength"] for body in outward] == ["subtle", "light"]
    assert outward[0]["event"] == outward[1]["event"] and outward[0]["binding"] == outward[1]["binding"]
    assert all(body["event"]["source"] == "synthetic_host_control" and body["direction"] == "surface_outward" for body in outward)
    for tag, outcome in {"OLD_SCOPE": "undecided", "OLD_DRAFT": "undecided", "OUTSIDE_ALLOWED_LEVEL": "undecided",
                         "FRESH_SCOPE_NEEDS_CHOICE": "undecided", "READ_DURING_FOREIGN_FRAME": "invalidated",
                         "READ_AFTER_FRAME_RESTORE": "invalidated", "READ_OBSERVE_ONLY": "observe_only", "READ_REVOKED": "revoked"}.items():
        body, _ = actual(simulated, stream, tag + ".json")
        assert body["state"] == outcome and body["direction"] is None
    wrong, _ = actual(simulated, stream, "BIND_WRONG_ACTUAL_FACE.json")
    assert "source_face_mismatch" in str(wrong)
    other, _ = actual(simulated, stream, "OTHER_SESSION.json")
    assert other["error"] == "local_refine_invalid_direction_readback_request"
    return {"no_choice_reads": 5, "historical_readonly_refusals": 2,
            "reuse_source": "synthetic_host_control", "reuse_strengths": ["subtle", "light"]}


def main():
    archive = provenance()
    human = ROOT / "bench/human_003"
    closed = {}
    for name in ("stock_001", "no_choice_001", "protocol_001", "human_003"):
        leaf = ROOT / "bench" / name
        admission = read(leaf / "ADMISSION.json")
        assert admission["source"]["commit"] == (STOCK if name == "stock_001" else CANDIDATE)
        rows = wire(leaf)
        identity = rows[1][1]["result"]["_meta"]["human_eye"]
        assert identity["source_sha256"] == admission["source"]["identity"]["source_sha256"]
        if name != "stock_001":
            assert identity["source_sha256"] == archive["source"]
        closed[name] = (native_and_close(leaf)-admission["began_ns"])/1e9
    for earlier in ("human_001", "human_002"):
        assert read(ROOT / "bench" / earlier / "RESULT.json")["status"] == "fail"
        assert not (ROOT / "bench" / earlier / "READY_FOR_USER.json").exists()
    result = {"implementation": SEAL, "candidate": CANDIDATE, "archive": archive,
              "human_window": human_window(human, wire(human)), "ordinary_controls": controls(),
              "owned_lifecycle_s": closed, "unchanged": {"vertices": 28318, "triangles": 51048, "strokes": 0, "saved": 0},
              "decision": "readonly_path_verified_no_user_event", "resume": "once_only_after_user_is_available"}
    (HERE / "RESULTS.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
