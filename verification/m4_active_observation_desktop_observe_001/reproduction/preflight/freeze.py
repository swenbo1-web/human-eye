"""Issue the one-slot admission only after actual client and relay qualification."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from custody import BATCH, ROOT, PLAN, CANDIDATE, SOURCE, need, read, pin, write, selected_paths

PRE=ROOT/'preflight'


def source_rows(value):
    if isinstance(value,dict):
        if {'path','bytes','sha256'}<=value.keys():
            yield {k:value[k] for k in ('path','bytes','sha256')}
        else:
            for row in value.values():
                yield from source_rows(row)
    elif isinstance(value,list):
        for row in value:
            yield from source_rows(row)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extra-input',action='append',type=Path,default=[])
    extra=parser.parse_args().extra_input
    need(ROOT.name==BATCH and not (ROOT/'slots/main').exists(),'the only formal slot is already reserved')
    assets=PRE/'fixture/ASSET_BINDING.json'
    result=PRE/'client_qualification_runtime/RESULT.json'
    checker=PRE/'INDEPENDENT_BOUNDARY.json'
    install=PRE/'install_custody/RESULT.json'
    fixture=read(assets)
    replay=read(result)
    custody=read(install)
    independent=read(checker)
    need(fixture['passed'] is True and fixture['save_count']==fixture['authoring_Blender_starts']==0,
         'only earlier read-only asset bytes may be used')
    need(custody['passed'] and custody['runtime_source_sha256']==SOURCE
         and custody['protected_desktop_before']==selected_paths(),
         'original installed candidate or desk has drifted')
    need((replay.get('passed') is True or replay.get('status')=='READY')
         and (independent.get('passed') is True or independent.get('status')=='READY'),
         'actual app-server or independent offline boundary did not qualify')
    inputs=[ROOT/'review/PLAN.md',assets,install,result,checker,Path(__file__),PRE/'custody.py',
            PRE/'bind_desktop_fixture.py',PRE/'fixture/TASK_ARGUMENTS.json', PRE/'client_qualification/RESULT.json',PRE/'client_qualification/app/STDERR.bin',PRE/'client_qualification_recovery/RESULT.json',PRE/'client_qualification_recovery/app/STDERR.bin', PRE/'client_qualification_final/RESULT.json',PRE/'client_qualification_final/app/calls/RAIL/RX.bin',PRE/'relay_startup_diagnosis/repeat_control/RESULT.json',PRE/'relay_stream_registry_control/RESULT.json',PRE/'relay_stream_registry_control.py',
            PRE/'desktop_observe_host.py',PRE/'desktop_observe_client.py',PRE/'mcp_stdio_relay.py',
            PRE/'desktop_boundary.py',PRE/'independent_desktop_observe.py',PRE/'native_peer_bootstrap/RESULT.json',
            *sorted((PRE/'native_peer').glob('*.py')),*extra]
    pinned={row['path']:row for row in (pin(p) for p in inputs)}
    for row in [*source_rows(fixture),*source_rows(custody)]:
        path=Path(row['path'])
        if path.is_file():
            actual=pin(path)
            need(actual==row,'declared earlier source pin changed '+path.name)
            pinned[actual['path']]=actual
    for result_pin in [*source_rows(replay),*source_rows(independent)]:
        path=Path(result_pin['path'])
        if path.is_file() and path.resolve().is_relative_to(PRE):
            actual=pin(path)
            need(actual==result_pin,'closed offline client proof differs')
            pinned[actual['path']]=actual
    dest=PRE/'FROZEN_FORMAL.json'
    value={'batch':BATCH,'stage':'formal','plan_git':PLAN,'candidate_commit':CANDIDATE,
           'runtime_source_sha256':SOURCE,'inputs':sorted(pinned.values(),key=lambda x:x['path']),
           'installation':pin(install),'asset_binding':pin(assets),
           'actual_qualification':pin(result),'independent_boundary':pin(checker),
           'public_tool':'human_eye_scene_observe','business_order':['RAIL_NATURAL','h13','h14'],
           'formal_Blender_max':1,'formal_calls_max':3,'models':0,'substitutions':0}
    write(dest,value)
    print(json.dumps(pin(dest)))


if __name__=='__main__':
    main()








