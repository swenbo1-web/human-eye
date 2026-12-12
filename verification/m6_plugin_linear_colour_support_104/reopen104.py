"""Replay post-cleanup link identity, independent cold read and client-delivery joins."""
from pathlib import Path
import hashlib
import json

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")


def get(path):
    return json.loads((ROOT/path).read_bytes())


def check(record):
    path=Path(record["path"]).resolve(strict=True)
    assert path.is_relative_to(ROOT)
    with path.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==record["sha256"]
    s=path.stat()
    assert s.st_size==record["bytes"] and s.st_nlink==1
    return path,(s.st_dev,s.st_ino)


def run():
    files={}
    ids=set()
    for path in sorted(ROOT.glob("fixture/*/LINKS.json")):
        table=get(path)
        evidence=get(path.with_name("EVIDENCE.json"))
        cold=get(path.with_name("COLD_CHECK.json"))
        assert cold["preview_ref"]==table["draft"] and cold["all_actual_owners_inside"]
        assert cold["same_state_and_active_layer_pixels_exact"]
        assert not any(cold["zero_bounce_and_base_only_outside"].values())
        assert evidence["no_channel_error_increase_and_both_improve"]
        assert evidence["complete_texel_proposal_and_native_match"]
        assert len(table["all_links"])==5
        for role,dest in table["all_links"].items():
            r=(table["delivered_file"] if role=="editable_blend" else table["photo_evidence"][role])["file"]
            file,identity=check(r)
            assert file==Path(dest).resolve(strict=True) and identity not in ids
            ids.add(identity)
            files[file]=r
    named=0
    for client in get("intake/CLIENT_READBACK.json")["cases"]:
        for name,f in client["files"].items():
            path,_=check(f)
            assert files[path]["sha256"]==f["sha256"]
            named+=int(name in client["user_roles"])
    original=0
    for pair in get("consumer/INPUT_FROZEN.json")["manifest"]["photos"]:
        for file in pair:
            _,identity=check(file)
            assert identity not in ids
            original+=1
    print({"independent_packages":len(files)//5,"files":len(files),"bytes":sum(f["bytes"] for f in files.values()),
           "original_inputs":original,"natural_user_links":named})


if __name__=="__main__":
    run()
