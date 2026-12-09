"""Pin openable 093 artifacts and earlier sources before a scoped dry cleanup."""
from argparse import ArgumentParser
import re
from pathlib import Path

from freeze093 import LOCK, PRIVATE, ROOT, assert_that, exact, pin, read, save


def referenced_final(text):
    linked = {}
    for url in re.findall(r"\]\(([^)]+)\)", text.read_text(encoding="utf-8")):
        path = Path(url.removeprefix("/") if ":/" in url else url)
        if path.suffix.lower() in (".png", ".blend") and path.is_file():
            linked[url] = pin(path)
    return {"answer": pin(text), "links": linked}


def collect():
    scoring = read(LOCK)
    chen = scoring["lee"]
    earlier_lee = {name: {"blend": row["scene"], "photos": row["photos"]}
                   for name, row in ((key, chen[key]) for key in ("source", "known_history", "relit"))}
    pair = read(exact(scoring["inherited_pinned_receipts"]["scoring/LEE_ACTUAL_ARMS_092.json"]))
    certified_lee = {key: {"saved": arm["media"]["actual_file"], "images": arm["media"]["actual_four_originals"]}
                     for key, arm in (("A", pair["A"]), ("B", pair["B"]))}
    artec = scoring["artec"]
    earlier = {"lee_old_native_sources_and_photos": earlier_lee, "lee_actual_092_arms": certified_lee,
               "artec_verified_prior_save": artec["real_saved_prior"],
               "artec_pinned_inputs": {k: row["source"] for k, row in artec["material_pair"].items()}}
    items = {}
    actual = {}
    for folder in ("engineering", "consumer", "ordinary"):
        parent = ROOT / folder
        if not parent.is_dir():
            continue
        for f in parent.rglob("*"):
            if not f.is_file():
                continue
            where = f.relative_to(ROOT).parts
            if f.name == "FINAL.txt":
                actual[f.relative_to(ROOT).as_posix()] = referenced_final(f)
            elif f.suffix.lower() in (".blend", ".png") and "delivery" in where:
                if not any(part in where for part in (".local_refine_views", "temp")):
                    assert_that(f.resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)), "Artifact escapes batch")
                    items[f.relative_to(ROOT).as_posix()] = pin(f)
            elif f.suffix.lower() == ".png" and "work" in where and "formal_001" in where:
                assert_that(f.resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)), "Model image escapes batch")
                items[f.relative_to(ROOT).as_posix()] = pin(f)
    return {"scope": "093 issued files and original immutable source links; all before/after inputs and wire are kept",
            "oracle": pin(LOCK), "current_native_and_optical_artifacts": items,
            "shared_readonly_artifacts": earlier, "actual_model_user_links": actual}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=PRIVATE / "RETAINED_SOURCES.json")
    args = cli.parse_args()
    save(args.output, collect())
    print(pin(args.output))
