"""Installed-baseline control dialogue only: no Blender or observation request."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import traceback

import runtime_prepare as runtime


def run(output=None):
    output=Path(output or runtime.RAW/'install/baseline_startup').resolve()
    assert output.is_relative_to(runtime.RAW.resolve())
    output.mkdir(parents=True,exist_ok=False)
    installation=runtime.prepare()
    config={'schema_version':'1.0','enabled':True,'observe_on_prompt':False,
        'project_root':str((runtime.RELEASE/'site-packages').resolve()),'state_file':str(output/'STATE.json'),
        'audit_file':str(output/'AUDIT.jsonl'),'request_budget_s':30.,
        'blender':{'host':'127.0.0.1','port':1,'timeout_s':.15},
        'expected_identity':runtime.expected_identity()}
    config_ref=runtime.save(output/'CONFIG.json',config)
    messages=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{
        'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'036-baseline-startup','version':'1'}}},
        {'jsonrpc':'2.0','method':'notifications/initialized'},
        {'jsonrpc':'2.0','id':2,'method':'tools/list'},{'jsonrpc':'2.0','id':3,'method':'ping'}]
    raw=b''.join(json.dumps(row,separators=(',',':')).encode()+b'\n' for row in messages)
    with (output/'STDIN.jsonl').open('xb') as stream:stream.write(raw)
    args=runtime.command(config_ref['path'],scoped=True)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PYTHON','HUMAN_EYE_'))}
    started,cpu=time.perf_counter_ns(),time.process_time_ns()
    process=subprocess.Popen(args,cwd=output,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    runtime.save(output/'SPAWN.json',{'pid':process.pid,'command':args,'started_ns':started})
    try:
        stdout,stderr=process.communicate(raw,timeout=45)
    except BaseException:
        if process.poll() is None:process.kill()
        stdout,stderr=process.communicate(timeout=10)
        (output/'STDOUT.jsonl').write_bytes(stdout);(output/'STDERR.txt').write_bytes(stderr)
        raise
    closed=time.perf_counter_ns()
    with (output/'STDOUT.jsonl').open('xb') as stream:stream.write(stdout)
    with (output/'STDERR.txt').open('xb') as stream:stream.write(stderr)
    runtime.save(output/'CLOSE.json',{'pid':process.pid,'exit_code':process.returncode,
        'wall_ns':closed-started,'method':'stdin EOF after fixed control dialogue','host_observations':0})
    assert process.returncode==0,stderr.decode('utf8',errors='replace')
    responses={row['id']:row for row in map(json.loads,stdout.splitlines())}
    assert responses.keys()=={1,2,3} and all('result' in row and 'error' not in row for row in responses.values())
    tools=responses[2]['result']['tools']
    observe=next(row for row in tools if row['name']=='human_eye_scene_observe')
    assert 'source_region_measurement' in json.dumps(observe)
    assert 'source_region_measurement_batch' not in json.dumps(observe)
    audit=[json.loads(line) for line in (output/'AUDIT.jsonl').read_bytes().splitlines() if line]
    identities=[row['runtime_identity'] for row in audit if 'runtime_identity' in row]
    assert identities and all(row['build_id']=='sha256:'+runtime.SOURCE_SHA
        and row['source_kind']=='installed_distribution'
        and row['implementation_revision']==runtime.expected_identity()['implementation_revision'] for row in identities)
    assert not (output/'STATE.json').exists()
    return runtime.save(output/'RESULT.json',{'status':'pass','cycle_id':'M6-036-POST032-PROFILE',
        'scope':'installed ordinary stdio initialize/tools-list/ping/EOF only; no host observation',
        'command':args,'configuration':config_ref,'verified_installation':installation,'pid':process.pid,
        'exit_code':process.returncode,'responses':sorted(responses),'tools':[row['name'] for row in tools],
        'source_sha256':runtime.SOURCE_SHA,'distribution_version':runtime.VERSION,'source_count':143,
        'source_region_measurement_advertised':True,'batch_mode_absent':True,
        'startup_audit_identity_scope':'published build_id/source_kind/implementation_revision; full143/version verified by actual identity-role receipt',
        'files':{name:runtime.artifact(output/name) for name in ('STDIN.jsonl','STDOUT.jsonl','STDERR.txt','AUDIT.jsonl')},
        'complete_control_dialogue_wall_ns':closed-started,'parent_CPU_ns':time.process_time_ns()-cpu,
        'timing_scope':'includes process creation and complete EOF exit; not a first-response latency estimate',
        'source':runtime.artifact(__file__),'Blender_started':False,'host_observations':0,'installation_modified':False})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(run(args.output)))
    except BaseException as error:
        output=Path(args.output or runtime.RAW/'install/baseline_startup').resolve()
        if output.exists() and not (output/'FAILURE.json').exists():
            runtime.save(output/'FAILURE.json',{'type':type(error).__name__,'error':str(error),
                'traceback':traceback.format_exc(),'source':runtime.artifact(__file__),'Blender_started':False})
        raise
