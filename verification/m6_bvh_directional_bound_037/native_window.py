"""037 native-only scheduling evidence; no Blender process starts here."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

RAW=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native').resolve()


def artifact(path):
    path=Path(path).resolve(strict=True);raw=path.read_bytes()
    return {'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}


def process_check():
    script="@(Get-CimInstance Win32_Process -Filter \"Name='blender.exe'\" | ForEach-Object { [pscustomobject]@{pid=[int]$_.ProcessId;parent=[int]$_.ParentProcessId;command=$_.CommandLine;image=$_.ExecutablePath;creation=$_.CreationDate.ToUniversalTime().ToString('o')} }) | ConvertTo-Json -Compress"
    raw=subprocess.check_output(['powershell.exe','-NoProfile','-Command',script],encoding='utf8')
    rows=json.loads(raw) if raw.strip() else []
    if isinstance(rows,dict):rows=[rows]
    pattern=re.compile(r'm4_source_region_live|m4_surface_scan_compact|m4_active_observation.*qualification|m4_visual|M6-036-POST032-PROFILE|m6_scoped_batch_entry_035|m6_same_frame_scoped_batch_034|m6_bvh_work_credit_031|b32g-hook-001|m6_bvh_directional_bound_037|M6-037-BVH-DIRECTIONAL-BOUND',re.I)
    return {'checked_unix_s':time.time(),'all_Blender':rows,
        'conflicting_processes':[row for row in rows if pattern.search(row.get('command') or '')]}


def freeze(peer_path,output):
    peer_path=Path(peer_path).resolve(strict=True);output=Path(output).resolve()
    assert peer_path.is_relative_to(RAW) and output.is_relative_to(RAW)
    peer=json.loads(peer_path.read_bytes());poll=peer['polls'][0]
    assert peer['wake']['reason']=='inactiveStatus'
    assert poll['thread']['id']=='01a15a65-561c-7420-bc32-2fb6fd7dba41'
    assert poll['thread']['status']['type'] in ('idle','notLoaded') and poll['latestTurn']['status']=='completed'
    check=process_check();assert not check['conflicting_processes'],check
    value={'status':'available','cycle_id':'M6-037-BVH-DIRECTIONAL-BOUND',
        'checked_unix_s':time.time(),'peer':artifact(peer_path),'explicit_peer_status':poll['thread']['status']['type'],
        'peer_latest_turn':poll['latestTurn']['status'],'process_check':check,'scope':'native offline save/readback QA only'}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf8') as stream:json.dump(value,stream,indent=2);stream.write('\n')
    return artifact(output)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('peer',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    print(json.dumps(freeze(a.peer,a.output)))
