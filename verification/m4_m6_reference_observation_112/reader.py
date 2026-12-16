"""Operator-launched reader. Only one continuous coordinate enters on stdin.

Install this script beside an owner-generated BINDING.json in a private
directory. The owner supplies its trusted SHA-256 at process start. Call
with -I -B in an interpreter whose plugin modules have not yet loaded.
No model-selected path or executable argument is accepted on stdin.
"""
import hashlib
import json
import math
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(pin):
    p=Path(pin["path"])
    require(p.is_absolute() and p.stat().st_size == pin["bytes"] and digest(p)==pin["sha256"],
            "owner_file_changed")
    return p


def bind(expected):
    meta=Path(__file__).resolve().with_name("BINDING.json")
    require(digest(meta) == expected, "wrong_binding")
    auth=json.loads(meta.read_bytes())
    require(auth["schema"]=="m4.reference_reader_binding.v1" and
            verify(auth["reader"])==Path(__file__).resolve(), "wrong_reader")
    method=json.loads(verify(auth["method"]).read_bytes())
    install=json.loads(verify(method["install"]).read_bytes())
    require(install["commit"]==method["product_commit"],"wrong_product")
    site=Path(install["installation"]).resolve()
    require(site.is_dir() and not any(m.split(".")[0]=="human_eye_plugin" for m in sys.modules),
            "clean_interpreter_required")
    for member in install["members"]:
        p=site/member["path"]
        require(p.resolve()==p and digest(p)==member["sha256"],"installed_module_changed")
    require(verify(method["python"]).resolve()==Path(sys.executable).resolve(), "wrong_python")
    verify(auth["registration"])
    verify(auth["pair"])
    sys.path.insert(0,str(site))
    from human_eye_plugin import registered_strip as api
    from human_eye_plugin.runtime_identity import runtime_identity
    identity=runtime_identity()
    require(Path(api.__file__).resolve()==site/"human_eye_plugin"/"registered_strip.py" and
            identity["source_sha256"]==install["source_sha256"] and
            identity["distribution_version"]==install["version"], "wrong_loaded_module")
    default=json.loads(verify(method["contract"]).read_bytes())["request"]
    sha=auth["pair"]["sha256"]
    intent=api.ReferenceIntent(sha,auth["object_name"],"same_index_from_owned_copy")

    def observe(value):
        require(type(value) is dict and set(value)=={"origin_xy_px"}, "coordinate_only")
        xy=value["origin_xy_px"]
        require(type(xy) is list and len(xy)==2 and
                all(type(x) in (int,float) and math.isfinite(x) and 0 <= x < r
                    for x,r in zip(xy,auth["front_resolution"])), "invalid_coordinate")
        request=dict(default,origin_xy_px=xy)
        result=api.observe_registered(auth["registration"],pair_sha256=sha,intent=intent,
                                      request=request,deadline=time.perf_counter()+15)
        require(result["case"]==auth["case"] and result["evidence"]["pair"]==auth["pair"] and
                result["request"]==request and result["evidence"]["registration"]==auth["registration"] and
                result["read_only"] is True and result["geometry_edit_authorized"] is False
                and result["writes"]==0, "response_mismatch")
        return result
    return observe


def unique(pairs):
    out = dict(pairs)
    require(len(out)==len(pairs),"duplicate_key")
    return out


def main(expected):
    observe=bind(expected)
    raw=sys.stdin.buffer.read(1025)
    require(0<len(raw)<=1024,"one_coordinate_required")
    value=json.loads(raw,object_pairs_hook=unique)
    result=observe(value)
    sys.stdout.buffer.write(json.dumps(result,ensure_ascii=False,separators=(",",":"),
                                        allow_nan=False).encode("utf8")+b"\n")


if __name__=="__main__":
    try:
        require(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,"isolated_owner_required")
        main(sys.argv[1])
    except Exception as e:
        print(json.dumps({"rejected":str(e),"geometry_edit_authorized":False,"writes":0}),
              file=sys.stderr)
        raise SystemExit(1)
