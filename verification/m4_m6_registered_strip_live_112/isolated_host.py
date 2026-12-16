"""Dedicated background Blender for the verification suite.

The listener only recognizes two pinned read-only templates. No text from a
socket is executed. Controlled scene changes come solely from the local
verification plan, in memory, with no operator data written.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import sys
import time

import bpy

sys.dont_write_bytecode = True


def need(ok, why):
    if not ok:
        raise ValueError(why)


def save(p, data):
    with p.open("xb") as stream:
        stream.write(data if type(data) is bytes else json.dumps(data,allow_nan=False).encode("ascii"))


def announce(p, data):
    temporary = p.with_suffix(".tmp")
    save(temporary, data)
    temporary.rename(p)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(pin):
    p = Path(pin["path"])
    need(p.stat().st_size == pin["bytes"] and digest(p.read_bytes())==pin["sha256"],"local source changed")
    return p


def fresh(pin):
    source = verify(pin)
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
    need(Path(bpy.data.filepath).resolve()==source.resolve() and not bpy.data.is_dirty, "unexpected active file")


def status():
    s = bpy.context.scene
    return dict(pid=os.getpid(), source=bpy.data.filepath, dirty=bpy.data.is_dirty,
                camera=s.camera.name if s.camera else None, frame=s.frame_current,
                active_meshes=[o.name for o in s.objects if o.type=="MESH"])


def control(name, plan):
    if name=="finish":
        return
    if name=="reopen":
        fresh(plan["current"])
    elif name=="different":
        fresh(plan["other"])
    elif name=="camera":
        bpy.context.scene.camera.data.shift_x = .015
    elif name=="mesh":
        obj, = [o for o in bpy.context.scene.objects if o.type=="MESH"]
        obj.data.vertices[1].co.z += .001
        obj.data.update()
    elif name=="foreground":
        # A real front-facing mesh blocker, closer to the front camera.
        cam = bpy.context.scene.camera
        z = -.05
        m = bpy.data.meshes.new("Local foreground control")
        m.from_pydata([(-.09,-.09,z),(.09,-.09,z),(.09,.09,z),(-.09,.09,z)],[],[(0,1,2),(0,2,3)])
        m.update()
        o = bpy.data.objects.new("Local foreground",m)
        bpy.context.scene.collection.objects.link(o)
        o.matrix_world = cam.matrix_world.copy()
    else:
        raise ValueError("unknown fixed control")
    bpy.context.view_layer.update()


def decode(raw, plan):
    outer = json.loads(raw)
    code = outer["params"]["code"]
    need(outer=={"type":"execute_code","params":{"code":code}}, "unexpected outer envelope")
    lines = code.split("\n")
    head = "_request = _json.loads('"
    need(lines[1].startswith(head) and lines[1].endswith("')") and len(lines[1])<=650,"wrong header")
    body = lines[1][len(head):-2]
    req = json.loads(body)
    need(set(req)=={"id","command","params"} and re.fullmatch("[0-9a-f]{32}",req["id"]),"bad request")
    need(lines[1]==head+json.dumps(req, separators=(",",":"))+"')", "unexpected serialization")
    command = req["command"]
    lines[1] = "<request>"
    key = digest("\n".join(lines).encode("utf8"))
    need(key in plan["templates"] and plan["templates"][key]["command"]==command, "wrong template")
    params = req["params"]
    now = time.perf_counter_ns()
    need(type(params["deadline_ns"]) is int and now < params["deadline_ns"] <= now+30_000_000_000,
         "request expired")
    if command=="capture_registered_strip_state":
        need(set(params)=={"document_path_sha256","deadline_ns"} and
             re.fullmatch("[0-9a-f]{64}",params["document_path_sha256"]), "invalid recheck")
    else:
        need(command=="render_native_appearance" and
             (set(params)=={"deadline_ns"} or
              (set(params)=={"deadline_ns","pose_history"} and params["pose_history"] is True)),
              "not a permitted read")
    return req, key


def serve_one(conn, root, plan, host):
    start = time.perf_counter_ns()
    raw = bytearray()
    conn.settimeout(5)
    while True:
        part = conn.recv(65536)
        need(part and len(raw)+len(part)<=524288,"truncated or oversized request")
        raw.extend(part)
        if raw[-1:]==b"}":
            try:
                json.loads(raw)
                break
            except ValueError:
                pass
    raw = bytes(raw)
    req,key = decode(raw,plan)
    command = req["command"]
    tx_hash = digest(raw)
    # Only the dynamic line differs on subsequent requests. Preserve a full
    # first template followed by losslessly reconstructible receipt records.
    template = root.parent / ("template-"+key+".bin")
    if not template.exists():
        save(template,raw)
    root.mkdir()
    save(root/"REQUEST.json",req)
    item = dict(id=req["id"],protocol_version="1.0")
    called = time.perf_counter_ns()
    try:
        if command=="capture_registered_strip_state":
            item["result"]=host.capture_registered_strip_state(**req["params"])
        else:
            item["result"]=host.render_native_appearance(**req["params"])
    except Exception as exc:
        item["error"]=dict(type=type(exc).__name__,message=str(exc)[:2000],mutation_uncertain=False)
    done = time.perf_counter_ns()
    body = "HUMAN_EYE_BLENDER_MCP:"+json.dumps(item,allow_nan=False,separators=(",",":"))+"\n"
    rx = json.dumps({"status":"success","result":{"executed":True,"result":body}},
                    allow_nan=False,separators=(",",":")).encode("ascii")
    save(root/"REPLY.bin",rx)
    conn.sendall(rx)
    save(root/"SENT.json",dict(start_ns=start,called_ns=called,done_ns=done,finish_ns=time.perf_counter_ns(),
         tx_bytes=len(raw),tx_sha256=tx_hash,rx_bytes=len(rx),rx_sha256=digest(rx),
         template=key,command=command,success="error" not in item))


def run(root):
    plan = json.loads((root/"PLAN.json").read_bytes())
    bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
    fresh(plan["current"])
    module=runpy.run_path(str(verify(plan["host"])))
    host=module["BlenderSceneHost"](bpy_module=bpy,execution_metadata=True,identity_metadata=True)
    folder=root/"tcp"
    folder.mkdir()
    n = step = 0
    limit=time.perf_counter()+180
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1",0))
        listener.settimeout(.045)
        listener.listen(1)
        announce(root/"READY.json",dict(status(),port=listener.getsockname()[1]))
        while True:
            need(time.perf_counter()<limit and n<=150 and step<30,"local run limit")
            op=root/("CTRL_%02d.json"%step)
            if op.exists():
                action=json.loads(op.read_bytes())
                need(action in plan["controls"],"unexpected operator action")
                control(action,plan)
                announce(root/("ACK_%02d.json"%step),dict(status(),operation=action,requests=n))
                step+=1
                if action=="finish":
                    break
                continue
            try:
                conn,peer=listener.accept()
            except socket.timeout:
                continue
            with conn:
                need(peer[0]=="127.0.0.1","not local")
                n+=1
                serve_one(conn,folder/("%03d"%n),plan,host)
    verify(plan["current"])
    verify(plan["other"])
    save(root/"FINISH.json",dict(status(),requests=n,controls=step,scene_writes=0))


if __name__=="__main__":
    run(Path(sys.argv[sys.argv.index("--")+1]))
