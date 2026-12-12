"""Independent audit of 101 trial photos and editable files, with original 100 render code."""
from argparse import ArgumentParser
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "m6_plugin_colour_surround_reference_100/fixture"
sys.dont_write_bytecode = True
sys.path.insert(0, str(OLD))
import readback100 as cold
import formal100 as app
import compare100 as arithmetic
from freeze100 import exact, pin, read, rgb, save, ROOT as PREV
from score100 import region

A = "b45bb8b8ab0ad7b665eecfc89ff6aa8fcbf71e2a"
B = "144c8cc57dbdebe6d6ad38fcdd9634f6c7308291"
ROOT = PREV.with_name("M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101")
FIX = ROOT / "fixture"
PUBLIC = PREV / "fixture/release_001/PUBLIC.json"
assert pin(PUBLIC)["sha256"] == "c9433ac647a0ef1b2560b7105f8ec83a941124bdb50a44c3171ce10b8c9b80d4"
FIX.mkdir(exist_ok=True)


def public_read(path):
    # Input hashes, object, poses and studio are the pre-101 registrations.
    return read(PUBLIC if path == FIX / "release_001/PUBLIC.json" else path)


def run(leaf, label, score_only=False):
    slot = (ROOT / leaf).resolve(strict=True)
    folder = (FIX / label).resolve()
    assert folder.parent == FIX
    cold.read = app.read = public_read
    cold.ROOT = app.ROOT = ROOT
    if slot.is_relative_to(ROOT / "engineering"):
        prepared = cold.ordinary(slot)
    else:
        assert slot.is_relative_to(ROOT / "consumer")
        prepared = app.capture(slot)
    if not score_only:
        cold.execute(slot, folder, prepared)
    if not (folder / "SOURCES.json").exists():
        save(folder / "SOURCES.json", {"ordinary": prepared["ordinary_result"],
             "readback_code": [pin(OLD / (name + "100.py")) for name in
                               ("cold", "formal", "readback", "freeze", "score", "compare", "run")],
             "registration": pin(PUBLIC), "wire": prepared.get("raw_records")})
    cold.assess(slot, folder, prepared)


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("leaf", help="engineering/.../texture or consumer/... relative to the 101 run")
    cli.add_argument("label", help="unique folder name inside 101 fixture")
    cli.add_argument("--score-only", action="store_true")
    args = cli.parse_args()
    run(args.leaf, args.label, args.score_only)
