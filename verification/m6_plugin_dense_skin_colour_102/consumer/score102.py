"""Reuse 101 transport joins. Decode the literal links independently of any equivalent model blocks."""
import argparse
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageChops
from app102 import ROOT, CONSUMER, PLAN, checked, read, put, pin, need
import score101


def receipt(slot):
    return CONSUMER/"m001"/slot/"NATURAL_102_SCORE.json"


def score(idx, plan):
    def record(filename, obj):
        path=receipt(plan["slots"][idx])
        need(filename.parent == path.parent, "Audit scope")
        return put(path,obj)
    with patch.multiple(score101, ROOT=ROOT, CONSUMER=CONSUMER, PLAN=PLAN, put=record):
        score101.audit(idx)


def links(slot,plan):
    path = receipt(slot)
    x = read(path)
    expense = read(path.parent/"COSTS.json")
    tests = []
    for s in x["exact_user_links"]:
        raw = s.get("actual_disclosed_file")
        data = {"literal":s["literal_path"], "file":raw, "opened":False}
        tests.append(data)
        if not raw:
            continue
        actual = checked(raw)
        need(actual.resolve().is_relative_to(ROOT) and actual.is_file(), "Unexpected file")
        if actual.suffix.lower()==".png":
            with Image.open(actual) as im:
                im.load()
                need(im.format=="PNG","Not a PNG")
                data.update(size=list(im.size),matches={})
                for name,source in zip(("front","oblique"),plan["manifest"]["photos"],strict=True):
                    with Image.open(checked(source)) as src:
                        diff=ImageChops.difference(src.convert("RGB"),im.convert("RGB")) if im.size==src.size else None
                        data["matches"][name] = dict(png_bytes=raw["sha256"]==source["sha256"],
                            exact_rgb=diff is not None and diff.getbbox() is None,
                            absolute_range=diff.getextrema() if diff else None)
        elif actual.suffix.lower()==".blend":
            with actual.open("rb") as f:
                data["header_hex"]=f.read(16).hex()
        data["opened"] = True
    originals = {k:[key for key in ("front","oblique") if any(
        item.get("matches",{}).get(key,{}).get(k) for item in tests)] for k in ("png_bytes","exact_rgb")}
    return dict(slot=slot,score=pin(path),terminal=x["final_reply"],user_links=tests,
                opened=sum(t["opened"] for t in tests),originals=originals,usage=x["account_usage"],
                geometry=x["native_proofs_at_exit"],business=x["associated_scoped_scene_business"],
                delivered=x["actual_editable_files"],released=expense["released_port"],
                final_ns=x["first_final_since_prompt_ns"],end_ns=x["turn_end_since_prompt_ns"],wall_ns=x["wall_ns"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("job",choices=["1","2","links"])
    job=cli.parse_args().job
    plan=read(PLAN)
    if job=="links":
        cells=[links(s,plan) for s in plan["slots"][:2]]
        print(put(CONSUMER/"ACTUAL_LINKS.json",dict(cells=cells,
            usage_total=dict(sum((Counter(c["usage"]) for c in cells),Counter())))))
    else:
        score(int(job)-1,plan)
