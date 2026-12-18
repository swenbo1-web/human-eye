"""Check offline receipt identity including collision results, excluding both local timers."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import read,save,pin,verify,verify_sources,need,loaded,ensure_isolated
import museum_resume as fix


def run(root):
    m=root/'museum'
    initial=m/'intake_001'
    final=m/'intake_002'
    prior=read(m/'REPAIR_REGISTER.json')
    for ref in [prior['earlier'],prior['code']]:
        verify(ref)
    ref=pin(final/'REGISTERED.json')
    cfg=loaded(loaded(ref)['lock'])
    need(cfg['measure']['sha256']==fix.ORIGINAL)
    verify_sources(cfg['methods'])
    equal=[]
    for p in sorted(initial.glob('*.json')):
        if p.name in ('M341v_FAULT.json','LOCK.json'):
            continue
        a,b=[read(q)for q in (p,final/p.name)]
        if p.stem.startswith('M')and '_'not in p.stem:
            for q in (a,b):
                q.pop('seconds')
                for v in q['intake'].get('inputs',{}).values():
                    v.pop('assessment_s')
                    if 'collision'in v:
                        v['collision'].pop('elapsed_s')
                    verify(v['request'])
                    v['request'].pop('path')
        need(a==b,p.name)
        equal.append(p.name)
    need(len(equal)>40)
    return save(final/'UNCHANGED.json',dict(resume=prior,earlier=pin(initial/'LOCK.json'),
       exclude=['per_input_seconds','assessment_s','collision.elapsed_s','request.path_after_digest_check'],
       matched=equal,script=pin(Path(__file__)),receipt=ref,charts=pin(final/'museum.json.gz')))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True)))
