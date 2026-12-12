"""Independent read-only review of the one proposed cleanup. Never deletes a file."""
import argparse
import hashlib
from collections import Counter
from functools import lru_cache
from pathlib import Path
import json
import stat

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108")
PRODUCTS={"product_A":"377e361f6f53bdee4d2bacd7945c8c2c16d6537c","product_B":"01625f1de9a6de906ded286d7b07932587d0a3d2","product_B2":"1bc47c9ff32b50c346ec16a099baf489c2baed0d"}


@lru_cache(None)
def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def inspect(path,sha):
    assert digest(path)==sha
    data=json.loads(path.read_bytes())
    assert ROOT==Path(data["root"])==ROOT.resolve(strict=True)
    assert not data["before"]["untraversed_reparse_points"]
    keep={ROOT/x["relative"] for x in data["keep_and_reopen"]}
    remove={ROOT/x["file"]["relative"] for x in data["actions"]}
    assert len(remove)==len(data["actions"]) and not remove.intersection(keep)
    bytes_by_reason=Counter()
    for line in data["actions"]:
        pin=line["file"]
        item=ROOT/pin["relative"]
        assert item.resolve(strict=True)==item and item.is_relative_to(ROOT)
        for entry in [item,*item.parents]:
            if entry==ROOT:
                break
            assert not entry.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        p=item.relative_to(ROOT).parts
        assert p[0] in ("engineering","gui_support",*PRODUCTS)
        assert p[:2] not in (("engineering","b_new_001"),("engineering","b_visibility_001"))
        assert item.stat().st_size==pin["bytes"] and digest(item)==pin["sha256"]
        how=line["basis"]
        via=line["recovery"]
        if how=="byte_identical_to_retained_source":
            old=Path(via["path"]).resolve(strict=True)
            assert old not in remove and digest(old)==pin["sha256"]==via["sha256"]
            assert item.suffix.lower() in (".blend",".png",".npz")
        elif how in ("git_reproducible_archive","git_reproducible_expansion"):
            assert p[0] in PRODUCTS and via["commit"]==PRODUCTS[p[0]]
            assert (p[1]=="src" if how.endswith("expansion") else p[1:]==("source.tar",))
            assert digest(ROOT/via["manifest"]["relative"])==via["manifest"]["sha256"]
        elif how=="python_bytecode":
            assert item.suffix==".pyc" and item.parent.name=="__pycache__"
        elif how=="owned_blender_quit_or_autosave":
            assert item.name=="quit.blend" and item.parent.parent==ROOT/via and p[0] in ("engineering","consumer")
        else:
            raise AssertionError(line)
        bytes_by_reason[how]+=pin["bytes"]
    assert all((ROOT/t).exists() and (ROOT/t) not in remove for t in
               ("START.json","B_LOCK.json","TEST_LOCK.json","intake/Compare.html",
                "intake/OPENABLE.json","fixture/SCORING_LOCK.json","REPAIR.json",
                "engineering/A_REPLAY.json","estimates/lee.json","estimates/unseen.json",
                "intake/INDEPENDENT_INVERSE.json","intake/RESULTS.json"))
    for name in ["INTERRUPTION_108.json","INTERRUPTION_VISIBILITY_108.json"]:
        record=json.loads((ROOT/"engineering"/name).read_bytes())
        for entry in record["all_files"]:
            path=Path(entry["path"])
            assert path in keep and path not in remove and digest(path)==entry["sha256"]
    portal=json.loads((ROOT/"intake/OPENABLE.json").read_bytes())
    for row in portal["cases"]:
        for p in row["retained"]:
            f=Path(p["path"])
            assert f in keep and digest(f)==p["sha256"]
    print(json.dumps(dict(plan=sha,before=data["before"],remove_count=len(remove),
                          remove_bytes=sum(bytes_by_reason.values()),by_basis=bytes_by_reason)))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("sha256")
    parser.add_argument("--plan",default="PLAN_001.json")
    args=parser.parse_args()
    home=ROOT/"cleanup_108_receipts"
    path=home/args.plan
    assert path.parent==home and path.name.startswith("PLAN_") and path.suffix==".json"
    inspect(path,args.sha256)
