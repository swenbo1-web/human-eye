"""The full timing receipt is on disk. Continue from the completed 1H send."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,read,verify,loaded,need,ensure_isolated,verify_sources
import prospect_resume as prev
import prospect_names
import prospect_owner as po

RECEIPTS=dict(prev.FIRST)
RECEIPTS.update({
    'RECOVERY.json':'1062b10436173d10155e63eaf05ca3eef84438ef7db693f618ae24ef8a392aea',
    'study_1C/OUTCOMES.json':'ed282d9f3aef4424c13dd4f1001b98bd8e3e653ff97bc36cc6aba6d5fbd04a03',
    'response_1H/SENT.json':'3836726c34f029aed5bfafb292dffe13b244116146c213b3d49a3b4d381f637d',
    'response_1H/tick.receipt.json':'6ec0b13fc185a48f398312bf45dcea24473d42b2c1337fd8d05f24f8993e9952'})
original=po.sensor.record


def duration(folder,tag,*args):
    run=original(folder,tag,*args)
    receipt=read(folder/(tag+'.receipt.json'))
    need(all(receipt[k]==run[k]for k in ('pid','returncode','log')) and not receipt['returncode'])
    return dict(run,elapsed_s=receipt['elapsed_s'])


def inspect(folder):
    refs={k:pin(folder/k)for k in RECEIPTS}
    need(all(r['sha256']==RECEIPTS[k]for k,r in refs.items()))
    verify_sources(loaded(refs['RECOVERY.json'])['guard'])
    saved=loaded(refs['response_1H/SENT.json'])
    captured=loaded(saved['capture'])
    assigned=loaded(captured['commit'])
    need(assigned['previous']==refs['study_0_/OUTCOMES.json'])
    plans=loaded(assigned['previous'])['outcomes']
    seen=loaded(saved['ticks'])
    work=saved['items']
    need(set(work)==set(seen)==set(assigned['questions'])and saved['reads']==len(work)==38)
    prospect_names.install()
    for k,r in work.items():
        cmd=assigned['questions'][k]
        order=loaded(plans[k])['next']['H']['plan']
        need(cmd['ids']==order['additional'] and cmd['source']==r['source'])
        t,=r['history']
        bill=loaded(t)
        need(cmd==bill['context']and bill['values']==seen[k])
        po.pc.verify_reply(bill)
    return refs,work


def proceed(root,dep):
    out=root/'prospect/response_prospect'
    refs,work=inspect(out)
    methods=po.pi.tools()
    saved=save(out/'CLOCK.json',dict(before=refs,methods=methods,time_ns=time.time_ns(),
               error="KeyError: 'elapsed_s'",location="diagnostic print after H sent",
               change="use the actual recorded subprocess timing, no new first reads"))
    po.sensor.record=duration
    info=loaded(refs['LOCK.json'])
    cases=loaded(refs['ISSUED.json'])['cases']
    start=time.perf_counter()
    chains={arm:[refs['study_0_/OUTCOMES.json']]for arm in po.pc.ARMS}
    chains['C'].append(refs['study_1C/OUTCOMES.json'])
    chains['H'].append(prev.solver(root,dep,out,info,'H',1,work))
    for level in (4,16):
        for arm in po.pc.ARMS:
            verify_sources(methods)
            batch=po.additional(info,arm,level,chains[arm][-1],cases,out)
            if batch:
                chains[arm].append(prev.solver(root,dep,out,info,arm,level,batch))
    for arm,items in chains.items():
        need(all(loaded(c)['next'][arm]['decision']!='ask'for c in loaded(items[-1])['outcomes'].values()))
    verify_sources(methods)
    return save(out/'SEALED.json',dict(protocol=refs['LOCK.json'],issued=refs['ISSUED.json'],policies=chains,
                end_ns=time.time_ns(),recovery=refs['RECOVERY.json'],clock=saved,resumed_s=time.perf_counter()-start))


if __name__=='__main__':
    ensure_isolated()
    print(proceed(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True)))
