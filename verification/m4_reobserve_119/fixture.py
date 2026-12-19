"""Owned Blender test fixture for the 113 reads and one optional M4 ray batch.

All executable templates are assembled from the pinned installation before
the listener opens. Never compile or execute code received on the socket.
"""
import ast
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m4_m6_current_point_113"))
from joint_fixture import checked, encode, need, path_hash, put, serve, sha


def decode_batch(raw, key, source):
    obj = json.loads(raw)
    code = obj["params"]["code"]
    need(raw == encode(dict(type="execute_code", params=dict(code=code))), "envelope")
    lines = code.split("\n")
    header = lines[1]
    lines[1] = "_request = _owner_request"
    need(sha("\n".join(lines).encode()) == key, "untrusted_template")
    prefix = "_request = _json.loads("
    need(header.startswith(prefix) and header.endswith(")") and len(header)<8192, "invalid_request")
    literal = ast.literal_eval(header[len(prefix):-1])
    req = json.loads(literal)
    need(header == prefix + repr(encode(req).decode("ascii"))+")" and
         set(req) == {"command","params","id"} and req["command"] == "reobserve_registered_trace"
         and re.fullmatch("[0-9a-f]{32}",req["id"]), "invalid_command")
    params = req["params"]
    need(set(params) == {"document_path_sha256","binding_sha256","rays","deadline_ns"}
         and params["document_path_sha256"] == path_hash(source)
         and re.fullmatch("[0-9a-f]{64}",params["binding_sha256"])
         and len(params["rays"]) in (8,11,14,17), "wrong_source_or_cost")
    return req


def last_read(conn, program, key, root, source, bpy):
    conn.settimeout(6)
    raw = bytearray()
    while True:
        chunk = conn.recv(16384)
        need(chunk and len(raw)+len(chunk) <= 16384,"too_large")
        raw.extend(chunk)
        if chunk.endswith(b"}"):
            try:
                json.loads(raw)
            except ValueError:
                continue
            break
    req = decode_batch(raw,key,source["path"])
    start = time.perf_counter_ns()
    need(start < req["params"]["deadline_ns"] <= start+5_000_000_000, "bad_deadline")
    folder = root/"followup"
    folder.mkdir()
    (folder/"TX.bin").write_bytes(raw)
    output = StringIO()
    with redirect_stdout(output):
        exec(program, {"bpy":bpy,"_owner_request":req})
    body = output.getvalue()
    parsed = json.loads(body.removeprefix("HUMAN_EYE_BLENDER_MCP:"))
    need(parsed["id"] == req["id"] and parsed["protocol_version"] == "1.0","bad_response")
    reply = encode(dict(status="success",result=dict(executed=True,result=body)))
    (folder/"RX.bin").write_bytes(reply)
    conn.sendall(reply)
    put(folder/"SENT.json",dict(template=key,tx_bytes=len(raw),tx_sha256=sha(raw),
        rx_bytes=len(reply),rx_sha256=sha(reply),elapsed_ns=time.perf_counter_ns()-start,
        ok="result" in parsed))


def main(root):
    import bpy
    plan = json.loads((root/"PLAN.json").read_bytes())
    checked(plan["base_fixture"])
    checked(plan["fixture"])
    source = plan["current"]
    checked(source)
    prefs = bpy.context.preferences.filepaths
    prefs.use_auto_save_temporary_files = False

    def load():
        bpy.ops.wm.open_mainfile(filepath=source["path"],load_ui=False,use_scripts=False)

    def status():
        scene = bpy.context.scene
        obj = scene.objects[plan["spec"]["current_reference"]["object_name"]]
        need(source["path"] == bpy.data.filepath and not bpy.data.is_dirty, "changed_file")
        return dict(pid=os.getpid(),file=bpy.data.filepath,frame=[scene.frame_current,scene.frame_subframe],
                    camera=scene.camera.name,scene=scene.session_uid,obj=obj.session_uid,
                    mesh=obj.data.session_uid,triangles=len(obj.data.loop_triangles),
                    auto_save=prefs.use_auto_save_temporary_files,dirty=bpy.data.is_dirty)

    load()
    programs, known = {}, {}
    for item in plan["templates"]:
        raw = checked(item["pin"])
        key = sha(raw)
        known[key] = (item["command"], item["warm"])
        programs[key] = compile(raw,item["pin"]["path"],"exec",dont_inherit=True)
    raw = checked(plan["extra"])
    extra, key = compile(raw,"<installed-119>","exec",dont_inherit=True),sha(raw)
    need(key not in known and len(known)==4,"templates")
    before = status()
    put(root/"BEFORE.json", before)
    count = 0
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1",0))
        sock.settimeout(.05)
        sock.listen(1)
        stop = time.monotonic()+90
        put(root/"SETUP.tmp",dict(pid=os.getpid(),port=sock.getsockname()[1]))
        (root/"SETUP.tmp").rename(root/"READY.json")
        while not (root/"FINISH").exists():
            need(time.monotonic() < stop,"expired")
            try:
                conn, peer = sock.accept()
            except socket.timeout:
                continue
            with conn:
                count += 1
                need(count<=16 and peer[0]=="127.0.0.1","over_budget")
                if count<=15:
                    serve(conn,count,plan["spec"],known,programs,root,bpy)
                else:
                    need(status()==before,"precheck")
                    if plan["reload"]:
                        # Deliberately leave the external owner's token alone
                        # to challenge the independent resident binding check.
                        load()
                        put(root/"REOPENED.json",status())
                    last_read(conn,extra,key,root,source,bpy)
    checked(source)
    after = status()
    if plan["reload"]:
        need(after==json.loads((root/"REOPENED.json").read_bytes()) and before["mesh"]!=after["mesh"],
             "not_reopened")
    else:
        need(before==after,"changed_scene")
    put(root/"AFTER.json",dict(after, requests=count))


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
