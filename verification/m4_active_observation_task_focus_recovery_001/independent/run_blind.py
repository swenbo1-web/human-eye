from pathlib import Path
import sys
HERE=Path(r'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001/review/admin')
sys.path.insert(0,str(Path(r'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/review/admin')))
from run_task_only import read, save, session, digest
def main():
    adm=read(HERE.parent/'ADMISSION.json')
    ip=HERE/'inputs/INDEX.json'
    assert digest(ip)==adm['hidden_source_index_sha256'] and digest(HERE/'BASELINE.json')==adm['hidden_baseline_sha256']
    assert digest(HERE/'freeze_quality_inputs.py')==adm['hidden_preparation_sha256']
    res={}
    for k,t in read(ip).items():
        fn=ip.parent/(k+'.json')
        assert digest(fn)==t['input_sha256']
        data=read(fn)
        a=data['arguments']
        assert a['query']=={'mode':'active_observation'} and set(a)=={'query','include_image','response_detail','task_instruction'}
        res[k]=session(HERE/'candidate'/k, {'current':data['capture']}, [dict(label='task',asset='current',arguments=a)],
          runtime=HERE.parents[1]/'install/candidate-site',identity='960856b6e659547ff9f8ae733afa4839f643e3595b94bb955e9ce4040585f7ba')['task']
        print(k,res[k],flush=True)
    save(HERE/'BLIND_EXECUTION.json',res)
if __name__=='__main__': main()
