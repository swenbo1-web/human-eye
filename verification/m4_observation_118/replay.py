"""Read only the pinned current observations in the 117 archive. No host or model."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys
import time

LOCK = "5737d76b9213898de2c44beccd6449a6df202773d9ccfab77c48d54e1b8ec7b6"


def need(v, message):
    if not v:
        raise ValueError(message)


def records(root):
    def read(file, pin):
        need(file == Path(pin["path"]) and file.resolve(strict=True) == file and
             file.is_relative_to(root), "wrong_file")
        raw = file.read_bytes()
        need(len(raw) == pin["bytes"] and sha256(raw).hexdigest() == pin["sha256"], "wrong_hash")
        return json.loads(raw)

    raw = (root/"LOCKED.json").read_bytes()
    need(sha256(raw).hexdigest() == LOCK, "different_archive")
    methods = json.loads(raw)["methods"]
    need(len(methods) == 80, "wrong_count")
    for k, pin in enumerate(methods, 1):
        folder = root/"windows"/("Q%03d" % k)
        done = read(folder.with_suffix(".done"), pin)
        pins = {Path(p["path"]): p for p in done["files"]}
        need(done["code"] == 0 and len(pins) == len(done["files"]), "wrong_close")
        work = folder/"cold"/"workspace"

        def get(name):
            path = work/(name+".json")
            return read(path, pins[path])

        yield work, get, pins


def reproduce(work, get, pins, independent):
    from human_eye_plugin.assisted_focus import menu_for, GRID_POLICY
    from human_eye_plugin.observation_session import _capture
    from human_eye_plugin.prepared_review import _Selection, _contextual_summary, _layout
    from human_eye_plugin.reference_snapshot import digest, open_snapshot
    from human_eye_plugin.registered_strip import _read
    from human_eye_plugin._observation_line import verify_trace

    reviewed = get("REVIEWED")
    intent, summary = get("INTENT"), get("BRIEF")["summary"]
    actual = get("m4_actual/OBSERVATION")
    live, seal = get("m4_actual/LIVE"), get("m4_actual/SEAL")
    get("m4_actual/OWNER_STDOUT")
    profile = get("PROFILE")
    need(reviewed["observation_sha256"] == pins[work/"m4_actual"/"OBSERVATION.json"]["sha256"] and
         reviewed["intent_sha256"] == pins[work/"INTENT.json"]["sha256"] and
         intent["choice"] == reviewed["choice"] == actual["work"]["selection"]["choice"] and
         reviewed["calls"] == summary["calls"], "wrong_review")
    prior = _contextual_summary(intent, actual, summary)
    need(digest(prior) == reviewed["summary_sha256"], "different_first_answer")

    # Recreate only the input to the receipt validator. No simulated owner or live call.
    class Readback:
        confirm = _Selection.confirm
    old = Readback()
    old.root, old.record, old.identity = work, intent, reviewed["intent_sha256"]
    old.region, old.pin = actual["request"]["region_xyxy_px"], seal["method"]
    old.pick = live["selection_receipt"]
    old.menu = menu_for("", intent["photo_sha256"], old.region, policy=GRID_POLICY)
    need(_layout(old.menu) == intent["layout_sha256"], "different_layout")
    old.menu["menu_id"] = old.pick["menu_id"]
    audit, snapshot, array = _capture(old, profile, live["host_port"], True)
    facts = audit["facts"]
    need(prior["focus"] == facts["focus"], "different_choice")
    result = dict(outcome=facts["focus"]["outcome"], verified=facts["verified_stations"],
                  observation_sha256=reviewed["observation_sha256"])
    if not snapshot:
        return result
    need(Path(array["path"]).resolve(strict=True).is_relative_to(work.parents[3]), "external_source")
    started = time.perf_counter()
    surface, points = open_snapshot(**snapshot, native=_read(array, 8_000_000))
    proof = verify_trace(surface, actual, deadline=started+3)
    spent = time.perf_counter()-started
    result.update(proof=proof, seconds=spent, front_faces=len(actual["profile"]["front_path"]))
    if independent:
        from independent import audit
        other = audit(surface.mesh, surface.source["views"], surface.cameras, actual)
        need(proof["intervals"] == other["intervals"], "interval_disagreement")
        result["independent"] = other
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--installed", type=Path)
    p.add_argument("--independent", action="store_true")
    args = p.parse_args()
    project = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(args.installed or project), str(project), str(Path(__file__).resolve().parent)]
    import human_eye_plugin
    need(Path(human_eye_plugin.__file__).resolve().parents[1] == (args.installed or project).resolve(),
         "wrong_import")
    results = {}
    for work, get, pins in records(args.archive.resolve(strict=True)):
        key = work.parents[1].name
        try:
            results[key] = reproduce(work, get, pins, args.independent)
        except Exception as exc:
            print("receipt failed", key, file=sys.stderr)
            raise exc
    proofs = [v for v in results.values() if "proof" in v]
    summary = dict(archive_sha256=LOCK, count=len(results), outcomes=Counter(r["outcome"] for r in results.values()),
                   independent=args.independent, stations=sum(r["verified"] for r in results.values()),
                   paths=Counter(r["proof"]["status"] for r in proofs),
                   intervals=Counter(v for r in proofs for v in r["proof"]["intervals"]),
                   front_faces=sum(r["front_faces"] for r in proofs),
                   seconds_median=statistics.median(r["seconds"] for r in proofs),
                   seconds_max=max(r["seconds"] for r in proofs))
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(dict(summary=summary, cases=results), f, indent=2, allow_nan=False)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
