"""Build a private, one-pair launch directory from five owner-verified pins.

This is an offline commissioning helper and is not part of the MCP catalog.
A pin is {path, bytes, sha256}. Obtain pins and the object identity from the
registration authority, never from an observation request.
"""
import hashlib
import json
from pathlib import Path
import shutil


def verify(item, limit):
    path=Path(item["path"])
    if not (path.is_absolute() and type(item["bytes"]) is int and
            0 < item["bytes"] <= limit and path.stat().st_size == item["bytes"]):
        raise ValueError("wrong owner path or size")
    raw=path.read_bytes()
    if len(raw)!=item["bytes"] or hashlib.sha256(raw).hexdigest()!=item["sha256"]:
        raise ValueError("owner source digest mismatch")
    return raw


def binding(*, registration, pair, installation, contract, python, reader, object_name):
    """Check the operator's evidence. This routine never opens a Blender scene."""
    meta=json.loads(verify(registration,262144))
    info=json.loads(verify(meta["input"],262144))
    endpoints=json.loads(verify(pair,262144))["cases"]["registered"]["sources"]
    setup=json.loads(verify(installation,262144))
    verify(setup["wheel"],64_000_000)
    verify(contract,262144)
    verify(python,64_000_000)
    verify(reader,262144)
    if (info["pair"]!=pair or meta["schema"]!="m4.reference_registration.v1"
            or meta["case"]!=info["case"] or set(endpoints)!={"current","historical"}):
        raise ValueError("wrong registered pair")
    for side, owner in endpoints.items():
        source=info["sources"][side]
        if not (owner["object_name"]==source["object_name"]==object_name
                and all(source[k]==owner[k] for k in source if k!="views")
                and source["views"]=={k:owner["views"][k] for k in ("front","oblique")}):
            raise ValueError("wrong source or view")
        verify(meta["capture"][side],262144)
        copies=info["files"][side]
        for asset,copy,limit in [(source["source"],copies["source"],64_000_000),
                                 (source["native"],copies["native"],8_000_000)]+[
                  (source["views"][k]["file"],copies["views"][k],16_777_216)
                  for k in ("front","oblique")]:
            if copy!=dict(asset,path=copy["path"]):
                raise ValueError("source and copy differ")
            verify(copy,limit)
    current=info["sources"]["current"]
    return dict(schema="m4.registered_strip.owned.v1",case=info["case"],reader=reader,
        installation=installation,contract=contract,pair=pair,registration=registration,
        object_name=object_name,current=current["source"],front=info["files"]["current"]["views"]["front"],
        resolution=current["views"]["front"]["full_resolution"],product=setup["commit"],
        source_sha256=setup["source_sha256"],python=python,geometry_edit_authorized=False,writes=0)


def commission(destination, *, reader, **trusted):
    """Create a new separate owner directory. Return its binding's expected hash."""
    target=Path(destination)
    if not target.is_absolute() or target.exists():
        raise ValueError("new absolute directory required")
    prepared=binding(reader=reader,**trusted)
    target.mkdir(exist_ok=False)
    path=target/"reader.py"
    shutil.copyfile(reader["path"],path)
    private=dict(reader,path=str(path))
    verify(private,262144)
    prepared["reader"]=private
    encoded=(json.dumps(prepared,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode("utf8")
    with (target/"BINDING.json").open("xb") as out:
        out.write(encoded)
    return hashlib.sha256(encoded).hexdigest()
