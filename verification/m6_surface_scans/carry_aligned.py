"""Reshoot on the old cameras after the planned equality check failed."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,pin,need,verify,loaded,sources_lock,verify_sources,ensure_isolated
from carry_shoot import ORIGINALS,mr,lab

FIRST='2e0087080d7352a93f21d4c1e980641575f6b410e599279e9ce4536e64f015f4'


def main(root,sub):
    out=root/sub
    need(out.resolve().parent==root and sub.startswith('carry_photo_'))
    base=pin(root/'carry_photo_001/SUMMARY.json')
    need(base['sha256']==FIRST)
    d=loaded(base)
    data=loaded(d['plan'])
    engine=data['binary']
    src=sources_lock([HERE/f for f in ['carry_aligned.py','carry_aligned_host.py','mixed_host.py',
          'mixed_render.py','direct_lamp.py','native_probe.py','lab.py']])
    out.mkdir()
    head=save(out/'STUDY.json',dict(mismatch=base,reason='both camera transforms differ',
         remedy='open each original scene unchanged and attach only the read-back study mesh',
         reissue='all 72, same resolution, seed, physical lamp settings. No on-disk edits',methods=src))
    jobs={}
    for n,sha in ORIGINALS.items():
        old_img=data['original'][n]
        need(old_img['sha256']==sha)
        old=loaded(old_img)
        plan=loaded(old['order'])
        initial=loaded(d['jobs'][n])
        mis=loaded(initial['evidence']['shots'])
        m=loaded(mis['order'])
        for key in ('views','seed','samples','lights'):
            need(m[key]==plan[key])
        cameras={}
        for view in m['views']:
            key='first_'+view
            matrix=cameras[view]=old['results']['before'][key]['camera']
            need(matrix!=mis['results']['before'][key]['camera'])
        req=m|dict(original=plan['files'],stamp=head,cameras=cameras,
                   initial={tag:r['arrays']for tag,r in old['states'].items()})
        folder=out/n
        folder.mkdir()
        job=save(folder/'EXPOSURES.json',req)
        result=lab.batch(folder,'matched',engine,HERE/'carry_aligned_host.py',verify(job),job['sha256'])
        score=mr.inspect(job,result)
        new=loaded(score['shots'])
        for role in req['files']:
            for tag,entry in new['results'][role].items():
                for item in ['camera','lights']:
                    need(entry[item]==old['results'][role][tag][item])
        jobs[n]=save(folder/'SCORE.json',dict(evidence=score,reference=initial['reference']))
        print(n,{k:(v['squared_before'],v['squared_after'])for k,v in score['chart'].items()},flush=True)
    verify_sources(src)
    print(save(out/'SUMMARY.json',dict(plan=head,jobs=jobs)))


if __name__=='__main__':
    ensure_isolated()
    main(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
