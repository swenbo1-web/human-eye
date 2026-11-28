"""One frozen ordinary serial F service and one private diagnostic service per family."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
VER=HERE.parents[1]
RAW=Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/serial')
OLD=RAW.parents[1]/'M6-049-R3-FINAL-REPLACEMENT'
ROOT041=RAW.parents[1]/'M6-041-KERNEL-HOOK'
CYCLE='M6-R3-PAIR-PARALLEL-001'
PLAN=RAW/'PLAN_02.json'
NOW=time.perf_counter_ns

def read(p):return json.loads(Path(p).read_bytes())
def pin(p):
    p=Path(p).resolve(strict=True)
    with p.open('rb')as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha)
def need(ok,msg):
    if not ok:raise ValueError('pair_serial_'+msg)
def check(r):need(pin(r['path'])==r,'source_changed:'+r['path']);return Path(r['path'])
def dump(p,x):
    p=Path(p).resolve();need(p.is_relative_to(RAW.resolve()),'output_scope');p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
    return pin(p)
def load(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
def binary(v):
    if type(v)is float:return {'f64':v.hex()}
    if isinstance(v,list):return [binary(x)for x in v]
    if isinstance(v,dict):return {k:binary(x)for k,x in v.items()}
    return v
def geometry(v):return binary({k:x for k,x in v.items()if k not in ('trace_id','binding')})

def api():
    s1=load('_pair_original041',ROOT041/'s1/s1.py');gui,svc=s1.api();gui.PRIVATE=RAW;gui.CYCLE=svc.CYCLE=CYCLE
    gui.ASSET_SHAS={pin(s1.ASSETS[n])['sha256']:n for n in ('G508','D48','Yanyite')}
    windows=load('_pair_windows',VER/'m6_r3_final_replacement_049/g60_b02/g60_windows.py')
    ym=load('_pair_yanyite',VER/'m6_r3_final_replacement_049/yanyite/run.py');ym.RAW=RAW;ym.CYCLE=CYCLE;ym.dump=dump
    sys.path.insert(0,str(VER/'m6_r3_final_replacement_049/g60_b02'))
    from client import client_class
    return s1,gui,svc,windows,ym,client_class

def arm(r):
    b=read(check(r['binding']));result=dict(r)
    for row in b['source_files']:need(pin(Path(r['site_packages'])/row['path'])['sha256']==row['sha256'],'runtime_source')
    result.update(source_file_count=145,source_count=145);return result

def prepare():
    s1,gui,svc,windows,ym,cc=api();old=read(OLD/'spots/PLAN.json');yp=read(OLD/'yanyite/PLAN.json');f=read(OLD/'candidate/PINS.json')
    diag=read(RAW/'DIAGNOSTIC_BUILD.json');official=arm(dict(f['arm'],binding=f['binding']));diagnostic=arm(diag['arm'])
    rebound=[]
    def rebind(ref):
        actual=pin(ref['path']);need((actual['sha256'],actual['bytes'])==(ref['sha256'],ref['bytes']),'rebound_source_bytes')
        if actual!=ref:rebound.append(dict(old=ref,current=actual,reason='canonical path changed by existing C-to-D worktree junction; bytes unchanged'))
        return actual
    support={k:rebind(r)for k,r in old['support'].items()}
    expected={n:old['previous'][n]for n in ('G508','D48')}
    cases={}
    for name in ('G508','D48'):
        seq=['nearest','nearest_warm','scan']if name=='G508'else['nearest','nearest_warm']
        cases[name]=dict(asset=rebind(old['assets'][name]),requests={k:old['requests'][name][k]for k in seq},steps=seq,
            old_slot=expected[name],frame=1,subframe=0.0,scale=1.0)
    cases['Yanyite']=dict(asset=rebind(yp['asset']),requests={'high_first':yp['requests']['high'],'high_repeat':yp['requests']['high'],
        'low_first':yp['requests']['low'],'low_repeat':yp['requests']['low']},steps=['high_first','high_repeat','low_first','low_repeat'],
        expected_snapshot=yp['expected'],frame=yp['frame'],subframe=yp['subframe'],scale=yp['scale'],old_plan=pin(OLD/'yanyite/PLAN.json'))
    refs=[*HERE.glob('*.py'),ROOT041/'s1/s1.py',VER/'m6_post032_profile_036/gui.py',VER/'m6_post032_profile_036/gui_worker.py',
        VER/'m6_post032_profile_036/snapshot.py',VER/'m6_post032_profile_036/run.py',VER/'m6_bounded_surface_scan_027/driver.py',
        VER/'m6_bvh_entry_qualification_024/entry.py',VER/'m6_r3_final_replacement_049/g60_b02/client.py',
        VER/'m6_r3_final_replacement_049/g60_b02/g60_windows.py',VER/'m6_r3_final_replacement_049/yanyite/run.py']
    data=dict(schema='m6-r3-pair-parallel-serial-plan-v1',cycle_id=CYCLE,contract='0aba514da0941c179078d7e894cf7979e60a52a7',
        official_F=pin(OLD/'candidate/PINS.json'),official_wheel=f['wheel'],diagnostic_build=pin(RAW/'DIAGNOSTIC_BUILD.json'),
        arms={'untouched':official,'diagnostic':diagnostic},cases=cases,support=support,sources=[pin(p)for p in refs],
        canonical_path_rebindings=rebound,initial_prelaunch_refusal=pin(RAW/'PLAN.json'),
        order=['G508','D48','Yanyite'],arm_order=['untouched','diagnostic'],expected=dict(GUI=3,services=6,business_reads=18),
        primary='each actual ordinary request first write through complete business decode; chain first through last also retained',
        diagnostic='Only private copy terminal best_pair callback and outer function timers; unchanged args/Work/deadlines; EOF-only pair array/result serialization',
        representative_sampling='one first-phase untouched+diagnostic pair per family; descriptive perturbation, not six-group benefit claim',
        request_budget_s=30,Blender_mode='ordinary private GUI and unmodified add-on, isolated private loopback; no production callback',
        local_note='Exact049 high+low requests, consecutive natural repeat within each fresh service; no edit in this first-phase light control',
        warm='actual original cache state/results observed, never replaced with synthetic hit or kernel-zero assumption')
    print(dump(PLAN,data),flush=True)

def current():
    p=read(PLAN)
    for r in (*p['sources'],*p['support'].values(),p['official_F'],p['official_wheel'],p['diagnostic_build']):check(r)
    for a in p['arms'].values():need(arm(a)==a,'arm_unchanged')
    for c in p['cases'].values():check(c['asset'])
    return p

def close_normal(client,rec):
    code=client.close();client.mark('close_readback_begin');raw=(client.folder/'CLOSE.json').read_bytes();rec['close']=json.loads(raw)
    client.read_bytes['close_readback']=[len(raw)];client.mark('close_readback_end');client.mark('client_end')
    rec['lifecycle']=client.lifecycle();need(code==0 and rec['close']['method']=='eof'and rec['lifecycle']['valid'],'normal_EOF')

def cell(folder,host,family,which,plan,apis):
    s1,gui,svc,windows,ym,cc=apis;folder.mkdir();rec=dict(family=family,arm=which,rows=[],errors=[],started_ns=NOW());client=None
    a=plan['arms'][which]
    try:
        if family=='Yanyite':client=ym.begin_client(folder/'client',host,a,svc,windows,rec)
        else:
            client=cc(svc)(folder/'client',host,a);client.launch();client.open('G60');rec.update(product_pid=client.server_pid,wrapper_pid=client.worker.pid)
        rec['product_before']=svc.transport.counters(client.server_pid)
        if family!='Yanyite':client.mark('before_first_observe')
        for label in plan['cases'][family]['steps']:
            rpc=client.observe(plan['cases'][family]['requests'][label]);end=NOW();rpc.update(label=label,body_decoded_ns=end,business_ns=end-rpc['timing']['started_ns']);rec['rows'].append(rpc)
        if family!='Yanyite':client.mark('last_business_decode')
        rec['product_after']=svc.transport.counters(client.server_pid)
    except BaseException:rec['errors'].append(traceback.format_exc())
    finally:
        try:
            if client is not None:
                if family=='Yanyite':ym.end_client(rec,svc,windows)
                elif client.worker is not None:close_normal(client,rec)
        except BaseException:rec['errors'].append('EOF:'+traceback.format_exc())
    if client is not None and client.worker is not None:
        try:
            for r in rec['rows']:
                r['telemetry']=s1.brief_trace(client,r)
                need(not r['tool_error']and r['rpc_error']is None,'ordinary_tool_result')
                if family in ('G508','D48'):
                    old={x['label']:x for x in read(plan['cases'][family]['old_slot']['path'])['rows']}
                    need(geometry(r['result'])==geometry(old[r['label']]['value']),'historical_public_fields')
            if which=='diagnostic':
                bundle=folder/'client/DIAGNOSTIC/PAIR_BUNDLE.json';rec['pair_bundle']=pin(bundle)
                feed=read(bundle);need(not feed['errors'],'diagnostic_closure')
                for task in feed['tasks']:
                    hits=[r['label']for r in rec['rows']if r['timing']['started_ns']<=task['start_ns']<=task['end_ns']<=r['body_decoded_ns']]
                    need(len(hits)==1,'task_request_correlation');task['request_label']=hits[0]
                # Separate supplement, never change the original adapter feed.
                print('PAIR_FEED',family,dump(folder/'CORRELATED_PAIR_BUNDLE.json',dict(feed,original_adapter_feed=rec['pair_bundle'],requests=plan['cases'][family]['requests'])),flush=True)
        except BaseException:rec['errors'].append('audit:'+traceback.format_exc())
    if rec['rows']:
        rec['business_chain_ns']=rec['rows'][-1]['body_decoded_ns']-rec['rows'][0]['timing']['started_ns']
    rec.update(ended_ns=NOW(),valid=not rec['errors']and len(rec['rows'])==len(plan['cases'][family]['steps']))
    dump(folder/'CELL.json',rec);print(family,which,rec['valid'],flush=True);return rec

def run(window):
    plan=current();apis=api();s1,gui,svc,*_=apis;win=read(window);need(win['cycle_id']==CYCLE and win['status']=='available'and win.get('token'),'exclusive_window')
    out=RAW/'attempt_001';out.mkdir();dump(out/'WINDOW.json',win);groups={}
    for family in plan['order']:
        folder=out/family;folder.mkdir();host=None;rec=dict(family=family,started_ns=NOW(),cells={},errors=[])
        try:
            host=gui.Owned(folder/'native',plan['cases'][family]['asset'],plan['support'],win);rec['host_pid']=host.pid
            before=s1.loadsnap(host,'BEFORE',folder);need(s1.check_input(family,before,svc),'actual_frozen_source')
            for which in plan['arm_order']:rec['cells'][which]=cell(folder/which,host,family,which,plan,apis)
            for label in plan['cases'][family]['steps']:
                u,d=[next(r for r in rec['cells'][a]['rows']if r['label']==label)for a in plan['arm_order']]
                need(geometry(u['result'])==geometry(d['result']),'same_host_untouched_diagnostic_geometry')
            after=s1.loadsnap(host,'AFTER',folder);need(s1.geokey(before)==s1.geokey(after),'native_scene_preserved')
        except BaseException:rec['errors'].append(traceback.format_exc())
        finally:
            if host is not None:
                try:rec['close']=host.close();need(rec['close']['status']=='pass'and rec['close']['forced']is None,'normal_GUI_close')
                except BaseException:rec['errors'].append('GUI:'+traceback.format_exc())
        rec.update(ended_ns=NOW(),valid=not rec['errors']and len(rec['cells'])==2 and all(c['valid']for c in rec['cells'].values()))
        dump(folder/'GROUP.json',rec);groups[family]=rec
    result=dict(schema='pair-parallel-serial-result-v1',status='pass'if all(g['valid']for g in groups.values())else'failed',plan=pin(PLAN),groups={n:pin(out/n/'GROUP.json')for n in groups},
        pair_feeds={n:pin(out/n/'diagnostic/CORRELATED_PAIR_BUNDLE.json')for n in groups if(out/n/'diagnostic/CORRELATED_PAIR_BUNDLE.json').exists()},
        no_parallel_workers=True,production_touched=False)
    print(dump(out/'RESULTS.json',result),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('prepare','run'));p.add_argument('--window',type=Path);a=p.parse_args()
    prepare()if a.mode=='prepare'else run(a.window)
