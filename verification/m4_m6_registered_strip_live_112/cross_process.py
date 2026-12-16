"""A new installed Python process replays a single already-observed live capture.

The service receives the previous session ID, exact host state and real old
query. The private endpoint can *only* return this recorded state. This is
not another Blender run or a held-out sample.
"""
import argparse
import copy
import json
import hashlib
import os
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from reader import canonical, digest, need, verified, read, pin, put


class Replay:
    def __init__(self, live):
        self.source = verified(live["source"])
        self.value = live["binding"]
        self.calls=0
        need(digest(canonical(self.value))==live["binding_sha256"], "capture_changed")

    def capture_registered_strip_state(self, path, deadline):
        need(path==digest(os.fsencode(os.path.normcase(str(self.source.resolve())))), "source_changed")
        need(time.perf_counter_ns()<deadline,"timeout")
        self.calls+=1
        return copy.deepcopy(self.value)


def main(root, output, lock):
    old=root/"direct/nasal/original"
    authority=pin(root/"owner/BINDING.json")
    need(authority["sha256"]==lock,"untrusted_configuration")
    binding=read(authority)
    sys.path.insert(0,str(verified(binding["reader"]).parent))
    live=json.loads((old/"LIVE.json").read_bytes())
    first,second=map(read,live["rpc"])
    previous_photo=json.loads(first["text"])["photo_ref"]
    previous_evidence=json.loads(second["text"])["evidence_ref"]
    xy=live["selection"]
    need(second["tx"]["params"]["arguments"]["query"]["photo_ref"]==previous_photo,
         "wrong_receipt")
    source=Replay(live)
    install=read(binding["installation"])
    site=Path(install["installation"])
    for item in install["members"]:
        need(pin(site/item["path"])["sha256"]==item["sha256"],"installation_changed")
    sys.path.insert(0,str(site))
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.runtime_identity import runtime_identity
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
    from human_eye_plugin.registered_strip_live import RegisteredStripSession, ReferenceIntent, Unproved
    need(runtime_identity()["source_sha256"]==install["source_sha256"], "wrong_source")
    output.mkdir(exist_ok=False)
    cfg=output/"OWNER.json"
    put(cfg,dict(project_root=str(site),enabled=True,schema_version="1.0",
                 state_file="state.json",audit_file="trace.jsonl"))
    sha=binding["pair"]["sha256"]
    sid=live["session"]
    service=LiveSpatialService(cfg,host=source,production_mode=True)
    channel=RegisteredStripSession(binding["registration"],pair_sha256=sha,
        intent=ReferenceIntent(sha,binding["object_name"],"same_index_from_owned_copy"),
        request=read(binding["contract"])["request"],current_file=source.source)
    server=LiveSpatialMCPServer(service,sid,registered_strip=channel)
    records=[]

    def old_public():
        rx=server.handle_jsonrpc_message(second["tx"])
        value=rx["result"]
        text=json.loads(value["content"][0]["text"])
        need(value["isError"] and text["error"]=="registered_strip_photo_expired"
             and len(value["content"])==1,"public_replay")
        records.append(dict(action="same_original_photo",tx=digest(canonical(second["tx"])),rx=rx))

    def old_private():
        try:
            channel.handoff(previous_evidence,session_id=sid,origin_xy_px=xy)
        except Unproved as ex:
            need(str(ex)=="registered_strip_evidence_expired","unexpected_rejection")
            records.append(dict(action="same_original_evidence",error=str(ex)))
            return
        raise ValueError("private_replay")

    old_public()
    old_private()
    fresh = server.handle_jsonrpc_message(first["tx"])["result"]
    new=json.loads(fresh["content"][0]["text"])
    need(not fresh["isError"] and new["photo_ref"]!=previous_photo and
         new["image_sha256"]==json.loads(first["text"])["image_sha256"], "no_new_photo")
    old_public()
    tx=copy.deepcopy(second["tx"])
    tx["params"]["arguments"]["query"]["photo_ref"]=new["photo_ref"]
    reply=server.handle_jsonrpc_message(tx)["result"]
    body=json.loads(reply["content"][0]["text"])
    need(not reply["isError"] and body["evidence_ref"]!=previous_evidence
         and body["evidence_sha256"]==live["evidence_sha256"],"no_new_point")
    old_private()
    hand=channel.handoff(body["evidence_ref"],session_id=sid,origin_xy_px=xy)
    need(digest(canonical(hand["observation"]))==live["evidence_sha256"] and
         hand["binding"]==live["binding"],"changed_evidence")
    channel.close()
    try:
        channel.evidence(body["evidence_ref"],session_id=sid,origin_xy_px=xy)
    except Unproved as ex:
        need(str(ex)=="registered_strip_evidence_expired","wrong_terminal_reason")
        records.append(dict(action="after_close",error=str(ex)))
    else:
        raise ValueError("after_close_proof_survived")
    metadata=dict(source=pin(old/"LIVE.json"),session_id=sid,pid=os.getpid(),nonce_scope=records,
        binding_sha256=live["binding_sha256"],evidence_sha256=live["evidence_sha256"],
        installed=authority, same_document_epoch=True, same_bytes=True, independent_session=True,
        new_point=True, retained_old_refs=0, simulated_captures=source.calls, blender_runs=0, writes=0,
        geometry_edit_authorized=False)
    print(json.dumps(put(output/"RESULT.json",metadata)))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"isolated")
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
