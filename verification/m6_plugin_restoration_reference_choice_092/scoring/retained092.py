"""Pin actual retained media and cross-cycle input identities before 092 cleanup."""
from argparse import ArgumentParser
import re
from pathlib import Path

from freeze092 import LOCK, ROOT, PRIVATE, exact, pin, read


def collect():
    domain = read(LOCK)
    lee = domain["lee"]
    original = {label: {"source": data["scene"], "photos": data["photos"]}
                for label, data in (("registered_current", lee["source"]), ("registered_history", lee["known_history"]),
                                    ("registered_light", lee["relit"]))}
    for row in original.values():
        for data in [row["source"], *row["photos"].values()]:
            exact(data)
    artec = domain["artec"]
    originals = {"lee_old_native_sources_and_photos": original,
                 "artec_091_editable": pin(exact(artec["real_saved_prior"])),
                 "artec_091_registered_sources": {role: pin(exact(row["source"])) for role, row in artec["material_pair"].items()}}
    media, actual_final = {}, {}
    for parent in ("consumer", "engineering", "ordinary"):
        issued = ROOT / parent
        if not issued.is_dir():
            continue
        for path in issued.rglob("*"):
            if path.suffix.lower() not in {".png", ".blend"} or not path.is_file() or "delivery" not in path.parts:
                continue
            if ".local_refine_views" in path.parts or "temp" in path.parts:
                continue
            media[str(path.relative_to(ROOT))] = pin(path)
        for text in issued.rglob("FINAL.txt"):
            links = {}
            for url in re.findall(r"\]\(([^)]+)\)", text.read_text(encoding="utf-8")):
                target = Path(url.removeprefix("/") if ":/" in url else url)
                if target.suffix.lower() in {".png", ".blend"} and target.is_file():
                    links[url] = pin(target)
            actual_final[str(text.relative_to(ROOT))] = {"answer": pin(text), "links": links}
    return {"scope": "Physical media and read-only sources retained after 092. All wire, errors and qualification remain in place.",
            "private_scoring_pin": pin(LOCK), "existing_originals": originals, "actual_originals_and_editables": media,
            "actual_final_links": actual_final}


if __name__ == "__main__":
    import json

    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=PRIVATE / "RETAINED_SOURCES.json")
    args = cli.parse_args()
    with args.output.open("x", encoding="utf-8", newline="\n") as artifact:
        json.dump(collect(), artifact, indent=2, ensure_ascii=False)
        artifact.write("\n")
    print(pin(args.output))
