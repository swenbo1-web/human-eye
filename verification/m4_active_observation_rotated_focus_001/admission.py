"""Bind source and same-camera raster guards to the preceding closed run."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
FORMER='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
PLAN='f424718cb19de15654912e44a4d4b11ed8733e6027ff896f5edbeff1d3bf7da9'
ADMISSION='8cd89798b967b48cdb83d90a622f7c67a5ff43a309f8ccbb035c123e60060b80'
ORIGINAL_INDEX='ded67acbeb7dcb7fdb7ed725f2214846bb1ab665793be8759ecf93496dfbb82a'
CAP=8_388_608
GUARD_MESSAGE='Attention raster pixel work budget exceeded'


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


def validate_meter(row):
    last=row['last_accepted']
    require(type(last) is int and 0<=last<=CAP and row['cap']==CAP,'inconsistent_pixel_work_cap')
    first=row.get('first_refused')
    if row['ok'] is True:
        require(first is None and not row.get('message') and len(row['buffers'])==4,
                'purported_success_has_refusal_or_no_buffers')
    else:
        require(row['ok'] is False and type(first) is int and first>CAP and
                row['refused_increment']==first-last and row['message']==GUARD_MESSAGE
                and not row.get('buffers'),'purported_budget_refusal_has_wrong_work_or_result')
    return {'cap':CAP,'last_accepted':last,'first_refused':first,'ok':row['ok'],
            'triangles':row['triangle_calls'],
            'matrix_pair':raw_hash(packet([row['view'],row['projection']]))}


def validate_camera_pair(measured_a,measured_b):
    summaries=[validate_meter(row) for row in (measured_a,measured_b)]
    require(measured_a==measured_b,'same_camera_capture_meter_or_buffer_mismatch')
    return summaries[0]


def source_inputs(root):
    here=root/'preflight'
    plan=pin(here/'ADMIN_PLAN.md')
    adm=pin(here/'ADMIN_ADMISSION.json')
    data=read(adm['path'])
    require(root.name==BATCH and plan['sha256']==PLAN and adm['sha256']==ADMISSION
            and data['plan_sha256']==PLAN,'wrong_current_signed_plan')
    older=root.parent/FORMER
    old=data['original_artifact']
    ind=data['independent_artifact']
    engineering=PriorArchive(older,'ORIGINAL_RUNTIME.zip','RAW_INDEX.json',old['sha256'],ORIGINAL_INDEX,old['members'],'members')
    independent=PriorArchive(older,ind['archive'],'INDEPENDENT_INDEX.json',ind['sha256'],ind['index_sha256'],ind['members'],'files')
    require(engineering.archive['bytes']==old['bytes'] and independent.archive['bytes']==ind['bytes'],
            'prior_archive_sizes_changed')
    installs={'A':older.parent/'M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001/preflight/INSTALL_CUSTODY.json',
              'B':older/'preflight/INSTALL_CUSTODY.json'}
    runtime={}
    for arm,source in installs.items():
        identity=read(source)
        expected=data[arm]
        require(identity['passed'] and identity['candidate_commit']==expected['commit']
             and identity['source_sha256']==expected['source_sha256']
             and identity['wheel']['sha256']==expected['wheel_sha256']
             and identity['runtime_sources']==expected['runtime_files']==147,'wrong_old_install_custody/'+arm)
        for k in ('wheel','build','blender','python'):
            require(pin(identity[k]['path'])==identity[k],'wrong_fixed_runtime_file/'+arm+'/'+k)
        site=Path(identity['installation']['path']).resolve(strict=True)
        for item in identity['source_manifest']:
            require(digest(site/item['path'])==item['sha256'],'wrong_installed_source/'+item['path'])
        runtime[arm]={'custody':pin(source),'renderer':pin(site/'human_eye_plugin/attention_raster.py')}
    require(runtime['A']['renderer']['sha256']==runtime['B']['renderer']['sha256'],
            'different_installed_hard_guard_sources')
    return data,engineering,independent,runtime


def old_history(eng,ind,data):
    score=ind.json('review/admin/HISTORY_SCORE.json')
    summary=eng.json('preflight/history_paired/RESULT.json')
    rejection=eng.json('preflight/formal_admission_rejected/RESULT.json')
    require(raw_hash(ind.raw('review/admin/HISTORY_SCORE.json'))==data['w']['HISTORY_SCORE.json']
            and raw_hash(eng.raw('preflight/ARCHIVED_INSTALLED_AB_AUDIT_FAILED.json'))==data['original_failure_sha256']
            and eng.json('preflight/ARCHIVED_INSTALLED_AB_AUDIT_FAILED.json')['passed'] is False
            and summary['passed'] is rejection['passed'] is False
            and rejection['actual_formal_Blender']==data['old_qualification_slots_started']==0,
            'previous_failure_or_not_run_denominator_changed')
    counts=score['counts']
    require(counts=={'retained_complete':146,'recovered_known':6,'recovered_under_guard':1}
            and summary['processes']==data['counts']['packets']==388,'earlier_independent_history_counts_changed')
    results={}
    for group,series in score['rows'].items():
        for label,row in series.items():
            key=group+'/'+label
            actual={}
            binding=[]
            for arm,f in (('A','preflight/history_baseline/'+key),('B','preflight/history_paired/'+key+'/B')):
                tx=eng.raw(f+'/TX.bin')
                rx=eng.raw(f+'/RX.bin')
                cap=eng.raw(f+'/CAPTURE.json')
                closed=eng.json(f+'/PROCESS.json')
                handshake,result=map(json.loads,rx.splitlines())
                body=json.loads(result['result']['content'][0]['text'])
                require(raw_hash(rx)==row[arm]['rx'] and body['status']==row[arm]['status']
                        and handshake['result']['_meta']['human_eye']['source_sha256']==data[arm]['source_sha256']
                        and closed['exit']==0,'wrong_original_history_packet_or_installed_runtime/'+arm+'/'+key)
                binding.append((raw_hash(tx),raw_hash(cap)))
                actual[arm]={'raw_response_sha256':raw_hash(rx),'status':body['status'],'elapsed_ns':closed['window_ns']}
            require(binding[0]==binding[1],'different_old_history_inputs/'+key)
            results[key]={'tx_sha256':binding[0][0],'capture_sha256':binding[0][1],**actual}
    require(len(results)==194 and sum(row['A']['status']=='complete' for row in results.values())==146
            and all(row['B']['status']=='complete' for row in results.values() if row['A']['status']=='complete'),
            'old_public_history_denominator')
    return results


def guards(eng,ind,data,runtime):
    legacy='review/admin/'
    report=ind.json(legacy+'GUARD_SCORE.json')
    require(raw_hash(ind.raw(legacy+'GUARD_SCORE.json'))==data['w']['GUARD_SCORE.json'],'fixed_camera_guard_score_drift')
    output={}
    raw_pairs=[]
    for label in ('t10','t11'):
        args=json.loads(eng.raw('preflight/history_baseline/historical_107/'+label+'/TX.bin').splitlines()[-1])['params']['arguments']
        cap=eng.json('preflight/history_baseline/historical_107/'+label+'/CAPTURE.json')
        archives={}
        for kind in ('natural','fixed'):
            for arm in 'AB':
                top=f'{legacy}guard/{kind}/{label}-{arm}'
                guard=ind.json(top+'/GUARD.json')
                closed=ind.json(top+'/PROCESS_CLOSE.json')
                request=ind.json(top+'/view/TX.bin')
                reply=ind.json(top+'/view/RX.bin')
                public=json.loads(reply['result']['content'][0]['text'])
                require(closed['returncode']==0 and closed['input_eof'] and closed['output_eof']
                        and closed['runtime_source']==data[arm]['source_sha256']
                        and closed['child_close_sha256']==raw_hash(ind.raw(top+'/CHILD_CLOSE.json'))
                        and request['id']==reply['id']
                        and request['params']['arguments']==args and ind.json(top+'/CAPTURE.json')['scenarios']['current']==cap
                        and guard['renderer_sha256']==runtime[arm]['renderer']['sha256']
                        and public['status']==('complete' if arm=='B' and label=='t11' else 'error')
                        and guard['cap']==CAP and len(guard['production'])==2
                        and len(guard['fixed_pose_diagnostics'])==int(kind=='fixed'),
                        'earlier_measured_guard_original_or_identity_mismatch/'+top)
                archives[kind,arm]=guard
                for member in ('GUARD.json','PROCESS_CLOSE.json','CHILD_CLOSE.json','CAPTURE.json','view/TX.bin','view/RX.bin'):
                    file=ind.root/top/member
                    raw_pairs.append(pin(file))
        primary={arm:archives['natural',arm]['production'] for arm in 'AB'}
        first=validate_camera_pair(primary['A'][0],primary['B'][0])
        paired={}
        for arm,other in (('A','B'),('B','A')):
            fixed=archives['fixed',arm]
            require(fixed['production']==primary[arm],'fixed_camera_probe_altered_actual_normal_measurement')
            measured,=fixed['fixed_pose_diagnostics']
            paired[arm]=validate_camera_pair(measured,primary[other][1])
        expected_old=8_395_221 if label=='t10' else 8_516_388
        require(paired['B']['first_refused']==expected_old and paired['B']['ok'] is False
                and (paired['A']['first_refused']==8_395_221 if label=='t10'
                     else paired['A']['ok'] is True and paired['A']['last_accepted']==3_412_829),
                'same_pose_refusal_or_recovered_under_cap_guard_changed')
        output[label]={'first':first,'chosen':{k:validate_meter(v[1]) for k,v in primary.items()},
                       'other_install_same_pose':paired,'render_source':runtime['A']['renderer']['sha256']}
        require(output[label]==report[label],'earlier_guard_summary_inconsistent_with_actual_renderer_originals')
    old=archives['natural','A']['production'][1]
    new=archives['natural','B']['production'][1]
    checks={}
    for label,base,update in (('declared_over_cap_success',new,{'last_accepted':CAP+1}),
                              ('declared_refusal_below_cap',old,{'first_refused':CAP-1}),
                              ('wrong_sample_increment',old,{'refused_increment':0}),
                              ('wrong_bound',new,{'cap':CAP+1}),
                              ('wrong_same_camera_for_valid_meter',new,{'view':old['view']})):
        altered={**base,**update}
        try:
            validate_camera_pair(base,altered)
        except ValueError as exc:
            checks[label]=str(exc)
        else:
            raise ValueError('formal_same_camera_admission_accepted_negative/'+label)
    return output,raw_pairs,checks


def run(root):
    a,eng,ind,runtime=source_inputs(root)
    try:
        history=old_history(eng,ind,a)
        fixed,originals,negative=guards(eng,ind,a,runtime)
        report={'passed':True,'prior_frozen_admitted':False,'prior_formal_slots':{'planned':2,'started':0},
                'source':runtime,'historical_labels':len(history),'historical_actual_packets_reused':2*len(history),
                'historical_packets':history,'true_fixed_camera_pairs_reused':4,'same_camera_guard':fixed,
                'fixed_camera_originals':originals,'rejected_controls':negative,
                'prior_archives':[eng.archive,eng.index,ind.archive,ind.index],
                'new_business_calls':0,'new_Blender_starts':0,'new_model_calls':0}
        emit(root/'preflight/RECOVERY_ADMISSION.json',report)
        print(json.dumps({'passed':True,'historical_packets':388,'true_fixed_camera_pairs':4,
                          'negative_controls':negative},ensure_ascii=False))
    finally:
        eng.bundle.close()
        ind.bundle.close()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda value:Path(value).resolve(strict=True))
    run(cli.parse_args().root)
