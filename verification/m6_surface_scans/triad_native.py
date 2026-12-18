"""Actual 3-address readback and cold Blender test on the known P102v-smooth, post reveal."""
from pathlib import Path
import sys,secrets,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,read,loaded,need,hashed,encoded,sources_lock,verify_sources,ensure_isolated
import verify_triad as vt
import prospect_native as pn
import prospect_protocol as pc
import response_run as sensor

VERIFY='587fdd79dd0f7309b18f7c0976a94ad2439cf07e111fe0c4dfe9d4deb8e9c173'


def run(root,where):
    key=vt.tr.CASE
    ids=vt.tr.THREE
    need(where.startswith('pivot_storage')and Path(where).name==where)
    base=root/'prospect'
    original=pin(base/'response_prospect/SEALED.json')
    truth=loaded(loaded(original)['issued'])['cases'][key]
    v=pin(root/'TRIAD_RECHECK.json')
    need(v['sha256']==VERIFY)
    report=loaded(v)
    a,d=pn.vp.load()
    need(original['sha256']==d['protected']['sha256']and d['source'][key]==truth['file']['sha256'])
    p=base/where
    p.mkdir()
    lock=save(p/'LOCK.json',dict(arm='known_three',read_ids=ids,stream=key,audit=v,posterior=True,
                      old=original,method=sources_lock(list(HERE.glob('*.py'))),stamp_ns=time.time_ns()))
    land=p/'response_known'
    land.mkdir()
    token=secrets.token_hex(16)
    q=save(land/'REQUESTS.json',{key:dict(records=[truth],ids=ids,call=token)})
    order=save(land/'REQUEST.json',dict(requests=q,output='TICKS.json',posterior=lock))
    issued=sensor.record(land,'tick',read(root/'runtime/DEPLOY.json')['blender'],'tick',order)
    need(not issued['returncode'])
    ticks=pin(land/'TICKS.json')
    need(loaded(ticks)=={key:dict(call=token,ids=ids,answers=[
        dict(side=0,source=truth['file']['sha256'],values=report['actual'])])})
    raw=vt.open_data()[-1]['tests'][-1]
    proof=pc.io.unbox(HERE/'triad.json.gz',vt.DIGEST)['tests'][-1]
    need(proof==raw and raw['locations']==ids)
    # Populate the shared storage helper with the real supplemental result,
    # without recording it as part of the original acquisition trajectory.
    arm='known_three'
    metadata=dict(source=d['source'],histories={key:{arm:['posterior']}},
                  measurements={'posterior':dict(evidence=proof)})
    stat=dict(ids=ids,stages=[report['checked_tables'][-1]])
    result=pn.store(root,p,key,arm,a,metadata,stat,truth,lock)
    verify_sources(loaded(lock)['method'])
    save_data=save(p/'SUMMARY.json',dict(lock=lock,ticks=ticks,elapsed=time.time_ns()-loaded(lock)['stamp_ns'],
                    actual=result,computed_from=pin(HERE/'triad.json.gz'),read_only_source=original))
    print(save_data)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
