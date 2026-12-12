"""Verify publication identities on disk. Replay publication and editing only on fresh copies."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from types import ModuleType

from physical import ROOT, HERE, collect, checked, digest, read

PRODUCT = "44c9035ea0961526dd1de1f2012d684bcf97afce"


def inspect(folder, product, slot, seen):
    path, (gallery, assess, _, review, _, saved) = collect(slot)
    setup, = read(path/"OWNED_INPUT.json")["cases"].values()
    files = {}
    for owner in [gallery, assess["surround_reference"], review]:
        for row in owner["originals_delivery"]["files"]:
            photo = checked(row)
            assert photo.resolve()==photo and photo.is_relative_to(path/"delivery")
            stat = photo.stat()
            assert stat.st_nlink==1 and (stat.st_dev,stat.st_ino) not in seen
            seen.add((stat.st_dev,stat.st_ino))
            sidecar = photo.with_suffix(".json")
            assert sidecar.stat().st_nlink==1
            assert read(sidecar)==[photo.parent.name,row["role"],row["sha256"],
                                   [stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns]]
            assert row["role"] not in files
            files[row["role"]]=photo
    assert len(files)==12
    for v in ("front","oblique"):
        src = Path(setup["photos"][v]["path"])
        assert not files[v].samefile(src) and files[v].read_bytes()==src.read_bytes()
        assert files[v].read_bytes()!=files[v+"_source"].read_bytes()
    assert saved["user_delivery"]["status"]=="complete"
    assert saved["user_delivery"]["links"]==dict(
        registered_front=files["front"].as_posix(),registered_oblique=files["oblique"].as_posix(),
        repaired_front=files["front_preview"].as_posix(),repaired_oblique=files["target_angle_preview"].as_posix(),
        editable_blend=Path(saved["path"]).as_posix())
    # Never open a retained file in write mode. Both publications start with the same bytes.
    folder.mkdir()
    spec = gallery["originals_delivery"]["files"][0]
    original = folder/"original.png"
    original.write_bytes(files["front"].read_bytes())
    first, second = [sha256((slot+v).encode()).hexdigest() for v in ("a","b")]
    def issue(key):
        return product.publish(folder,key,spec,original.read_bytes())
    a, b = [Path(issue(k)["path"]) for k in (first,second)]
    assert issue(first)["publication"]=="reused"
    assert len({p.stat().st_ino for p in [a,b,original]})==3 and a.stat().st_nlink==1
    altered = files["front_before"].read_bytes()
    a.write_bytes(altered)
    try:
        issue(first)
    except ValueError as exc:
        assert str(exc)=="local_refine_colour_publication_unverified"
    else:
        raise AssertionError("Edited file accepted or replaced")
    assert a.read_bytes()==altered and issue(second)["publication"]=="reused"
    assert digest(b)==digest(original)==digest(files["front"])==spec["sha256"]
    return dict(verified_publication_files=len(files), bytes=sum(p.stat().st_size for p in files.values()),
                independent_originals=2, scratch_duplicate_reused=True, scratch_edit_retained=True,
                scratch_changed_refused=True, second_and_source_unchanged=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="m6-103-verify-") as temp:
        folder = Path(temp).resolve()
        bundle = folder/"frozen.zip"
        subprocess.run(["git","archive","--format=zip","--output",str(bundle),PRODUCT,"human_eye_plugin"],check=True)
        pkg = ModuleType("human_eye_plugin")
        pkg.__path__=[str(bundle/"human_eye_plugin")]
        sys.modules[pkg.__name__]=pkg
        from human_eye_plugin import local_refine_colour_files as product
        seen = set()
        cases = {slot:inspect(folder/slot,product,slot,seen) for slot in ("7a724b82","d7238815")}
    assert not folder.exists() and len(seen)==24
    data = dict(product=PRODUCT, cases=cases, distinct_files=len(seen), scratch_removed=True)
    (HERE/"PUBLISHED.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf8",newline="\n")
