"""Exercise the production MCP boundary with an injected encoder and an in-memory native host."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from threading import Event, RLock
from types import SimpleNamespace
from unittest.mock import patch


class Host:
    def __init__(self):
        self.lock = RLock()
        self.timeout_s = 105
        self.calls = []
        self.receipts = {}

    @contextmanager
    def transaction(self):
        with self.lock:
            yield

    def local_refine(self,spec):
        identifier = str(spec["target"]["pixel"])
        self.calls.append(identifier)
        replay = identifier in self.receipts
        original = self.receipts.setdefault(identifier,"prepared:"+identifier)
        proof = {"registration":{"choice":identifier},"visual":{"choice":identifier},
                 "relation":{"relation_ref":original},"point_request":{"choice":identifier}}
        return {"status":"prepared","scope_ref":original,"source_region":{"region_ref":{"choice":identifier}},
                "preparation_reused":replay,"preparation":{}, "writes":0, "_prepared_delivery":proof}


def check(product):
    sys.path.insert(0,str(product))
    from human_eye_plugin import live_spatial_mcp as mcp
    from human_eye_plugin.local_refine import LocalRefinement
    from human_eye_plugin.local_refine_guided_reference import PROTECTION

    host = Host()
    editor = LocalRefinement.__new__(LocalRefinement)
    editor.session_id = "fault-control"
    editor.spec = {"guided_reference":{"allow_selection":True},"trial_limits":{"strengths":["moderate"]},
                   "eye_damage_discrimination":True,"registration":{"original":True},
                   "expression_repair":{"method":"same_side_continuous","same_side_history":{"registered":True}}}
    editor._guidance_images_issued = {"current-original","historic-original"}
    editor._selected_reference = {"relation_ref":"previous-legal-selection"}
    service = SimpleNamespace(local_refinement=editor,host=host,config={"enabled":True},
        _read_source_identity=lambda:(None,{}),_remaining_request_budget=lambda:110,
        _check_request_budget=lambda *args:None,local_refine=editor.execute)
    editor.service = service
    server = mcp.LiveSpatialMCPServer.__new__(mcp.LiveSpatialMCPServer)
    server.service,server.spatial_task_only = service,False
    server.default_session_id = editor.session_id

    def arguments(x):
        return {"op":"prepare_reference_trial","strength":"moderate","preserve":list(PROTECTION),
                "feature":"horizontal_relief","target":{"image_ref":"current-original","pixel":[x,220]},
                "reference":{"image_ref":"historic-original","pixel":[x,220]}}

    def call(x):
        return server._dispatch_tool("human_eye_local_refine",arguments(x))

    with patch.object(mcp,"_tool_result",side_effect=ValueError("injected_encoder_failure")):
        try:
            call(51)
        except ValueError as error:
            assert str(error)=="injected_encoder_failure"
        else:
            raise AssertionError("Fault not applied")
    assert editor.spec["registration"]=={"original":True}
    assert editor._selected_reference["relation_ref"]=="previous-legal-selection"
    retried = json.loads(call(51)["content"][0]["text"])
    assert retried["preparation_reused"] and retried["scope_ref"]==host.receipts["[51, 220]"]

    encoding, release, contender = Event(),Event(),Event()
    encode = mcp._tool_result

    def wait_in_encoder(value, **kwargs):
        if value.get("scope_ref")=="prepared:[52, 220]":
            encoding.set()
            assert contender.wait(5) and release.wait(5)
        return encode(value,**kwargs)

    def compete():
        contender.set()
        return call(53)

    with patch.object(mcp,"_tool_result",wait_in_encoder), ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(call,52)
        assert encoding.wait(5)
        b = pool.submit(compete)
        assert contender.wait(5)
        assert editor._selected_reference["relation_ref"]==retried["scope_ref"]
        assert host.calls==["[51, 220]","[51, 220]","[52, 220]"] and not b.done()
        release.set()
        assert "prepared:[52, 220]" in a.result(timeout=5)["content"][0]["text"]
        assert "prepared:[53, 220]" in b.result(timeout=5)["content"][0]["text"]
    assert editor._selected_reference["relation_ref"]=="prepared:[53, 220]"
    return {"status":"passed","native_host":"substituted deterministic fixture (no Blender process)",
            "production_scope":"ordinary MCP serialization, explicit prepare parser, publication and host lock",
            "encoding_failure_kept_previous_selection":True,"same_request_retrieved_same_staged_receipt":True,
            "concurrent_publications_serialized":True,"native_calls":host.calls}


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("product",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    result=check(args.product)
    with args.output.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
    print(result["status"])
