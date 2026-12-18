"""Materialize only the passing arm of the original reference. Private copies only."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,pin,save,read,loaded,verify_sources,sources_lock,ensure_isolated
import verify_budget as vi
import one_more
import relit_native as relit
import lamp_run,bench

PROOF='3a6e4590a46c37ff3e38bb2b7b526f21ac49c8d6c09becb2b29aa23109e37f04'
PREV='38aefb6bf42377598daf854b6e4d6302ae3ab09ea0b345a0c5be5a73e59f8320'


def run(root,sub):
    need(Path(sub).name==sub and sub.startswith('budget_native_'))
    record=pin(root/'BUDGET_RECHECK.json')
    need(record['sha256']==PROOF and vi.check()==loaded(record))
    baseline=pin(root/'beam_native_001/SUMMARY.json')
    need(baseline['sha256']==PREV)
    passed,=[q for q in loaded(record)['rows']if q['name']=='actual'and q['bit']]
    i=passed['i']
    key=one_more.calibration()[2][i]['key']
    scope=vi.io.unbox(HERE/vi.ls.X[0],vi.ls.X[1])
    data=vi.vr.actuals()['X']
    k=vi.ev.CASE
    targets=loaded(read(root/'x/prospect/response_prospect/SEALED.json')['issued'])['cases']
    raw=vi.io.unbox(HERE/'last_cases.json.gz',vi.DATA)
    receipt,=[p for p in raw['records']if p['label']=='actual'and p['i']==i]
    need(receipt['decision']['answer']['choice']==key['sha256']==passed['key'])
    trial=dict(status='constructed',row=dict(key=key))
    end=dict(status='constructed',vertices=passed['geometry']['moved'],key=passed['key'])
    folder=root/sub
    folder.mkdir()
    methods=sources_lock([HERE/n for n in ('budget_storage.py','verify_budget.py','native_probe.py',
          'direct_lamp.py','later_native.py','relit_native.py','lamp_run.py','lab.py','bench.py')])
    head=save(folder/'PRIOR.json',dict(selection=receipt['signal'],proof=record,prior=baseline,
             methods=methods,scope='known case actuated in scratch copy only'))
    action=relit.store(folder,root/'x',k,trial,end,scope,data,receipt['private']['locations'],
                            targets,head,'last')
    files=lamp_run.raw_files(read(root/'x/prospect/native_W_001/SUMMARY.json')['results'][k])
    files['alternative']=loaded(action)['stored']
    record=lamp_run.take(root,folder/'cycle',files,lighting=relit.LIGHTS)
    reference=loaded(loaded(loaded(baseline)['comparison'])['images'])
    check=loaded(loaded(record)['images'])
    identical=0
    for tag in ('before','repeat','goal','after'):
        for angle,photo in check['photos'][tag].items():
            need(np.array_equal(bench.rgba(photo['file']),bench.rgba(reference['photos'][tag][angle]['file'])))
            identical+=1
    verify_sources(methods)
    return save(folder/'SUMMARY.json',dict(action=action,prior=head,comparison=record,
                 measured=passed['geometry'],identical=identical))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
