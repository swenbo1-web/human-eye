"""Bind actual old published images and distinct same-PNG observations."""
import argparse
from collections import Counter
from hashlib import file_digest,sha256
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001'
PRIOR='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
PLAN='ad9845bdbb04dfa84463fb443327e9ef6403530d38170f365ad593e792cdb400'
ADMISSION='651aaea3485984238a23d3a5d2c0766b241f35190ae1cab983cb6a782938ac8b'
OLD_INDEX='15c2b8279341f99c0399cbb4206699746078c37bbfc3337c75015a221d8665d5'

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
    pre=root/'preflight'
    a=read(pre/'ADMIN_ADMISSION.json')
    require(root.name==BATCH and digest(pre/'ADMIN_PLAN.md')==PLAN and digest(pre/'ADMIN_ADMISSION.json')==ADMISSION
            and a['plan_sha256']==PLAN and a['proposed_products']==1 and a['cold_same_host_arms']==2
            and a['new_blind_rotations']==0,'wrong_fixed_plan')
    parent=root.parent/PRIOR
    main=a['previous_original_archive']
    extra=a['previous_independent_archive']
    old=PriorArchive(parent,'ORIGINAL_RUNTIME.zip','RAW_INDEX.json',main['sha256'],OLD_INDEX,
                     main['members'],'members')
    ind=PriorArchive(parent,extra['archive'],'INDEPENDENT_INDEX.json',extra['sha256'],extra['index_sha256'],
                     extra['members'],'files')
    require(old.archive['bytes']==main['bytes'] and ind.archive['bytes']==extra['bytes'],'archive_bytes_changed')
    d=old.json('preflight/INSTALL_CUSTODY.json')
    identity=a['base']
    require(d['passed'] and d['candidate_commit']==identity['commit']
            and d['source_sha256']==identity['source_sha256'] and d['wheel']['sha256']==identity['wheel_sha256']
            and d['runtime_sources']==len(d['source_manifest'])==identity['runtime_files']==147,'base_identity_changed')
    for name in ('wheel','build','blender','python'):
        require(pin(d[name]['path'])==d[name],'fixed_D_runtime_file_changed/'+name)
    site=Path(d['installation']['path']).resolve(strict=True)
    for row in d['source_manifest']:
        require(digest(site/row['path'])==row['sha256'],'bound_D_source_changed/'+row['path'])
    return a,old,ind,pin(parent/'preflight/INSTALL_CUSTODY.json')


def source_six(a,old,ind):
    for f,sha in a['original_receipts'].items():
        if '.' in f:
            raw=ind.raw('review/admin/'+f)
        else:
            cohort,name=f.rsplit('_D_',1)
            raw=old.raw('preflight/replays/'+cohort+'_D/'+('CAPTURE.json' if name=='captures' else 'REQUESTS.json'))
        require(raw_hash(raw)==sha,'bound_prior_diagnostic_or_source_changed/'+f)
    metric=ind.json('review/admin/READABILITY.json')
    natural=ind.json('review/admin/ORDINARY_PATH.json')
    require(metric['records']=={k:v|{'raw_response_image_blocks':1} for k,v in a['base_metrics'].items()}
            and metric['identical_raw_h13_h14'] and metric['distinct_poses_h13_h14']
            and natural['h13']['png_sha']==natural['h14']['png_sha']
            and a['base_metrics']['h13']['frame_identity']!=a['base_metrics']['h14']['frame_identity'],
            'same_byte_different_frame_control_changed')
    rows={}
    for tag,files in a['archived_inputs'].items():
        group='gap_D' if tag.startswith('v') else 'prior_native_replay_D'
        top='preflight/replays/'+group+'/'+tag
        for name,wanted in files.items():
            require(raw_hash(old.raw(top+'/'+name))==wanted,'actual_archive_witness_changed/'+tag+'/'+name)
        p=old.json(top+'/PRODUCER.json')
        raw,=p['frames']
        focus=p['facts']['focus']
        fact=a['base_metrics'][tag]
        require(raw['image_sha256']==fact['raw_png']
                and raw['arrays_sha256']==fact['source_npz_sha']
                and raw['frame_identity']==fact['frame_identity']
                and focus['sample']['primary_surface_pixels']==fact['visible_source_pixels'],
                'archived_source_unbound/'+tag)
        rows[tag]={'archived_actual_ordinary':fact.copy(),
                   'base_actual_default_option_wire':None}
        if tag.startswith('h'):
            q='review/admin/ordinary/'+tag
            tx=ind.json(q+'/task/TX.bin')
            rx=ind.raw(q+'/task/RX.bin')
            require(set(tx['params']['arguments'])=={'task_instruction','query'}
                    and tx['params']['arguments']['query']=={'mode':'active_observation'}
                    and raw_hash(rx)==natural[tag]['raw_reference_only_sha'],'default_natural_custody_drift')
            rows[tag]['base_actual_default_option_wire']=pin(ind.root/q/'task/RX.bin')
    source_path='slots/D/private_returns/007/PRODUCER_1.json'
    clear=old.raw(source_path)
    require(raw_hash(clear)==a['positive_reopened_v01']['producer_sha256'],'legible_true_original_control_changed')
    return rows


def history(a,old,ind):
    score=ind.json('review/admin/REGRESSION.json')
    source=old.json('preflight/history/RESULT.json')
    require(source['passed'] and score['counts']=={'complete':153,'unknown':40,'error':1}
            and source['source']['D']==a['base']['source_sha256'] and source['new_processes']==194,'old_actual_D_denominator')
    row={}
    c=Counter()
    for group,labels in source['suites'].items():
        for label,replies in labels.items():
            key=group+'/'+label
            stem='preflight/history/'+key+'/D'
            rx=old.raw(stem+'/RX.bin')
            tx=old.raw(stem+'/TX.bin')
            cap=old.raw(stem+'/CAPTURE.json')
            hello,result=map(json.loads,rx.splitlines())
            body=json.loads(result['result']['content'][0]['text'])
            require(raw_hash(rx)==score['raw_reply_hashes'][key]
                    and hello['result']['_meta']['human_eye']['source_sha256']==a['base']['source_sha256']
                    and old.json(stem+'/PROCESS.json')['exit']==0 and body['status']==replies['D']['status'],
                    'old_actual_D_reply_under_wrong_source/'+key)
            c[body['status']]+=1
            row[key]={'tx_sha256':raw_hash(tx),'rx_sha256':raw_hash(rx),'capture_sha256':raw_hash(cap),'status':body['status']}
    require(len(row)==194 and dict(c)==score['counts'],'bound_old_D_history_counts')
    return row


def run(root):
    a,old,ind,install=source_inputs(root)
    try:
        frames=source_six(a,old,ind)
        originals=history(a,old,ind)
        report={'passed':True,'old_installation':install,'old_exact_source':frames,'old_history_packets':originals,
                'old_history_reused':len(originals),'same_raw_PNG_different_frames':True,
                'new_base_dispatches':0,'new_models':0,'new_native_slots':0,
                'previous_archive_inputs':[old.archive,old.index,ind.archive,ind.index]}
        emit(root/'preflight/BASE_CUSTODY.json',report)
        print(json.dumps({'passed':True,'exact_six':len(frames),'baseline_history_reused':len(originals),
                          'same_raw_PNG_different_frames':True},ensure_ascii=False))
    finally:
        old.bundle.close()
        ind.bundle.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda n:Path(n).resolve(strict=True))
    run(p.parse_args().root)
