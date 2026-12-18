"""Pure readback. Use --raw <local experiment root> for whole-head checks."""
import argparse,sys,json,time,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capsule,judge as j,ablation,challenge_score as sc,clearance,reuse
import switch_check as sw,native_audit as native,audit_design,audit_policy,test_policy
from crosscheck import demand

CAP='5f4d1618fde35cde9ff8b167209714152e2ad0511f28cfc56838d54c055d6d6b'
SWITCH='156c062ca94e848db1228fc32614f498c1865a64433a4a7601ee8f8b52dc0321'


def audit(root,dense,sections):
    def run(name):
        if not sections or name in sections:
            print('checking',name,flush=True)
            return True
        return False
    if run('theory'):
        suite=unittest.defaultTestLoader.loadTestsFromModule(test_policy)
        demand(unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())
        print(audit_policy.audit(),audit_design.run(HERE/'bounds.json.gz'),flush=True)
    if run('read'):
        table={k:j.inspect(root,k,dense)for k in j.PINS}
        demand(table==j.load(root/'SCORES_001.json',ablation.PIN))
    if run('actions'):
        demand(ablation.verify(root)==j.load(root/'FOLLOW_SCORE.json'))
        if dense:
            demand(clearance.run(root)==j.load(root/'CLEARANCE.json'))
    if run('separate'):
        s=root/'challenge_001'
        actual=sc.evaluate(root,reuse.LOCK,s,reuse.SEAL,dense)
        scored=j.load(s/'INDEPENDENT.json',reuse.SCORE)
        demand((scored if dense else sc.simple(scored))==actual)
        demand(reuse.describe(root)==j.load(root/'REUSE.json'))
    if run('physical'):
        for tag in ('clear','boundary','bench'):
            native.read(root,tag)
        if dense:
            import loop_order
            for k,t in loop_order.PINS.items():
                import gzip
                order=json.loads(gzip.decompress(j.valid(root/'ORDER.json.gz',sw.ORDER)))
                demand(loop_order.capture(root,k)==order[k])
            demand(native.run(root)==j.load(root/'NATIVE_SCORE.json',sw.REFERENCE))
        obs=sw.report(root)
        demand(json.loads(json.dumps(obs))==j.load(root/'SWITCH_SCORE.json',SWITCH))
        # Preserve the first negative interoperability result.
        read=j.load(root/'external_read_001/READ.json',sw.CURRENT)
        demand(read['changed_cases']==4 and read['distinct_choice_count']==4)
        demand({k for k,r in obs['public'].items()if not r['stable']}==set(obs['observed']))
        for group,counts in [('first',(388,388)),('public',(93,89))]:
            t=obs[group]
            demand((len(t),sum(r['stable']for r in t.values()))==counts)
        print('retained counterexamples',sorted(obs['observed']))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    opt=argparse.ArgumentParser()
    opt.add_argument('--raw',type=Path)
    opt.add_argument('--only',nargs='+',choices=('theory','read','actions','separate','physical'))
    a=opt.parse_args()
    t=time.perf_counter()
    if a.raw:
        for name in capsule.selected(a.raw):
            j.valid(a.raw/name)
        data=a.raw
    elif a.only==['theory']:
        data=None
    else:
        data=capsule.open_ledger(HERE/'stencils.xz',CAP)
    audit(data,a.raw is not None,a.only)
    print('PASS requested audits', 'full geometry'if a.raw else 'compact',round(time.perf_counter()-t,3))
