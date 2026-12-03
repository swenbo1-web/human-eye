"""Paired Blender measurements with fixed private releases and per-window occupancy records."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_bvh_live_051 import check, equivalent, installed, save, service_slot, sha


def load(path):
    return json.loads(path.read_bytes())


def identities(plan):
    arms={}
    for name,spec in plan['arms'].items():
        release=Path(spec['release'])
        entry,binding=installed(release)
        check(binding['identity']['source_sha256']==spec['source'] and sha(entry)==spec['entry'],'fixed install')
        files=binding['source_files']
        check(len(files)==147 and all(sha(Path(binding['site_packages'])/f['path'])==f['sha256'] for f in files),'147 installed sources')
        host=next(f['sha256'] for f in files if f['path']=='human_eye_plugin/blender_host.py')
        arms[name]=dict(release=release,host=host,source=spec['source'])
    return arms


def same(a,b,host_a,host_b):
    equivalent(a,b,nearest=a['result_kind']=='surface_nearest',host_sources=[host_a,host_b])
    check(a['coverage']==b['coverage'],'identical public coverage')


def other_runs():
    command = """Get-CimInstance Win32_Process -Filter "Name='blender.exe'" | ForEach-Object {
 if ($_.CommandLine -match 'HumanEye[\\/]runs[\\/]') { [string]$_.CommandLine }
}"""
    raw=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',command],
                       capture_output=True,check=True,timeout=15).stdout
    return [line.decode('utf8',errors='replace').replace('\\','/').lower() for line in raw.splitlines() if line]


@contextmanager
def monitored(root,path):
    marker=root.resolve().as_posix().lower()+'/'
    def sample():
        lines=other_runs()
        return dict(utc=datetime.now(timezone.utc).isoformat(),external=sum(marker not in line for line in lines))
    previous=sample()
    while previous['external']:
        time.sleep(3)
        previous=sample()
    records=[previous]
    stop=threading.Event()
    errors=[]
    def watch():
        try:
            while not stop.wait(2):
                records.append(sample())
        except Exception as e:
            errors.append(str(e))
    thread=threading.Thread(target=watch,daemon=True)
    thread.start()
    try:
        yield records
    finally:
        stop.set()
        thread.join()
        save(path/'occupancy.json',dict(samples=records,errors=errors))
        check(not errors,'occupancy sampling')


def fresh(native,slot,scene,mode,order,arms):
    answers,times={},{}
    for k in order:
        times[k],answers[k]=service_slot(arms[k]['release'],native,slot/k,scene,mode=='cold')
        for label,answer in answers[k].items():
            if label.endswith('_repeat'):
                check(dict(answer,trace_id=None)==dict(answers[k][label.replace('_repeat','_first')],trace_id=None),'warm equality')
    for label,a in answers['base'].items():
        same(a,answers['candidate'][label],arms['base']['host'],arms['candidate']['host'])
    return dict(times_ns=times,coverage={k:v['coverage'] for k,v in answers['candidate'].items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--modes',nargs='+',required=True)
    ns=parser.parse_args()
    root=ns.plan.resolve().parent
    plan=load(ns.plan)
    arms=identities(plan)
    native_file=Path(plan['helper'])
    blender=Path(plan['blender'])
    check(sha(native_file)==plan['helper_sha256'] and sha(blender)==plan['blender_sha256'],'native pins')
    spec=importlib.util.spec_from_file_location('ordered_native',native_file)
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    for case in plan['cases']:
        mode=case['mode']
        if mode not in ns.modes:
            continue
        scene=plan['scenes'][case['scene']]
        asset=Path(scene['asset'])
        check(sha(asset)==scene['asset_sha256'],'frozen asset')
        for i in range(case['rounds']):
            folder=root/'field'/case['name']/str(i+1)
            folder.mkdir(parents=True,exist_ok=True)
            if (folder/'accepted.json').exists():
                continue
            order=case.get('arms',['base','candidate'])
            if 'orders' in case:
                order=case['orders'][i%len(case['orders'])]
                check(len(order)==len(set(order)) and set(order)==set(arms),'planned arm order')
            elif i%2:
                order=list(reversed(order))
            attempt=1
            while True:
                slot=folder/f'attempt_{attempt:02d}'
                attempt+=1
                if slot.exists():
                    continue
                slot.mkdir()
                with monitored(root,slot) as records:
                    options={}
                    if mode in ('edit','scan_edit'):
                        patch=slot/'edit.json'
                        save(patch,dict(target_name=scene['focal'],vertices=[dict(index=0,co=[0.03125,0.0625,0.125])]))
                        options['qa_vertex_patch']=patch
                    elif mode=='display':
                        change=slot/'display.json'
                        save(change,{'1':"import bpy\nbpy.data.objects["+repr(scene['focal'])+"].hide_render = True"})
                        options['management_steps']=change
                    native=helper.NativeSession.start(blender=blender,asset=asset,workspace=slot/'native',condition='P',
                            deadline_ns=time.perf_counter_ns()+240_000_000_000,max_calls=96,
                            expected_asset_sha256=scene['asset_sha256'],**options)
                    try:
                        if mode in ('fresh','cold'):
                            row=fresh(native,slot,scene,mode,order,arms)
                        elif mode=='gc':
                            from bvh_ordered.resident import gc_window
                            row=gc_window(native,slot,scene,order,arms)
                        else:
                            from bvh_ordered.resident import run_window
                            row=run_window(native,slot,scene,case,order,arms,i)
                    finally:
                        closed=native.close()
                        check(closed['process_reaped'] and closed['exit_code']==0 and closed['source_file_unchanged'] and
                              closed['protected_files_unchanged'] and closed['error'] is None,'private Blender close')
                save(slot/'result.json',dict(**row,order=order,mode=mode,asset=scene['asset_sha256']))
                if not any(s['external'] for s in records):
                    save(folder/'accepted.json',dict(attempt=slot.name,result_sha256=sha(slot/'result.json')))
                    print(case['name'],i+1,flush=True)
                    break
                print(case['name'],i+1,'retained occupied window and repeating pair',flush=True)


if __name__=='__main__':
    main()
