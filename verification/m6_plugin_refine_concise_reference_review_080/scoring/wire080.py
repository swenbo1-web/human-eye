"""Read ordinary replies and bind transmitted PNG bytes to their actual sources."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from PIL import Image


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "m6_plugin_regional_reference_check_079/scoring"
sys.path.insert(0, str(PREVIOUS))
from score079 import GALLERY, GALLERY_SHA, checked, pin, read, save

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080")
FROZEN_A = "fe554235c10eeb1886dbb59dff4c514f9477d855"
FIXED_WIRE_BUDGET = {"artec": 13912 // 2, "wind": 8178 // 2}
ORDER = ("artec_A", "artec_B", "wind_B")


def lines(path):
    with path.open("rb") as stream:
        for index, line in enumerate(stream,1):
            if line.strip():
                yield index, json.loads(line), line


def gallery(case):
    source = pin(GALLERY)
    if source["sha256"] != GALLERY_SHA:
        raise ValueError("Frozen registered gallery changed")
    return {view["image_ref"]: {"source":alias,"role":role, "image_ref":view["image_ref"],
             "size":view["full_resolution"], "source_file_sha256":item["source"]["sha256"],
             **view["file"]} for alias, item in read(GALLERY)["cases"][case]["sources"].items()
             for role, view in item["views"].items()}


def text_block(raw):
    return next((block["text"] for block in raw.get("content",()) if block.get("type") == "text"), None)


def metadata(body):
    if not isinstance(body, dict):
        return []
    candidates = []
    for field in ("originals", "images", "original_images", "delivered_originals", "originals_delivery"):
        rows = body.get(field)
        if isinstance(rows,dict):
            rows = rows.get("files") or rows.get("images") or rows.get("items")
        if isinstance(rows,list):
            candidates.extend(row for row in rows if isinstance(row,dict) and row.get("sha256"))
    return candidates


def path_from(value):
    if not isinstance(value,str):
        return None
    link = re.fullmatch(r"\[[^\]\n]+\]\(<?([^)\r\n>]+)>?\)", value)
    return Path(unquote(link.group(1))) if link else Path(unquote(value))


def normalized_path(path, known):
    resolved = path.resolve(strict=True)
    prior = known.get(resolved)
    if not resolved.is_relative_to(ROOT.resolve()) and prior is None:
        raise ValueError(f"Ordinary image points outside this run and its pinned gallery: {resolved}")
    identity = pin(resolved)
    if prior and (identity["sha256"],identity["bytes"]) != (prior["sha256"],prior["bytes"]):
        raise ValueError(f"Frozen gallery original changed: {resolved}")
    with Image.open(resolved) as picture:
        picture.load()
        return {**identity,"size":list(picture.size)}


def pictures(request, body, raw, assets):
    """Return the signed bytes and role for each actual image block, including duplicates."""
    output = []
    supplied = metadata(body)
    known = {Path(row["path"]).resolve(strict=True): row for row in assets.values()}
    for index, item in enumerate(raw.get("content",())):
        if item.get("type") != "image":
            continue
        binary = b64decode(item["data"], validate=True)
        digest = sha256(binary).hexdigest()
        with Image.open(BytesIO(binary)) as image:
            image.load()
            shape, form = list(image.size), image.format
        if form != "PNG" or item.get("mimeType") != "image/png":
            raise ValueError("The ordinary basis for visual inspection did not carry an original PNG")
        match = [row for row in supplied if row["sha256"] == digest and row.get("content_index",index) == index]
        identities = {row.get("image_ref") for row in match if row.get("image_ref")}
        if identities - assets.keys():
            raise ValueError("The image declaration is not in the registered gallery")
        if any(assets[key]["sha256"] != digest or assets[key]["size"] != shape for key in identities):
            raise ValueError("The gallery reference does not match the transmitted original PNG")
        orig = next((row for row in match if row.get("image_ref")),{})
        published = next((row for row in match if row.get("original_link") or row.get("path") or row.get("markdown_link")),{})
        registered = assets.get(orig.get("image_ref"))
        path = path_from(published.get("original_link") or published.get("path") or published.get("markdown_link"))
        if path is None and registered:
            path = Path(registered["path"])
        file = normalized_path(path,known) if path else None
        if file and (file["sha256"] != digest or file["size"] != shape or file["bytes"] != len(binary)):
            raise ValueError("Published PNG does not reopen to the actual transmitted bytes")
        merged = {**published,**orig}
        caption_size = merged.get("size") or ([merged["width"], merged["height"]] if "width" in merged and "height" in merged else None)
        if caption_size is not None and caption_size != shape:
            raise ValueError("Published dimensions differ from the transmitted original")
        alias = merged.get("source")
        role = merged.get("role") or merged.get("view_role") or merged.get("view")
        if registered and ((alias and alias != registered["source"]) or (role and role != registered["role"])):
            raise ValueError("The published image points at a different source/view than it declares")
        output.append({"op":request.get("arguments",{}).get("op"),"source":alias,"role":role,
                       "image_ref":merged.get("image_ref"),"preview_ref":body.get("preview_ref"),"sha256":digest,"size":shape,
                       "file":file,"declared_matching_png":bool(match),"registered_source_verified":bool(registered),
                       "registered_image_refs":sorted(identities),
                       "bytes":len(binary),"content_index":index})
    return output


def framed_calls(leaf, case):
    assets = gallery(case)
    directory = leaf / "stdio"
    tx = {row.get("id"):(index,row,size) for index,row,size in lines(directory / "TX.jsonl")
          if row.get("method") == "tools/call"}
    for index, envelope, raw_line in lines(directory / "RX.jsonl"):
        if envelope.get("id") not in tx:
            continue
        request_line, outgoing, sent = tx[envelope["id"]]
        request = outgoing["params"]
        reply = envelope.get("result") or {}
        caption = text_block(reply)
        try:
            body = json.loads(caption) if caption is not None else None
        except ValueError:
            body = None
        body = body if isinstance(body,dict) else {}
        pngs = pictures(request,body,reply,assets)
        yield {"rpc_id":envelope["id"],"request":request,"returned":body,"text":caption,"images":pngs,
               "is_error":bool(reply.get("isError") or envelope.get("error")),
               "tx_line":request_line,"rx_line":index,"tx_utf8_bytes":len(sent),"rx_utf8_bytes":len(raw_line),
               "text_utf8_bytes":len(caption.encode("utf8")) if caption is not None else 0,
               "png_bytes":sum(image["bytes"] for image in pngs)}
