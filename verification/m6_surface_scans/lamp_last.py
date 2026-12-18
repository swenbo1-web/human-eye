"""Post-hoc re-centering on the last code. Use no unobserved truths."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,read,save,pin,ensure_isolated,sources_lock
import lamp_interior as inside
import numpy as np

FIRST='021f1fa4f9420db485e72744fba3a55ba536baf195c5ce5b02bcd464d9bf5dff'


def follow(root,dep,sub):
    ensure_isolated()
    start=time.perf_counter()
    need(Path(sub).name==sub and sub.startswith('recenter_'))
    out=root/sub
    out.mkdir()
    seen=set()
    def audit(event,args):
        if event=='open'and isinstance(args[0],str)and args[0].endswith('.json.gz'):
            seen.add(Path(args[0]).name)
    sys.addaudithook(audit)
    book=inside.ls.io.unbox(HERE/'interior_reply.json.gz',FIRST)
    todo=[(b['i'],b['x'])for b in book['details']if b['status']=='open']
    (i,x),=todo
    j,a,_,_,_=inside.br.inputs()
    _,_,r=next(row for row in inside.requests('reply')[0]if row[:2]==(i,x))
    inside.cones.runtime(dep)
    inside.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=inside.ex.post.live(root,inside.CASE)
    mark=save(out/'TASK.json',dict(prior=FIRST,i=i,x=x,offset=0.,posthoc=True,
              methods=sources_lock([HERE/name for name in ('lamp_last.py','lamp_interior.py','lighting_balance.py')])))
    note=inside.inside(j,a|{i:x},view,r['witness'],np.asarray(r['relaxation']),0.)
    need(seen=={'later.json.gz',inside.ls.W[0],'light_positions.json.gz','beam.json.gz',
                'light_codes.json.gz','interior_reply.json.gz'})
    p=save(out/'FINISH.json',dict(note,i=i,x=x,method=mark,seen=sorted(seen),seconds=time.perf_counter()-start))
    print(i,x,note['status'])
    f=out/'last_reply.json.gz'
    inside.pack.export(f,dict(schema=1,units='metres',prior=FIRST,i=i,x=x,source=p['sha256'],result=note))
    return pin(f)


if __name__=='__main__':
    print(follow(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
