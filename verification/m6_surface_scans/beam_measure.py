"""Open the same scratch reference independently at each selected address.

Different arms may never share the newly returned scalar. This uses an
already disclosed scene. Only address ranking precedes these two reads.
"""
from pathlib import Path
import sys,secrets,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,pin,verify,need,loaded,ensure_isolated,sources_lock,verify_sources
import beam_queries as bq
import reilluminate as relit
import lab,pack,cones,intake


def query(folder,arm,records,ids,binary):
    path=folder/('response_'+arm)
    path.mkdir()
    tag=secrets.token_hex(16)
    data={bq.CASE:dict(call=tag,ids=ids,records=[records])}
    req=save(path/'REQUEST.json',data)
    msg=save(path/'MEASURE.json',dict(requests=req,output='RX.json'))
    proc=lab.batch(path,'tick',binary,HERE/'response_host.py','tick',verify(msg),msg['sha256'])
    out=pin(path/'RX.json')
    value=loaded(out)[bq.CASE]
    note,=value['answers']
    need(value['ids']==ids and value['call']==tag and note['source']==records['file']['sha256']
         and note['side']==0 and len(note['values'])==len(ids) and all(type(i)is int for i in note['values']))
    ticket=save(path/'CHECK.json',dict(request=req,received=out,blender=proc))
    return dict(zip(ids,note['values'])),ticket


def run(root,dep,expected,sub):
    need(Path(sub).name==sub and sub.startswith('obstruction_'))
    mark=pin(root/'sensitivity_001/light_positions.json.gz')
    need(mark['sha256']==expected)
    plan=bq.ls.io.unbox(verify(mark),expected)
    j,answers,y,_=bq.ls.strokes()[bq.CASE]
    entries={int(i):d for i,d in plan['cells'].items()}
    results=bq.order(j,answers,entries)
    need(results['choices']==plan['summary']['choices'])
    loc=results['choices']
    target=loaded(read(root/'x/prospect/response_prospect/SEALED.json')['issued'])['cases'][bq.CASE]
    install=read(root/'runtime/DEPLOY.json')
    cones.runtime(dep)
    intake.install(install)
    d=root/sub
    d.mkdir()
    files=sources_lock([HERE/z for z in ('beam_queries.py','beam_measure.py','RELIGHT.md',
                    'reilluminate.py','response_host.py','radiance_price.py','light_adjust.py')])
    start=save(d/'ASSIGNMENTS.json',dict(source=mark,methods=files,choices=loc,addresses=list(answers),
                   public=True,case=bq.CASE,one_per_arm=True,at_ns=time.time_ns()))
    key=relit.bc.previous(bq.CASE,j)
    view=relit.live(root,bq.CASE)
    notes={}
    reports={}
    for arm,i in loc.items():
        cell={}
        q,p=query(d,arm,target,[i],install['blender'])
        v=next(h for x,h,c in entries[i]if x==q[i])
        if v>bq.GY:
            for cap in ('point','original'):
                began=time.perf_counter()
                solution=relit.Issue(j,answers|q,key,view,3,cap).free()
                elapsed=time.perf_counter()-began
                cell[cap]=dict(solution,elapsed_s=elapsed)
                if solution['trial']:
                    break
        reports[arm]=dict(address=i,reply=q[i],upper_pm=v,tests=cell,measurement=loaded(p)['received']['sha256'])
        notes[arm]=save(d/(arm+'.json'),dict(read=p,answer=reports[arm]))
        print(arm,i,q[i],v,{k:bool(c['trial'])for k,c in cell.items()},flush=True)
    verify_sources(files)
    end=save(d/'CLOSED.json',dict(lock=start,notes=notes))
    pack.export(d/'obstruction.json.gz',dict(schema=1,units='metres',case=bq.CASE,
         choices=expected,report=reports,source=end['sha256'],target=target['file']['sha256']))
    return pin(d/'obstruction.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:]))
