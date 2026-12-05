"""Inject encoding failures into the production MCP packaging boundary, without Blender."""
from argparse import ArgumentParser
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch


def check(product, gallery, raw):
    sys.path.insert(0,str(product))
    from human_eye_plugin import live_spatial_mcp as mcp
    from human_eye_plugin.local_refine import LocalRefinement

    sources = json.loads(gallery.read_bytes())["cases"]["wind"]["sources"]
    ids = [source["views"]["oblique"]["image_ref"] for source in sources.values()]
    expected = [source["views"]["oblique"]["file"]["sha256"] for source in sources.values()]
    native_payload = json.loads(raw.read_bytes())["value"]
    for key in ("originals","image_bytes"):
        del native_payload[key]
    editor = LocalRefinement.__new__(LocalRefinement)
    editor.guided_reference_catalogue = sources
    editor.session_id = "packaging-fault-check"
    editor._guidance_images_issued = set()
    editor._selected_reference = editor._selected_reference_request = None
    editor.service = SimpleNamespace(_check_request_budget=lambda *args:None)
    def dispatch(native, args):
        server = SimpleNamespace(service=SimpleNamespace(local_refinement=editor,
                    local_refine=lambda *args:deepcopy(native)),spatial_task_only=False,default_session_id=editor.session_id)
        return mcp.LiveSpatialMCPServer._dispatch_tool(server,"human_eye_local_refine",args)

    point = {"relation_ref":"test_staged_reference"}
    scenarios = [
        ("regional", {**native_payload,"_guided_original_refs":ids}, {"op":"compare_reference"}),
        ("point", {"status":"reference_compared","_guided_point_delivery":(point,{"op":"compare_reference"})},
         {"op":"compare_reference"}),
    ]
    for name, native, args in scenarios:
        with patch.object(mcp,"_tool_result",side_effect=ValueError("injected serialization failure")):
            try:
                dispatch(native,args)
            except ValueError as error:
                assert str(error)=="injected serialization failure", error
            else:
                raise AssertionError(f"Missing {name} failure")
        assert not editor._guidance_images_issued and editor._selected_reference is None
    response = dispatch(scenarios[0][1],scenarios[0][2])
    assert not response["isError"] and editor._guidance_images_issued==set(ids)
    assert [sha256(b64decode(row["data"],validate=True)).hexdigest()
            for row in response["content"] if row["type"]=="image"]==expected
    dispatch(scenarios[1][1],scenarios[1][2])
    assert editor._selected_reference==point
    return {"status":"passed","method":"production packaging with substituted native body and forced encoder error",
            "image_publication_on_failed_encode":False,"point_relation_on_failed_encode":False,
            "success_originals":expected,"scope":"local content construction; ordinary and App receipts are separate"}


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    for field in ("product","gallery","raw","out"):
        cli.add_argument(field,type=Path)
    args = cli.parse_args()
    result = check(args.product,args.gallery,args.raw)
    with args.out.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
    print(result["status"])
