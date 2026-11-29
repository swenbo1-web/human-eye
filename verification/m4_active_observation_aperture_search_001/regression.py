"""Replay signed aperture failures and previously admitted suites through the installed MCP."""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
BASE='2ee61e9a49f59958dc5da006af297087eac331af62df08686b3e0c47e8d886c9'
PRIORS={
    'RAW':('ORIGINAL_RUNTIME','RAW_INDEX','30c88aadd85a7f4aa2e8dba98e0f18f41d61ae83d0a4367ab8b117cd4de38f22',
           'e04bcc1cf7e4bd1eb6f01aa373b9f98228dfa8207880fb7726719ba748f5bf27'),
    'ADMIN':('INDEPENDENT_RUNTIME','INDEPENDENT_INDEX','4cf38d1d2bdccc41bf9106d7012ab0dbc39817005a9dbd559ddcd65b95af92fe',
             '254f84cc07e3c13f10113de5d0c128c0366655f5b20fd4389f71164ed4c117a0')
}
SIZES={'historical_107':(107,83),'independent_63':(63,44),'density_5':(5,5),'prior_holdout_8':(8,6),
       'surface_4':(4,4),'revealed_4':(4,2),'native_source_3':(3,0)}
TARGET_OPEN=('w01','hole_open')
CLOSED=('w03','hole_filled','closed_self')
GAPS={'historical_107':('s03','s15','t08'),'independent_63':('h05','h09','h13')}
PREFIX='HUMAN_EYE_BLENDER_MCP:'


def sha(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def preceding(root):
    prior=root.parent/PREVIOUS
    source=prior/'postflight/frozen_sources/verification/m4_active_observation_tessellated_occlusion_001/regression.py'
    assert sha(source.read_bytes())=='32651fed249582bc084e2f9d4d9bef6f50e910ed63f9671afd5fe5717bc1416f'
    spec=importlib.util.spec_from_file_location('original_tessellation_test',source)
    tool=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    _,dense,worker=tool.preceding(prior)
    return prior,dense,worker


def audited(prior,alias,tools,load):
    name,index,zsha,isha=PRIORS[alias]
    directory=prior/'sealed'
    with (directory/f'{name}.zip').open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==zsha
    raw=(directory/f'{index}.json').read_bytes()
    assert sha(raw)==isha
    with ZipFile(directory/f'{name}.zip') as z:
        idx=json.loads(raw)['members']
        return load(lambda name:tools.fetch(prior,z,idx,name))


def historical(get,tools,prior):
    path='preflight/installed_regression_final'
    data=json.loads(get(f'{path}/RESULT.json'))
    assert data['passed'] and data['source']['B']==BASE and set(data['suites'])==set(list(SIZES)[:5])
    suites={}
    for group,rows in data['suites'].items():
        selected={}
        for key,pair in rows.items():
            old=pair['B']
            stem=f'{path}/{group}/{key}/B'
            cap=get(stem+'/CAPTURE.json')
            assert sha(cap)==old['capture_sha256']
            tx=json.loads(get(stem+'/TX.bin').splitlines()[1])
            rx=json.loads(get(stem+'/RX.bin').splitlines()[1])
            pieces=json.loads(get(stem+'/WORK.json'))['producer']
            failed=old['status']=='error'
            assert tx['id']==rx['id'] and rx['result']['isError']==failed and len(pieces)==int(not failed)
            prod=pieces[0] if pieces else None
            if prod:
                tools.original_frames(prior,get,prod)
            selected[key]=(cap,tx,prod,old['status'],old['pixels'],old['visible_truth'],old['group'],old['error'],old['actual_rasters'])
        suites[group]=selected
    return suites


def sealed_disclosed(get,tools,prior,admission):
    p='review/admin/qualified'
    index=get(p+'/holdout_inputs/INDEX.json')
    assert sha(index)=='f26a25db1a080f19f64fe24b92727ee1690820faade6821811b53723b3df56a3'
    assert sha(get('review/admin/APERTURE_REVIEW.json'))==admission['known_open_and_fill_rays']
    assert sha(get('review/admin/OUTLINE_DIAGNOSTIC.json'))==admission['labelled_geometry_counterfactual']
    truth=json.loads(get(p+'/BASELINE.json'))
    out={}
    for key,row in json.loads(index).items():
        assert key in ('w01','w02','w03','w04')
        src=get(f'{p}/holdout_inputs/{key}.json')
        assert sha(src)==row['sha256']==admission['disclosed_native_and_blind_inputs'][key]
        cap=json.loads(src)
        where=f'{p}/holdout_runs/B/{key}'
        parts={name:get(f'{where}/{name}') for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
        tx,rx,prod=map(json.loads,parts.values())
        assert tx['id']==rx['id'] and not rx['result']['isError'] and tx['params']['arguments']==cap['arguments']
        tools.original_frames(prior,get,prod)
        target=truth[key]
        pixels=prod['facts']['focus']['sample']['selected_surface_pixels']
        assert prod['status']==target['status'] and pixels==target['pixels']
        out[key]=(json.dumps(cap['capture'],separators=(',',':'),allow_nan=False).encode(),
                  tx,prod,prod['status'],pixels,not target['closed'],'revealed_4',None,len(prod['constructed_frames']))
    return out


def capture_scene(value,cache):
    schema=value.get('schema')
    if schema=='human-eye-scene-delta-v1':
        for mesh in value['resources']:
            cache[mesh['id'],mesh['revision']]=mesh
        scene=value['capture']
        result=[]
        for mesh in scene['meshes']:
            ref=mesh['_scene_resource']
            assert ref['id'] in value['live_resources']
            data=cache[ref['id'],ref['revision']]
            matrix,scale=ref['matrix'],ref['scale']
            world=[[(row[0]*v[0]+row[1]*v[1]+row[2]*v[2]+row[3])*scale for row in matrix[:3]] for v in data['vertices_local']]
            out={k:v for k,v in mesh.items() if k!='_scene_resource'}
            out.update(vertices=world,faces=data['faces'],edges=data['edges'])
            result.append(out)
        return {**scene,'meshes':result}
    if schema=='human-eye-directory-v1' or 'meshes' in value:
        return value
    return capture_scene(value['capture'],cache)


def sealed_native(get,tools,prior,admission):
    label='slots/B'
    src=json.loads(get('preflight/tessellated_calibration/CAPTURE.json'))['scenarios']
    host=json.loads(get(f'{label}/HOST_CLOSED.json'))
    wire=json.loads(get(f'{label}/WIRE_INDEX.json'))
    old_shapes=dict()
    cache={}
    assert host['raw_host_geometry_unchanged'] and host['failure'] is None
    for seq,event in enumerate(host['events'],1):
        k=event['scenario']
        raw=get(f'{label}/host_wire/{seq:03}/RX.bin')
        assert sha(raw)==event['rx']['sha256']
        parsed=json.loads(raw)
        value=parsed['result']['result']
        assert parsed['status']=='success' and value.startswith(PREFIX)
        message=json.loads(value[len(PREFIX):])
        assert message['id']==event['command_id']
        cap=capture_scene(message['result'],cache)
        if k in ('hole_open','hole_filled','closed_self'):
            assert k not in old_shapes and sha(raw)==admission['disclosed_native_and_blind_inputs'][k]['native_rx']
            for a,b in zip(cap['meshes'],src[k]['meshes'],strict=True):
                assert all(a[f]==b[f] for f in ('name','vertices','faces'))
            old_shapes[k]=(cap,event)
    result={}
    for k,(cap,event) in old_shapes.items():
        rpc,=(y for y in wire if y['label']==k)
        i=rpc['id']
        refs=admission['disclosed_native_and_blind_inputs'][k]
        assert rpc['started_ns']<=event['started_ns']<=event['sent_ns']<=rpc['closed_ns']
        files={'TX.bin':get(f'{label}/wire/{i:03}/TX.bin'),'RX.bin':get(f'{label}/wire/{i:03}/RX.bin'),
               'producer':get(f'{label}/private_returns/{i:03}/PRODUCER_1.json')}
        assert all(sha(body)==refs[name] for name,body in files.items())
        tx,rx,prod=map(json.loads,files.values())
        assert tx['id']==rx['id']==i and not rx['result']['isError']
        assert prod['status']=='unknown' and prod['facts']['focus']['sample']['selected_surface_pixels']==0
        tools.original_frames(prior,get,prod)
        body=json.dumps(cap,separators=(',',':'),allow_nan=False).encode()
        result[k]=(body,tx,prod,'unknown',0,k=='hole_open','native_source_3',None,len(prod['constructed_frames']))
    assert len(result)==3
    return result


def work(path):
    p=read(path/'WORK.json')['producer'][0]
    proof=p.get('focus_occluder_edge',{}).get('cross_plane',{})
    rec={k:proof[k] for k in ('state','input_faces','faces_scanned','cell_checks','elapsed_ns') if k in proof}
    for key,entry in proof.items():
        if isinstance(entry,dict):
            rec[key]={k:v for k,v in entry.items() if type(v) in (int,bool,float,str) and k not in ('started_ns','closed_ns')}
    return {'cross_plane':rec,'state':p['status'],'stop':p['facts']['focus']['stop_reason'],
            'local_points':p['work'].get('focus_localized_probe_samples',0)+p['work'].get('focus_occluder_edge_probe_samples',0)}


def inputs(root,want_old):
    prior,tools,worker=preceding(root)
    admission=read(root/'preflight/ADMIN_ADMISSION.json')
    assert admission['baseline_source']['source_sha256']==BASE
    install=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert install['source_sha256']==BASE and install['candidate_commit']==admission['candidate_parent']
    def raw(get):
        return {**(historical(get,tools,prior) if want_old else {}),
                'native_source_3':sealed_native(get,tools,prior,admission)}
    sections=audited(prior,'RAW',tools,raw)
    sections['revealed_4']=audited(prior,'ADMIN',tools,lambda get:sealed_disclosed(get,tools,prior,admission))
    return tools,worker,install,sections


def run(root,phase):
    tools,worker,install,suites=inputs(root,phase!='original')
    before=root/'preflight'
    primary=before/'known_aperture_failure'
    if phase=='original':
        primary.mkdir()
        out={}
        for group,items in suites.items():
            for label,case in items.items():
                location=primary/group/label
                row=worker.run_case(location,case,install)
                assert tools.matches(row),(group,label,row)
                out[label]={'A':row,'A_work':work(location)}
        assert set(out)==set(CLOSED+TARGET_OPEN+('w02','w04'))
        assert out['w01']['A_work']['cross_plane']['state']=='face_limit'
        assert out['hole_open']['A_work']['cross_plane']['state']=='cell_check_limit'
        tools.write(primary/'RESULT.json',{'passed':True,'cases':out,'Blender':0,'models':0,'processes':7})
        print({key:(value['A']['pixels'],value['A_work']['cross_plane'].get('state')) for key,value in out.items()})
        return
    assert read(primary/'RESULT.json')['passed']
    assert {k:len(v) for k,v in suites.items()}=={k:v[0] for k,v in SIZES.items()}
    a=before/'installed_regression_baseline'
    b=before/'installed_regression_final'
    is_a=phase=='baseline'
    if is_a:
        a.mkdir()
    else:
        assert read(a/'RESULT.json')['passed']
        b.mkdir()
        other=read(before/'INSTALL_CUSTODY.json')
    sequence=suites if is_a else {'revealed_4':suites['revealed_4'],'native_source_3':suites['native_source_3'],**suites}
    rows={}
    for group,items in sequence.items():
        current={}
        original=group in ('revealed_4','native_source_3')
        for label,case in items.items():
            archived=primary/group/label if original else a/group/label
            left=worker.run_case(archived,case,install,archived=not is_a or original)
            assert tools.matches(left),(group,label)
            pair={'A':left}
            if not is_a:
                target=b/group/label/'B'
                pair['B']=worker.run_case(target,case,other)
                if original or label in GAPS.get(group,()):
                    pair['B_work']=work(target)
                tools.write(target.parent/'PAIR.json',pair)
            current[label]=pair
        rows[group]=current
    cases=sum(q[0] for q in SIZES.values())
    if is_a:
        tools.write(a/'RESULT.json',{'passed':True,'suites':rows,'actual_processes':cases,
                    'original_processes_reused':7,'Blender':0,'models':0,'source_sha256':BASE})
        print('Baseline completed',cases)
        return
    stats={}
    for group,items in rows.items():
        count={arm:dict(Counter(pair[arm]['status'] for pair in items.values())) for arm in 'AB'}
        assert count['A'].get('complete',0)==SIZES[group][1]
        lost=sorted(k for k,p in items.items() if p['A']['status']=='complete' and p['B']['status']!='complete')
        changed=sorted(k for k,p in items.items() if p['A']['status']==p['B']['status']=='complete'
                       and not p['B']['exact_historical_pose_png_arrays'])
        invalid=sorted(k for k,p in items.items() if
                       (not p['A']['visible_truth'] and p['B']['status']=='complete')
                       or ((p['A']['status']=='error')!=(p['B']['status']=='error'))
                       or (p['A']['status']=='error' and (p['A']['error'],p['A']['actual_rasters'])!=(p['B']['error'],p['B']['actual_rasters'])))
        improved=sorted(k for k,p in items.items() if p['A']['status']=='unknown' and p['B']['status']=='complete')
        stats[group]={'statuses':count,'lost':lost,'changed_original_witnesses':changed,'invalid':invalid,'recovered':improved,
                      'actual_rasters':{arm:sum(p[arm]['actual_rasters'] for p in items.values()) for arm in 'AB'}}
    measured={k:p for group in ('revealed_4','native_source_3') for k,p in rows[group].items()}
    quality=(all(not (x['lost'] or x['invalid']) for x in stats.values())
             and all(measured[k]['A']['pixels']==0 and measured[k]['B']['pixels']>=16 for k in TARGET_OPEN)
             and all(measured[k]['B']['status']=='unknown' and measured[k]['B']['pixels']==0 for k in CLOSED))
    out={'passed':quality,'source':{'A':BASE,'B':other['source_sha256']},'suites':rows,'denominators':stats,
         'processes':2*cases,'Blender':0,'models':0,
         'remaining_gaps':{g:{k:rows[g][k]['B_work'] for k in labels if rows[g][k]['B']['status']=='unknown'} for g,labels in GAPS.items()}}
    tools.write(b/'RESULT.json',out)
    print(json.dumps({k:v for k,v in out.items() if k!='suites'}),flush=True)
    print({k:(v['A']['pixels'],v['B']['pixels'],v['B_work']) for k,v in measured.items()},flush=True)
    assert quality


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda path:Path(path).resolve(strict=True))
    parser.add_argument('phase',choices=('original','baseline','paired'))
    args=parser.parse_args()
    assert args.root.name==BATCH
    run(args.root,args.phase)

