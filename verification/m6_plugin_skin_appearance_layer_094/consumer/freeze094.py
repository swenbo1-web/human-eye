"""Pin the genuine pictures, candidate instance and unmodified natural prompt."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from app094 import CONSUMER, HERE, PROMPT, ROOT, SLOTS, SOURCE, need, owned, pin, prior, put, read, real_receipt


FIXTURE = ROOT / "fixture/release_004/PUBLIC.json"
FIXTURE_SHA = "26f438e89bc1243b78d7f727916e92c53d3f263565e9b4d8cf38488e074d326f"


def sources():
    need(sha256(FIXTURE.read_bytes()).hexdigest() == FIXTURE_SHA, "The frozen fixture source changed")
    return read(FIXTURE)["cases"]


def freeze_inputs(destination):
    entries = sources()
    lock = {"phase": "before_actual_model", "planning_source_sha256": SOURCE, "fixture": pin(FIXTURE),
            "prompt_file": pin(HERE / "PROMPT.txt"), "prompt": PROMPT, "calls": 18, "seconds": 480,
            "slots": {}, "rule": "s01 texture; s02 normals unless native qualification cannot distinguish it"}
    for slot, allowed in SLOTS.items():
        lock["slots"][slot] = {}
        for name in sorted(allowed):
            fixture = entries[name]
            photos = {view: fixture["views"][view]["file"] for view in ("front", "oblique")}
            for photo in photos.values():
                prior.png(photo)
            lock["slots"][slot][name] = {"asset": fixture["blend"], "photos": photos}
    print(put(destination, lock), flush=True)


def lane(inputs, slot, run, receipt_paths, revert_receipt=None):
    frozen = read(owned(inputs))
    record = read(owned(run, ROOT / "engineering"))
    case_key = record["case"]
    positive = slot == "s01"
    need(case_key in frozen["slots"][slot] and frozen["prompt"] == PROMPT and
         frozen["fixture"] == pin(FIXTURE) and frozen["planning_source_sha256"] == SOURCE,
         "The actual ordinary input does not belong to the prospectively frozen App set")
    lane = frozen["slots"][slot][case_key]
    closure = record["owned_close"]
    need(record["asset"] == lane["asset"] and record["source_unchanged"] and
         closure["process_reaped"] and not closure["released_port"]["any_listener"],
         "The pinned ordinary native owner did not finish with this exact file")
    receipts = {name: pin(owned(path, ROOT / "engineering")) for name, path in receipt_paths.items()}
    need(all(real_receipt(receipts[key])[0]["op"] == "assess_skin_appearance" for key in ("gallery", "assessment")),
         "App discovery selections need actual ordinary assessment proof")
    for key in ("gallery", "assessment"):
        need(not real_receipt(receipts[key])[1], "The ordinary App requires actual successful reads, including safe unknowns")
    if positive:
        need("native_preview" in receipts and revert_receipt is not None, "App positive requires an actual successful trial and revert")
        receipts["native_revert"] = pin(owned(revert_receipt, ROOT / "engineering"))
    return {**lane, **receipts, "slot": slot, "case_key": case_key, "positive": positive, "native_receipt": pin(run),
            "product": record["product"], "configuration": record["actual_config"],
            "object_name": sources()[case_key]["object_name"]}


def main():
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="operation", required=True)
    freeze = sub.add_parser("inputs")
    freeze.add_argument("--out", required=True, type=Path)
    configure = sub.add_parser("lane")
    configure.add_argument("--out", required=True, type=Path)
    configure.add_argument("--inputs", required=True, type=Path)
    configure.add_argument("--add-to", type=Path)
    configure.add_argument("--slot", choices=tuple(SLOTS), required=True)
    configure.add_argument("--native", required=True, type=Path)
    configure.add_argument("--gallery", required=True, type=Path)
    configure.add_argument("--assessment", required=True, type=Path)
    configure.add_argument("--preview", type=Path)
    configure.add_argument("--revert", type=Path)
    args = cli.parse_args()
    need(args.out.resolve().is_relative_to(CONSUMER.resolve()), "The App freeze directory escapes 094")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.operation == "inputs":
        freeze_inputs(args.out)
        return
    options = {"gallery": args.gallery, "assessment": args.assessment, "native_preview": args.preview}
    candidate = lane(args.inputs, args.slot, args.native, {k: v for k, v in options.items() if v}, args.revert)
    previous = read(owned(args.add_to))["lanes"] if args.add_to else {}
    need(args.slot not in previous, "The prior actual lane cannot be replaced")
    print(put(args.out, {"planning_source_sha256": SOURCE, "prompt": PROMPT, "inputs": pin(args.inputs),
                        "lanes": {**previous, args.slot: candidate}}), flush=True)


if __name__ == "__main__":
    main()
