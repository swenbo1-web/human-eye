"""Read-only comparison of actual desktop and product observation replies."""

from base64 import b64decode
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import os


ORDER = ("RAIL", "h13", "h14")
SOURCE = "f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775"
PNG = bytes.fromhex("89504e470d0a1a0a")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def fail_constant(value):
    raise ValueError("unadmitted nonfinite JSON token/" + value)


def object_members(items):
    obj = {}
    for k, v in items:
        need(k not in obj, "duplicate JSON key/" + k)
        obj[k] = v
    return obj


def parse(raw):
    return json.loads(raw, object_pairs_hook=object_members, parse_constant=fail_constant)


def sha(raw):
    return sha256(raw).hexdigest()


def pin(path):
    path = Path(path).resolve(strict=True)
    b = path.read_bytes()
    return {"path": str(path), "bytes": len(b), "sha256": sha(b)}


def check(mark):
    p = Path(mark["path"]).resolve(strict=True)
    need(pin(p) == mark, "closed original artifact changed/" + p.name)
    return p


def ndjson(path):
    remaining = Path(path).read_bytes()
    need(not remaining or remaining.endswith(b"\n"), "unterminated actual wire/JSONL reply")
    cursor = 0
    rows = []
    for line in remaining.splitlines(keepends=True):
        need(line.endswith(b"\n"), "actual NDJSON exchange introduced a different line delimiter")
        row=parse(line)
        need(type(row) is dict, "actual wire frame is not a JSON object")
        rows.append({"message":row, "offset":cursor,"bytes":len(line),"sha256":sha(line)})
        cursor+=len(line)
    need(cursor==len(remaining),"unattributed bytes within original NDJSON record")
    return rows


def by_id(rows, ident, *, method=None):
    key="method" if method else ("result","error")
    seek=tuple(key) if isinstance(key,tuple) else (key,)
    row,=[x for x in rows if type(x["message"].get("id")) is type(ident) and x["message"]["id"]==ident
          and any(k in x["message"] for k in seek) and (not method or x["message"]["method"]==method)]
    return row


def image_blocks(result):
    need("error" not in result and result.get("isError") is not True, "actual tool reply is a protocol or typed error")
    content=result.get("content",[])
    texts=[x["text"] for x in content if x["type"]=="text"]
    body=parse(texts[0]) if len(texts)==1 else result.get("structuredContent")
    need(isinstance(body,dict) and len(texts)<=1, "current tool reply lacks one complete result body")
    structured=result.get("structuredContent")
    need(structured is None or structured==body, "client exposes inconsistent structured and ordinary tool bodies")
    return body,content


def descriptors(body):
    frame,=body["frames"]
    layout=[("original",frame["image_path"],frame["image_sha256"],frame["PNG_bytes"])]
    attach=body.get("focus_locator")
    if attach:
        need(attach["native_content_block_index"]==2 and attach["original_content_block_index"]==1
             and Path(attach["original_image_path"]).as_posix()==Path(frame["image_path"]).as_posix(),
             "actual auxiliary metadata does not link to the very same publicly returned original frame")
        layout.append(("locator",attach["image_path"],attach["image_sha256"],attach["PNG_bytes"]))
    return layout


def product_images(product_body, blocks, folder):
    layout=descriptors(product_body)
    need(blocks[0]["type"]=="text" and len(blocks)==1+len(layout),
         "underlying production tool did not send original text then committing image blocks")
    source=[]
    for ordinal,(field,path,digest,size) in enumerate(layout,1):
        b=blocks[ordinal]
        need(b["type"]=="image" and b["mimeType"]=="image/png", "actual original production emitted non-PNG native content")
        data=b64decode(b["data"],validate=True)
        native=Path(path)
        need(native.is_absolute() and native.resolve(strict=True).is_relative_to(folder) and data.startswith(PNG)
             and sha(data)==digest and len(data)==size and native.read_bytes()==data,
             "production content does not exactly match committed same-slot publicly indexed original PNG")
        source.append({"ordinal":ordinal,"kind":field,"exact_public_image_path":path,"raw":data,"file":pin(native)})
    return source


def local_resource(uri):
    parsed=urlsplit(uri)
    need(parsed.scheme.lower()=="file" and not parsed.netloc and not parsed.query and not parsed.fragment,
         "resource URI does not provide a directly reopenable same-slot durable local file")
    path=unquote(parsed.path,errors="strict")
    if os.name=="nt" and len(path)>=3 and path[0]=="/" and path[2]==":":
        path=path[1:]
    f=Path(path)
    need(f.is_absolute(),"relative content-resource path")
    return f.resolve(strict=True)


def client_images(client_body, blocks, product, output_root):
    show=descriptors(client_body)
    need(len(show)==len(product), "desktop exposed different original/auxiliary output count")
    pictures=[(i,b) for i,b in enumerate(blocks) if b["type"]!="text"]
    paths=[]
    if not pictures:
        # A real public metadata path is itself a route only if exact bytes remain readable after this lane closes.
        for declared, ref in zip(show,product,strict=True):
            path=Path(declared[1]).resolve(strict=True)
            need(path.is_relative_to(output_root) and path.read_bytes()==ref["raw"],
                 "app-server removed image blocks and left no actually usable current file address")
            paths.append({"kind":ref["kind"],"delivery":"public_text_path_reopened_after_close","path":pin(path),
                          "product_original_path":ref["file"]})
        return paths
    need(len(pictures)==len(product),"desktop returned partial image/resource blocks for declared original plus optional locator")
    for (number,b),declared,ref in zip(pictures,show,product,strict=True):
        original_index=ref["ordinal"] if blocks and blocks[0]["type"]=="text" else ref["ordinal"]-1
        need(number==original_index,"desktop reordered original and auxiliary attachments")
        f=Path(declared[1]).resolve(strict=True)
        need(f.is_relative_to(output_root) and f.read_bytes()==ref["raw"],
             "app-server's advertised Png no longer holds the exact post-close current original bytes")
        if b["type"]=="image":
            need(b["mimeType"]=="image/png" and b64decode(b["data"],validate=True)==ref["raw"],
                 "app-server returned a different native image or dropped unmodified original data")
            method="desktop_native_image_block"
        elif b["type"] in ("resource","resource_link","resource_path"):
            block=b["resource"] if b["type"]=="resource" else b
            if "uri" in block:
                resource=local_resource(block["uri"])
            else:
                explicit=Path(block["path"])
                need(explicit.is_absolute(),"desktop resource_path did not provide an absolute durable path")
                resource=explicit.resolve(strict=True)
            need(resource.is_relative_to(output_root) and resource.read_bytes()==ref["raw"]
                 and block.get("mimeType","image/png")=="image/png",
                 "actual isolated desktop resource is not the same current original bytes from production")
            if "blob" in block:
                need(b64decode(block["blob"],validate=True)==ref["raw"] and "text" not in block,
                     "desktop resource embedded different PNG bytes")
            f=resource
            method="desktop_owned_resource_file_reopened_after_close"
        else:
            raise ValueError("unknown generated app-server content variant/" + str(b["type"]))
        paths.append({"kind":ref["kind"],"delivery":method,"path":pin(f),"client_block_index":number,
                      "client_metadata_path":declared[1],"product_original_path":ref["file"]})
    return paths


def public_comparison(p_result, d_result, folder):
    p_body,p_blocks=image_blocks(p_result)
    delivered=product_images(p_body,p_blocks,folder)
    try:
        d_body,d_blocks=image_blocks(d_result)
        need(nonpath_result(p_body)==nonpath_result(d_body),"application result text changed ordinary roles, witness, frame or locator")
        reads=client_images(d_body,d_blocks,delivered,folder)
    except (ValueError,KeyError,IndexError,FileNotFoundError) as exc:
        return p_body,delivered,{"equivalent":False,"actual_first_boundary_difference":type(exc).__name__+": "+str(exc),
                                  "client_content_types":[x.get("type") for x in d_result.get("content",[])], "closed_paths":[]}
    return p_body,delivered,{"equivalent":True,"client_content_types":[x.get("type") for x in d_blocks],
                              "actual_first_boundary_difference":None,"closed_paths":reads,
                              "exact_desktop_text":bool(d_blocks and d_blocks[0].get("text")==p_blocks[0]["text"])}


def nonpath_result(body):
    clone={**body,"frames":[{k:v for k,v in f.items() if k!="image_path"} for f in body["frames"]]}
    if "focus_locator" in body:
        clone["focus_locator"]={k:v for k,v in body["focus_locator"].items() if k not in ("image_path","original_image_path")}
    return clone
