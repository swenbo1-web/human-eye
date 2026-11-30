"""Bind admitted old replay bytes and distinguish three actual camera roles."""
import argparse
from collections import Counter
from hashlib import file_digest,sha256
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
PRIOR='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
PLAN='d8e03aa1b1dac764035c7c0e27b4e42e0f03155a2acbd35f0c0ab72be5f8c82e'
ADMISSION='f225d9262686675ab635290bf61f728bf669b80fb4e54ba83e08c10323d8d105'

def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_bytes())


def raw_hash(data):
    return sha256(data).hexdigest()


def digest(path):
    with Path(path).open('rb') as src:
        return file_digest(src,'sha256').hexdigest()


def pin(path):
    path=Path(path).resolve(strict=True)
    return {'path':str(path),'bytes':path.stat().st_size,'sha256':digest(path)}


def packet(data):
    return (json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode('utf8')


def emit(path,data):
    blob=(json.dumps(data,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n').encode('utf8')
    with path.open('xb') as target:
        target.write(blob)
    require(path.read_bytes()==blob and read(path)==data,'proof_publication_changed')


class PriorArchive:
    def __init__(self,root,name,index,expected_zip,expected_index,expected_members,key):
        self.root=root
        self.archive=pin(root/'sealed'/name)
        self.index=pin(root/'sealed'/index)
        require(self.archive['sha256']==expected_zip and self.index['sha256']==expected_index,'older_archive_binding')
        self.members=read(self.index['path'])[key]
        self.bundle=ZipFile(self.archive['path'])
        require(len(self.members)==expected_members and sorted(self.bundle.namelist())==sorted(self.members),
                'older_archive_member_denominator')

    def raw(self,member):
        record=self.members[member]
        raw=self.bundle.read(member)
        require(len(raw)==record['bytes'] and raw_hash(raw)==record['sha256']
                and (self.root/member).read_bytes()==raw,'older_original_changed/'+member)
        return raw

    def json(self,member):
        return json.loads(self.raw(member))



def source_inputs(root):
    p=root/'preflight'
    require(root.name==BATCH and digest(p/'ADMIN_PLAN.md')==PLAN and digest(p/'ADMIN_ADMISSION.json')==ADMISSION,
            'fixed_plan_or_admission_drift')
    a=read(p/'ADMIN_ADMISSION.json')
    require(a['plan_sha256']==PLAN and a['additional_blind_cases']==0,'old_only_fixed_source')
    prior=root.parent/PRIOR
    form=a['formal_prior']
    eng=form['native_artifact']
    independent=form['derived_local_archive']
    old=PriorArchive(prior,'ORIGINAL_RUNTIME.zip','RAW_INDEX.json',eng['sha256'],eng['index_sha'],eng['entries'],'members')
    ind=PriorArchive(prior,independent['archive'],'INDEPENDENT_INDEX.json',independent['sha256'],
                     independent['index_sha256'],independent['members'],'files')
    require(old.archive['bytes']==eng['bytes'] and ind.archive['bytes']==independent['bytes'],'past_archive_length')
    c=prior/'preflight/INSTALL_CUSTODY.json'
    record=old.json('preflight/INSTALL_CUSTODY.json')
    expected=a['base']
    require(record['passed'] and record['candidate_commit']==expected['commit']
            and record['wheel']['sha256']==expected['wheel_sha256']
            and record['source_sha256']==expected['source_sha256']
            and record['runtime_sources']==len(record['source_manifest'])==expected['runtime_files']==147,
            'old_installed_identity_changed')
    for name in ('wheel','build','python','blender'):
        require(pin(record[name]['path'])==record[name],'old_runtime_file_changed/'+name)
    site=Path(record['installation']['path']).resolve(strict=True)
    for item in record['source_manifest']:
        require(digest(site/item['path'])==item['sha256'],'old_runtime_module_changed/'+item['path'])
    return a,old,ind,pin(c)


def independent_cases(admission,previous):
    table={}
    top='review/admin'
    for file,expected in admission['diagnostic_sha256'].items():
        require(raw_hash(previous.raw(top+'/'+file))==expected,'prior_diagnostic_changed/'+file)
    scores=previous.json(top+'/BLIND_SCORE.json')
    rows=previous.json(top+'/ROW_DIAGNOSTIC.json')
    for label,spec in admission['disclosed_inputs'].items():
        prefix=f'{top}/candidate/{label}'
        encoded=previous.raw(f'{top}/inputs/{label}.json')
        original=json.loads(encoded)
        require(raw_hash(encoded)==spec['file_sha'] and set(original)=={'arguments','capture'},
                'known_exact_original_capture_not_disclosed/'+label)
        capture=original['capture']
        requested=original['arguments']
        recorded=previous.json(prefix+'/CAPTURE.json')['scenarios']
        tx=previous.json(prefix+'/task/TX.bin')
        rx_bytes=previous.raw(prefix+'/task/RX.bin')
        rx=json.loads(rx_bytes)
        close=previous.json(prefix+'/PROCESS_CLOSE.json')
        require(capture in recorded.values() and requested==tx['params']['arguments'] and tx['id']==rx['id']
                and raw_hash(rx_bytes)==spec['C_actual_RX']==scores[label]['rx']
                and close['returncode']==0 and close['input_eof'] and close['output_eof']
                and close['runtime_source']==admission['base']['source_sha256'],
                'earlier_public_wire_or_closed_source_changed/'+label)
        content=json.loads(rx['result']['content'][0]['text'])
        returned=content['facts']['focus']
        require(content['status']=='unknown' and scores[label]['frames']==[0,0]
                and returned['sample']['selected_surface_pixels']==spec['C_observed_pixels']==0 and scores[label]['actual_rasters']==2,
                'frozen_C_expected_unknown_or_source_pixels_changed')
        logical=rows[label]
        require((logical['scanline_cap'],logical['local_point_cap'],logical['open_pose_scanline_budget_before'],
                 logical['local_points_before'],logical['checked_lines'],logical['pixel_tests'])==(2048,64,2033,32,1,16)
                 and logical['verified_hits']==(16 if label=='v01' else 0)
                 and logical['visible_in_camera']==(5248 if label=='v01' else 0)
                 and scores[label]['oracle_pixels']==spec['oracle_pixels'],'independent_camera_roles_changed')
        table[label]={'retained_inputs':pin(previous.root/f'{top}/inputs/{label}.json'),
                      'actual_public_TX':pin(previous.root/prefix/'task/TX.bin'),
                      'actual_public_RX':pin(previous.root/prefix/'task/RX.bin'),
                      'actual_closed_process':pin(previous.root/prefix/'PROCESS_CLOSE.json'),
                      'old_actual_second_frame_pixels':0,
                      'old_proposed_pose_reconstructed_frame_pixels':logical['visible_in_camera'],
                      'independent_calibrated_pose_pixels':spec['oracle_pixels'],
                      'separate_one_line_probe_hits':logical['verified_hits']}
    require(scores['v01']['passed'] is False and scores['v02']['passed'] is True,'past_blind_denominator')
    return table


def history(admission,eng,ind):
    score=ind.json('review/admin/ARCHIVED_REVIEW.json')
    require(score['counts']==admission['previous_history'],'old_outcome_denominators')
    actual=eng.json('preflight/rotation/history/RESULT.json')
    require(actual['passed'] and actual['new_processes']==actual['prior_actual_processes_reused']==194
            and actual['source']['C']==admission['base']['source_sha256'],'old_successful_C_witness_not_bound')
    counts=Counter()
    summary={}
    for group,rows in actual['suites'].items():
        for label,record in rows.items():
            key=group+'/'+label
            src='preflight/rotation/history/'+key+'/C'
            rx=eng.raw(src+'/RX.bin')
            req=eng.raw(src+'/TX.bin')
            cap=eng.raw(src+'/CAPTURE.json')
            closure=eng.json(src+'/PROCESS.json')
            hello,result=map(json.loads,rx.splitlines())
            body=json.loads(result['result']['content'][0]['text'])
            require(score['rx'][key]==raw_hash(rx) and hello['result']['_meta']['human_eye']['source_sha256']
                    ==admission['base']['source_sha256'] and closure['exit']==0
                    and record['C']['status']==body['status'],'old_closed_C_history_wire_changed/'+key)
            counts[body['status']]+=1
            summary[key]={'capture_sha256':raw_hash(cap),'TX_sha256':raw_hash(req),
                          'RX_sha256':raw_hash(rx),'status':body['status']}
    require(len(summary)==194 and dict(counts)==admission['previous_history'],'history_C_denominator')
    return summary


def run(root):
    a,old,ind,install=source_inputs(root)
    try:
        for phase,arms in a['native_assets'].items():
            name=phase.upper()+'_FORMAL_AUDIT.json'
            doc=old.json('postflight/'+name)
            require(doc['passed'] and doc['formal_Blender']==2 and doc['models']==0,'old_native_phase_not_closed')
            for arm,sha in arms.items():
                file=f'{phase}/slots/{arm}/input.blend'
                require(raw_hash(old.raw(file))==sha,'old_native_asset_drift')
        receipt={'passed':True,'old_installation':install,'old_closed_native_slots':4,'prior_independent':a['previous_independent'],
                 'old_blind_qualification':{'total':2,'passed':1},'disclosed':independent_cases(a,ind),
                 'original_history_actual_packets_reused':194,'original_history':history(a,old,ind),
                 'archives':[old.archive,old.index,ind.archive,ind.index],
                 'new_business_requests':0,'new_Blender_slots':0,'model_calls':0,'new_blind_cases':0}
        emit(root/'preflight/BASE_CUSTODY.json',receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('original_history','disclosed','archives')},ensure_ascii=False))
    finally:
        old.bundle.close()
        ind.bundle.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda n:Path(n).resolve(strict=True))
    run(p.parse_args().root)
