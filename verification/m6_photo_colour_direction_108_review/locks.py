"""Check declared clocks and byte identities. These records do not establish machine-wide access control."""
from observe import HERE, R, pin, read
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import subprocess
import json

def verify(path,hash):
    assert sha256(Path(path).read_bytes()).hexdigest()==hash,path


def verify_dependencies():
    a=read(R/'START.json')
    b=read(R/'REPAIR.json')
    c=read(R/'fixture/SCORING_LOCK.json')
    assert a['plan']==c['contract']=='98a39a78453cfa8063adbba55e9253c9abcdd4e7'
    contract=subprocess.check_output(['git','show',a['plan']+':docs/M6_PLUGIN_PHOTO_COLOUR_DIRECTION_108_TASK.md'])
    assert sha256(contract).hexdigest()==c['sha256_contract']
    assert a['product_A']=='377e361f6f53bdee4d2bacd7945c8c2c16d6537c'
    assert c['frozen_unix_ns']<a['frozen_unix_ns']<b['frozen_unix_ns']
    for record in (a,b):
        for f,h in record['pins'].items():
            verify(R/f,h)
    with ZipFile(pin(c['immutable_copy'])) as q:
        expected={Path(row['path']).relative_to('D:/CodexStorage/worktrees/m6-model-selection/hefe').as_posix():row['sha256'] for row in c['scripts']}
        assert len(expected)==len(q.namelist())
        for name in q.namelist():
            assert sha256(q.read(name)).hexdigest()==expected[name]
    for row in c['data']:pin(row)
    diff=subprocess.check_output(['git','diff','--numstat',a['product_B'],b['product_B2']]).decode().strip()
    assert diff.split()==['1','0','human_eye_plugin/blender_mcp_host.py']
    return dict(scripts=len(expected),data=len(c['data']),contract=c['contract'],score_sha256=a['pins']['fixture/SCORING_LOCK.json'],
            earlier_build=a['product_B'],module_list_change=diff,product=b['product_B2'],repaired=b['frozen_unix_ns'])


def verify_stages(result):
    stage=read(R/'START.json')
    previous=result['repaired']
    labels=[]
    count=0
    for name in ['B_LOCK','TEST_LOCK']:
        record=read(R/(name+'.json'))
        assert record['commit']==result['product'] and record['frozen_unix_ns']>previous
        previous=record['frozen_unix_ns']
        for z in record['files']:pin(z)
        keys=stage['cases'] if name=='B_LOCK' else ['unseen']
        assert set(record['outputs'])==set(keys)
        for k in keys:
            out=record['outputs'][k]
            fresh=read(pin(out['forecast']))['value']
            study=fresh['photo_direction_research']
            assert not study['write_authority'] and not study['trial_consumed'] and not fresh['writes']
            inv=read(pin(out['detail']))['inverse']
            pred=read(pin(out['estimate']))
            assert study==pred['diagnosis']
            for mode,vec in inv['estimates'].items():
                assert [point['delta_rgb'] for point in pred['variants'][mode]]==vec
            if out.get('control'):
                old=read(pin(out['control']))['value']
                assert old['footprint']['proposed']==fresh['footprint']['proposed']
                assert old['surround_reference']['views']==fresh['surround_reference']['views']
                assert old['reason']==fresh['reason']
                count+=1
            actual=read(pin(out['actual']))
            assert actual['source_unchanged'] and actual['native_unchanged']
            labels.append(out['label'])
        result[name]=previous
    assert count==len(stage['cases'])==5
    result.update(paired_107=count,labels=labels)
    return result


if __name__=='__main__':
    out=verify_stages(verify_dependencies())
    print(out)
    (HERE/'LOCKS.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')
