"""A fresh owner read of a fixed, retrospectively selected 16-address set."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,loaded,save,read,verify_sources,sources_lock,need,ensure_isolated
import lab
import beam_measure as sensor
import lighting_sources as ls
import pack

CASE=sensor.bq.CASE
EXTRA=849
DROP=882
PRIOR='3c425b49114f066322f3a22fd8b7862bb8346c9d93ab74fba27bfb153b9b74fd'


def receipt(root):
    return loaded(read(root/'x/prospect/response_prospect/SEALED.json')['issued'])['cases'][CASE]


def solicit(root,folder,arms,dep):
    target=receipt(root)
    reports={}
    for arm,nodes in arms.items():
        data,ticket=sensor.query(folder,arm,target,nodes,read(root/'runtime/DEPLOY.json')['blender'])
        tx=loaded(ticket)
        packet=tx['received']
        directory=folder/arm
        directory.mkdir()
        p=save(directory/'INPUT.json',dict(case=CASE,batch=packet,
            identity=loaded(tx['request'])[CASE]['call'],source_digest=target['file']['sha256'],count=len(data)))
        worker=lab.python(directory,'worker',HERE/'lamp_worker.py',root,dep,p['path'],p['sha256'])
        need(worker['returncode']==0,'worker exited early')
        out=pin(directory/'OUTPUT.json')
        body=loaded(out)
        need(body['signature']==p and body['ids']==nodes)
        reports[arm]=save(directory/'RESULT.json',dict(solve=worker,owner=ticket,output=out))
        print(arm,body['outcome']['status'],round(body['elapsed_s'],3),body['unusual'][:2],flush=True)
    return reports


def finish(reports):
    answers={}
    for arm,d in reports.items():
        r=loaded(d)
        source=loaded(r['owner'])['received']
        payload=loaded(source)[CASE]
        data=loaded(r['output'])
        need(not data['unusual']and payload['ids']==data['ids'])
        answers[arm]=dict(ids=data['ids'],call=payload['call'],observations=payload['answers'][0],
                  digest=source['sha256'],result=data['outcome'])
    return answers


def run(root,dep,sub):
    need(Path(sub).name==sub and sub.startswith('exchange_light_'))
    path=root/sub
    path.mkdir()
    files=sources_lock([HERE/name for name in ('relief_exchange.py','lamp_owner.py','lamp_worker.py',
         'reilluminate.py','beam_measure.py','radiance_price.py','response_host.py','beam_edge.json.gz')])
    book=ls.io.unbox(HERE/'beam_edge.json.gz',PRIOR)
    need(book['final'][str(EXTRA)]['status']=='constructed')
    old=ls.strokes()[CASE][1]
    need(DROP in old and EXTRA not in old and len(old)==16)
    opt={'swap':sorted((set(old)-{DROP})|{EXTRA})}
    record=save(path/'REQUIREMENTS.json',dict(addresses=opt,prior=PRIOR,known=True,methods=files,
                                              created_ns=time.time_ns()))
    reports=solicit(root,path,opt,dep)
    data=finish(reports)
    verify_sources(files)
    ending=save(path/'CLOSED.json',dict(request=record,responses=reports))
    pack.export(path/'swap.json.gz',dict(schema=1,units='metres',source=ending['sha256'],
                 prior=PRIOR,changed=[DROP,EXTRA],cases=data))
    return pin(path/'swap.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
