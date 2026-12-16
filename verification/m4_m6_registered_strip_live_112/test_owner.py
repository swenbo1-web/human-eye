"""Negative controls against the installed owner entry. No Blender or external traffic."""
import json
from pathlib import Path
import select
import socket
import subprocess
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import binding
from reader import pin, verified, canonical, read, need, put


def check(root):
    pins={}
    for name in ("owner","owner_micro"):
        spec=pin(root/name/"BINDING.json")
        data=read(spec)
        expected=binding(**{k:data[k] for k in ("registration","pair","contract","reader",
                                                 "installation","object_name","python")})
        need(expected==data,"binding_regeneration")
        pins[name]=spec
    owner=pins["owner"]
    p=read(owner)
    primary=root/"inputs/nasal/ACTIVE.blend"
    alternative=root/"inputs/g010/ACTIVE.blend"
    valid=b'{"origin_xy_px":[985,610]}'
    cases=[
        ("wrong_binding",valid,"wrong_release"),
        ("extra_path",b'{"origin_xy_px":[985,610],"path":"other.blend"}',"coordinate_only"),
        ("extra_authority",b'{"origin_xy_px":[985,610],"geometry_edit_authorized":true}',"coordinate_only"),
        ("caller_port",b'{"origin_xy_px":[985,610],"port":8000}',"coordinate_only"),
        ("boolean",b'{"origin_xy_px":[true,610]}',"invalid_coordinate"),
        ("negative",b'{"origin_xy_px":[-0.01,610]}',"invalid_coordinate"),
        ("outside",b'{"origin_xy_px":[985,1440]}',"invalid_coordinate"),
        ("duplicate",b'{"origin_xy_px":[985,600],"origin_xy_px":[985,610]}',"duplicate_key"),
        ("nonfinite",b'{"origin_xy_px":[985,1e900]}',"invalid_coordinate"),
        ("arbitrary_ref",b'{"origin_xy_px":[985,610],"photo_ref":"old"}',"coordinate_only"),
        ("wrong_source",valid,"wrong_live_copy"),
    ]
    folder=root/"postflight"/"owner_controls"
    folder.mkdir()
    rows=[]
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as reserved:
        reserved.bind(("127.0.0.1",0))
        reserved.listen(1)
        for label,raw,reason in cases:
            expected=owner["sha256"] if label!="wrong_binding" else "0"*64
            src=alternative if label=="wrong_source" else primary
            cmd=[sys.executable,"-IB",str(verified(p["reader"])),"--binding-sha256",expected,
                 "--current-file",str(src),"--out",str(folder/label),"--port",str(reserved.getsockname()[1])]
            result=subprocess.run(cmd,cwd=folder,capture_output=True,input=raw,timeout=25)
            need(not select.select([reserved],[],[],0.)[0],"unexpected_tcp")
            actual=json.loads(result.stderr)
            need(result.returncode==1 and result.stdout==b"" and actual==dict(
                rejected=reason,writes=0,geometry_edit_authorized=False),"unexpected_outcome_"+label)
            need(not (folder/label/"SEAL.json").exists(),"unexpected_seal")
            rows.append(dict(name=label,stdin=raw.decode(),rc=result.returncode,stderr=actual,
                             tcp_connected=False))
    print(put(folder/"RESULT.json",dict(inputs=pins,controls=rows,blender_runs=0,models=0)))


if __name__=="__main__":
    check(Path(sys.argv[1]))
