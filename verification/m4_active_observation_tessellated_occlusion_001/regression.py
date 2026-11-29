"""Run the installed MCP on the disclosed physical tessellation cases and fixed regressions."""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
BASE='d5fb66de85cce9d4169f6e1dab61cbbaf0e720188695d33add1a0270b6645ba4'
PRIORS={
    'RAW':('ORIGINAL_RUNTIME','RAW_INDEX','a7cb179313427656ee668bedbda3c7a44e25fd2c3ac3059f328a4173356738b4',
           '0464658061b39a635fee849e226b88e21b572e935113f753a8e8146b6d57a3cd'),
    'ADMIN':('INDEPENDENT_RUNTIME','INDEPENDENT_INDEX','c1bcd4f1c44d9f5f1ac82a74d11bdb38085a8070b008d0c3680881fdcb73aaa9',
             'cdee756ecf370318f483265da20954718788d3b7581880307ed1ae8620314821'),
}
SIZES={'historical_107':(107,83),'independent_63':(63,44),'density_5':(5,5),'prior_holdout_8':(8,5),'surface_4':(4,1)}
VIEWS={'coarse':(4358,'matched',167),'within':(0,'cell_check_limit',512),
       'over':(0,'face_limit',513),'v04':(0,'face_limit',937)}
GAPS={'historical_107':('s03','s15','t08'),'independent_63':('h05','h09','h13')}


def sha(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def preceding(root):
    directory=root.parent/PREVIOUS
    src=directory/'postflight/frozen_sources/verification/m4_active_observation_dense_scope_001/regression.py'
    assert sha(src.read_bytes())=='658eac7e719e5ec9c43039fd82c2c9f2b366df497e02543eae8b163bbbdcf905'
    spec=importlib.util.spec_from_file_location('original_dense_test',src)
    tool=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return directory,tool,tool.worker_for(root)


def audited(root,alias,tool,load):
    name,index,zsha,isha=PRIORS[alias]
    directory=root/'sealed'
    bundle=directory/f'{name}.zip'
    with bundle.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==zsha
    raw=(directory/f'{index}.json').read_bytes()
    assert sha(raw)==isha
    with ZipFile(bundle) as z:
        idx=json.loads(raw)['members']
        return load(lambda name:tool.fetch(root,z,idx,name))


def historical(get,tool,prior):
    path='preflight/installed_regression_final'
    data=json.loads(get(f'{path}/RESULT.json'))
    assert data['passed'] and data['arms']['B']==BASE
    assert set(data['suites'])==set(list(SIZES)[:3])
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
                tool.original_frames(prior,get,prod)
            selected[key]=(cap,tx,prod,old['status'],old['pixels'],old['visible_truth'],old['group'],old['error'],old['actual_rasters'])
        suites[group]=selected
    return suites


def holdouts(get,tool,prior,only_surface):
    suites={}
    sets={'surface_4':('review/admin/coplanar_comparison','f160a5799d988bcd7f852ccaec3b2f3882b4c667a19f6552be360be47ef75578'),
          'prior_holdout_8':('review/admin','16e4aba3ffe95c3260f73640ed96f28d7e0cc0a08bb98a1919236e5eed741d9c')}
    surface_raw=get('review/admin/coplanar_comparison/RESULT.json')
    assert sha(surface_raw)=='f7c8f595333951848191ff57c7d4a422b15ad229a68f10ebe1b835acbe4e724e'
    surface=json.loads(surface_raw)
    disclosed_v04=None
    for group,(src,expect) in sets.items():
        if only_surface and group!='surface_4' and group!='prior_holdout_8':
            continue
        index=get(f'{src}/holdout_inputs/INDEX.json')
        assert sha(index)==expect
        rows={}
        truth=json.loads(get(f'{src}/TRUTH.json'))
        for key,tag in json.loads(index).items():
            if only_surface and group=='prior_holdout_8' and key!='v04':
                continue
            cap=get(f'{src}/holdout_inputs/{key}.json')
            assert sha(cap)==tag['sha256']
            value=json.loads(cap)
            stem=f'{src}/holdout_runs/B/{key}'
            tx,rx,p=(json.loads(get(f'{stem}/{name}.json')) for name in ('REQUEST','RESPONSE','PRODUCER'))
            assert tx['id']==rx['id'] and not rx['result']['isError'] and tx['params']['arguments']==value['arguments']
            tool.original_frames(prior,get,p)
            if group=='surface_4':
                assert sha(get(f'{stem}/RESPONSE.json'))==surface[key]['rx']
            raw=json.dumps(value['capture'],separators=(',',':'),allow_nan=False).encode()
            pixels=(p['facts']['focus'].get('sample') or {}).get('selected_surface_pixels')
            rows[key]=(raw,tx,p,p['status'],pixels,not truth[key]['closed'],group,None,len(p['constructed_frames']))
        if group=='prior_holdout_8':
            disclosed_v04=rows['v04']
            assert sha(get(f'{src}/holdout_runs/B/v04/RESPONSE.json'))==surface['v04']['rx']
        if group!='prior_holdout_8' or not only_surface:
            suites[group]=rows
    if 'v04' in suites['surface_4']:
        assert suites['surface_4']['v04'][:2]==disclosed_v04[:2]
    suites['surface_4']['v04']=disclosed_v04
    return suites


def summary(path):
    p=read(path/'WORK.json')['producer'][0]
    cross=p.get('focus_occluder_edge',{}).get('cross_plane',{})
    entry={key:cross[key] for key in ('state','input_faces','faces_scanned','cell_checks','elapsed_ns') if key in cross}
    if 'geometry_scope' in cross:
        entry['eligible_original_faces']=cross['geometry_scope']['retained_faces']
    else:
        entry['eligible_original_faces']=cross.get('input_faces')
    for key,value in cross.items():
        if any(word in key for word in ('tessell','simplif','planar','contour')):
            if isinstance(value,dict):
                entry[key]={k:v for k,v in value.items() if type(v) in (bool,int,float,str)}
    return {'cross_plane':entry,'status':p['status'],'stop':p['facts']['focus']['stop_reason']}


def run(root,phase):
    prior,tool,worker=preceding(root)
    install=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert install['source_sha256']==BASE
    pre=root/'preflight'
    primary=pre/'known_tessellation_failure'
    visible=audited(prior,'ADMIN',tool,lambda get:holdouts(get,tool,prior,phase=='original'))
    if phase=='original':
        primary.mkdir(exist_ok=True)
        partial=primary/'RESULT.json'
        previous=read(partial)['cases'] if partial.is_file() else {}
        cases={}
        for key,case in visible['surface_4'].items():
            dest=primary/key
            row=worker.run_case(dest,case,install,archived=key in previous)
            assert tool.matches(row)
            proof=summary(dest)
            assert (row['pixels'],proof['cross_plane']['state'],proof['cross_plane']['eligible_original_faces'])==VIEWS[key]
            cases[key]={'A':row,'A_work':proof}
        tool.write(primary/'QUALIFIED.json',{'passed':True,'cases':cases,'actual_processes':len(cases),'Blender':0,'models':0,
                                             'original_three_receipt_sha256':sha(partial.read_bytes()) if previous else None})
        print({k:v['A_work'] for k,v in cases.items()})
        return
    suites={**audited(prior,'RAW',tool,lambda get:historical(get,tool,prior)),**visible}
    ref=read(primary/'QUALIFIED.json')
    assert ref['passed'] and len(ref['cases'])==4
    assert {k:len(v) for k,v in suites.items()}=={k:v[0] for k,v in SIZES.items()}
    a=pre/'installed_regression_baseline'
    is_a=phase=='baseline'
    if is_a:
        a.mkdir()
    else:
        assert read(a/'RESULT.json')['passed']
        b=read(pre/'INSTALL_CUSTODY.json')
        paired=pre/'installed_regression_final'
        paired.mkdir()
    rows={}
    sequence=suites if is_a else {'surface_4':suites['surface_4'],**suites}
    for group,cases in sequence.items():
        current={}
        for key,case in cases.items():
            baseline=primary/key if group=='surface_4' else a/group/key
            left=worker.run_case(baseline,case,install,archived=not is_a or group=='surface_4')
            assert tool.matches(left),(group,key)
            pair={'A':left}
            if not is_a:
                target=paired/group/key/'B'
                pair['B']=worker.run_case(target,case,b)
                if group in ('surface_4','prior_holdout_8'):
                    pair['B_work']=summary(target)
                tool.write(target.parent/'PAIR.json',pair)
            current[key]=pair
        rows[group]=current
    expected=sum(q[0] for q in SIZES.values())
    if is_a:
        tool.write(a/'RESULT.json',{'passed':True,'suites':rows,'actual_processes':expected,'reference_processes_reused':4,
                                    'source_sha256':BASE,'Blender':0,'models':0})
        print('Current baseline closed',expected)
        return
    stats={}
    for group,items in rows.items():
        status={n:dict(Counter(pair[n]['status'] for pair in items.values())) for n in 'AB'}
        lost=sorted(k for k,p in items.items() if p['A']['status']=='complete' and p['B']['status']!='complete')
        changed=sorted(k for k,p in items.items() if p['A']['status']=='complete' and p['B']['status']=='complete'
                       and not p['B']['exact_historical_pose_png_arrays'])
        fake=sorted(k for k,p in items.items() if
                    (not p['A']['visible_truth'] and p['B']['status']=='complete')
                    or ((p['A']['status']=='error')!=(p['B']['status']=='error'))
                    or (p['A']['status']=='error' and (p['A']['error'],p['A']['actual_rasters'])!=(p['B']['error'],p['B']['actual_rasters'])))
        recovered=sorted(k for k,p in items.items() if p['A']['status']=='unknown' and p['B']['status']=='complete')
        assert status['A']['complete']==SIZES[group][1],(group,status)
        stats[group]={'statuses':status,'lost':lost,'changed_original_witnesses':changed,'invalid':fake,'recovered':recovered,
                      'actual_rasters':{arm:sum(p[arm]['actual_rasters'] for p in items.values()) for arm in 'AB'}}
    wanted={'within','over','v04'}
    ok=all(not (x['lost'] or x['invalid']) for x in stats.values()) and set(stats['surface_4']['recovered'])==wanted
    out={'passed':ok,'source':{'A':BASE,'B':b['source_sha256']},'suites':rows,'denominators':stats,
         'processes':2*expected,'Blender':0,'models':0,
         'remaining_gaps':{group:{k:summary(paired/group/k/'B') for k in keys if rows[group][k]['B']['status']=='unknown'}
                           for group,keys in GAPS.items()}}
    tool.write(paired/'RESULT.json',out)
    print(json.dumps({'passed':ok,'denominators':stats,'surfaces':{k:(p['A']['pixels'],p['B']['pixels'],p['B_work'])
           for k,p in rows['surface_4'].items()},'remaining_gaps':out['remaining_gaps']}))
    assert ok


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('original','baseline','paired'))
    args=parser.parse_args()
    assert args.root.name==BATCH
    run(args.root,args.phase)

