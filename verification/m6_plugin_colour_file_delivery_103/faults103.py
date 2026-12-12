"""Service-level receipt tests and disposable publication tests. No historical writes."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types

HERE = Path(__file__).resolve().parent
R = Path('D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103')
pkg = types.ModuleType("human_eye_plugin")
pkg.__path__ = [str(HERE.parents[1] / 'human_eye_plugin')]
sys.modules[pkg.__name__] = pkg
from human_eye_plugin import local_refine_colour_files as cf
from human_eye_plugin.local_refine_appearance_config import configuration
from human_eye_plugin.local_refine_delivery import verify_delivery


def read(p):
    return json.loads(p.read_bytes())


def stamp(p):
    st = p.stat()
    return [st.st_dev, st.st_ino, st.st_nlink, st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest()]


def index(folder):
    return {p.relative_to(folder).as_posix(): stamp(p) for p in folder.rglob("*") if p.is_file()}


def checks(out):
    base = R / 'engineering/b_lee_001/texture'
    settings = read(base/'ARMED.json')['local_refine']
    proof = read(base/'VERIFY.json')['value']
    operation = proof['operation_id']
    root = Path(settings['output_root'])
    assert root.resolve().is_relative_to(base.resolve())
    public = root / 'open_local_refine_colour_images'
    spec = dict(settings, expected_input_sha256=settings['input_sha256'], operation_id=operation,
                skin_appearance=configuration(settings['skin_appearance'], Path(settings['workspace']), root))
    before = index(root)
    out["original"] = cf.package(public, spec, proof)
    assert out["original"]["status"] == "complete", out["original"]
    other = read(R/'engineering/b_save_001/texture/VERIFY.json')['value']
    failures = out["replays"] = {}
    for key, value in dict(session_id="unrelated", expected_input_sha256="0"*64, visual={},
                           preview_ref="old", review_ref="stale", operation_id="other",
                           output_root=R/"intake").items():
        failures[key] = cf.package(public, {**spec, key:value}, proof)
    failures["wrong_receipt"] = cf.package(public, spec, proof, other["save_receipt"])
    failures["other_subject"] = cf.package(public, dict(spec, operation_id=other["operation_id"]), other)
    failures["wrong_disk_state"] = cf.package(public, spec, {**proof, "saved_file_unchanged":False})
    failures["unverified"] = cf.package(public, spec, {**proof, "verified":False})
    readback = verify_delivery(
        dict(spec, registration={k:spec['skin_appearance'][k] for k in ("object_name","frame","units_m")},
             deadline_ns=time.perf_counter_ns()+10**10), settings['reopen']['blender_path'], "0"*64)
    out["real_pin_failure"] = readback
    assert readback['saved'] and not readback['verified'] and readback['status']=='verification_failed', readback.get('reason')
    failures["binary_change"] = cf.package(public, spec, readback)
    assert all(v['status']=='incomplete' and v['links']=={} for v in failures.values())
    out["recovered"] = cf.package(public, spec, proof)
    assert out["recovered"]["links"] == proof["user_delivery"]["links"] and index(root) == before
    out["unchanged_files"] = len(before)

    data = Path(out["original"]["links"]["registered_front"]).read_bytes()
    row = dict(role="front", width=int.from_bytes(data[16:20],'big'), height=int.from_bytes(data[20:24],'big'),
               state="copy", bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    temp = R/"control"
    temp.mkdir(exist_ok=True)
    assert temp.resolve().parent == R.resolve()
    with tempfile.TemporaryDirectory(dir=temp) as name:
        scratch = Path(name).resolve(strict=True)
        assert scratch.parent == temp.resolve()
        src = scratch/"copy.png"
        src.write_bytes(data)
        trials = out["disposable"] = {}
        for mode in ("old_hardlink","replaced_equal","missing_png","missing_marker","extra_link","partial_record"):
            key = hashlib.sha256(mode.encode()).hexdigest()
            path = scratch/key/"front.png"
            marker = path.with_suffix(".json")
            if mode == "old_hardlink":
                path.parent.mkdir()
                os.link(src, path)
            else:
                first = cf.publish(scratch,key,row,data)
                second = cf.publish(scratch,key,row,data)
                assert first["publication"]=="written" and second["publication"]=="reused" and path.stat().st_nlink==1
                if mode == "replaced_equal":
                    spare = scratch/"fresh.png"
                    spare.write_bytes(data)
                    os.replace(spare, path)
                elif mode == "missing_png":
                    path.unlink()
                elif mode == "missing_marker":
                    marker.unlink()
                elif mode == "extra_link":
                    os.link(path, scratch/"aliased.png")
                elif mode == "partial_record":
                    marker.write_bytes(b"[")
            saved = index(scratch)
            try:
                cf.publish(scratch,key,row,data)
            except (ValueError, OSError) as error:
                trials[mode] = dict(rejected=type(error).__name__, unchanged=index(scratch)==saved,
                                    folder={k:v for k,v in saved.items() if k.startswith(key)})
                assert trials[mode]['unchanged']
            else:
                raise AssertionError(mode)
        files = index(scratch)
        out["temporary"] = dict(path=name, count=len(files), entries=files,
                                logical=sum(v[3] for v in files.values()),
                                distinct=sum({tuple(v[:2]):v[3] for v in files.values()}.values()))
    out["temporary"]["absent"] = not scratch.exists()
    assert out["temporary"]["absent"] and index(root)==before


if __name__=="__main__":
    target = R/"intake"/sys.argv[1]
    target.parent.mkdir(exist_ok=True)
    with target.open("x",encoding="utf8") as stream:
        result = {"passed":False, "type":"receipt and publication fault injection, not a new scene call"}
        start = time.perf_counter_ns()
        try:
            checks(result)
            result["passed"] = True
        except Exception as exc:
            result["error"] = repr(exc)
            raise
        finally:
            result["elapsed_ns"] = time.perf_counter_ns()-start
            json.dump(result,stream,indent=2)
    print(target, result["passed"], result["elapsed_ns"])
