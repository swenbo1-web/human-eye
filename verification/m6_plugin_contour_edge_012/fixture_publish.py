"""Publish a metadata-neutral reference with bitwise-identical decoded RGBA pixels."""

from __future__ import annotations

from pathlib import Path
import shutil
import struct
import zlib

import numpy as np
from PIL import Image

from fixture_holdout import ROOT, pin, read, save

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
HIDDEN = {b"tEXt", b"zTXt", b"iTXt", b"tIME", b"eXIf"}


def strip_description(info):
    if not info.startswith(PNG_SIGNATURE):
        raise ValueError("Expected a standard PNG.")
    offset = len(PNG_SIGNATURE)
    chunks = [PNG_SIGNATURE]
    removed = []
    end = False
    while offset < len(info):
        if len(info)-offset < 12:
            raise ValueError("Truncated PNG chunk.")
        size, kind = struct.unpack(">I4s",info[offset:offset+8])
        total = offset+size+12
        if total > len(info):
            raise ValueError("Truncated PNG chunk contents.")
        chunk = info[offset:total]
        recorded, = struct.unpack(">I",chunk[-4:])
        if zlib.crc32(chunk[4:-4]) != recorded:
            raise ValueError("Invalid frozen PNG CRC.")
        if kind in HIDDEN:
            removed.append(kind.decode("ascii"))
        else:
            chunks.append(chunk)
        if kind == b"IEND":
            end = total == len(info)
        offset = total
    if not end:
        raise ValueError("PNG missing final terminator.")
    return b"".join(chunks), removed


def publish():
    generation=ROOT/"gen_001"
    source=read(generation/"published/PUBLIC.json")
    out=generation/"publication_002"
    out.mkdir(exist_ok=False)
    source_path=Path(source["reference"]["path"])
    if pin(source_path)!=source["reference"]:
        raise ValueError("Source reference digest drift.")
    clean, removed=strip_description(source_path.read_bytes())
    reference=out/"reference.png"
    with reference.open("xb") as f:
        f.write(clean)
    with Image.open(source_path) as first, Image.open(reference) as second:
        assert first.mode==second.mode=="RGBA"
        assert np.array_equal(np.array(first),np.array(second))
        assert "File" not in second.info and not any(k in second.info for k in ("Date","Time","exif","RenderTime"))
    for slot in (*source["slots"], source["visibility_case"]):
        dest=out/slot["id"]
        dest.mkdir()
        origin=Path(slot["blend"]["path"])
        assert pin(origin)==slot["blend"] and origin.name=="current.blend"
        shutil.copyfile(origin,dest/origin.name)
        copied=pin(dest/origin.name)
        assert all(copied[k]==slot["blend"][k] for k in ("sha256","bytes"))
        slot["blend"]=copied
    source["reference"]=pin(reference)
    receipt=save(out/"PUBLIC.json",source)
    save(generation/"private/PUBLICATION_002.json",dict(status="pass", public=receipt,
          exact_same_scene_file_bytes=True, bitwise_same_decoded_RGBA=True,
          old_public_manifest=pin(generation/"published/PUBLIC.json"),
          metadata_chunk_kinds_removed=removed))
    return receipt


if __name__=="__main__":
    print(publish())
