"""After all arms have closed, read the actual full heights once and archive the receipts."""
from pathlib import Path
import time,sys,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,verify,verify_sources,loaded,save,need,read,ensure_isolated
import prospect_owner as po
from prospect_protocol import ARMS
import response_run as sensor
import pack


def reveal(home,sha):
    where=home/'prospect/response_prospect'
    cert=pin(where/'SEALED.json')
    need(cert['sha256']==sha)
    closure=loaded(cert)
    conf=loaded(closure['protocol'])
    verify_sources(conf['methods'])
    need(set(closure['policies'])==set(ARMS))
    for arm,chain in closure['policies'].items():
        open_set=set(conf['order'])
        for part in chain:
            links=loaded(part)['outcomes']
            need(set(links)==open_set)
            open_set={k for k,r in links.items()if loaded(r)['next'][arm]['decision']=='ask'}
        need(not open_set)
    after=where/'response_reveal'
    after.mkdir()
    sources=loaded(closure['issued'])['cases']
    request={k:dict(ids=[0],records=[o],call=secrets.token_hex(16))for k,o in sources.items()}
    opened=save(after/'UNSEAL.json',dict(clock_ns=time.time_ns(),before=cert,requests=save(after/'REQUESTS.json',request),
                       output='ARRAYS.json'))
    sensor.record(after,'truth',conf['blender'],'reveal',opened)
    ref=pin(after/'ARRAYS.json')
    raw=loaded(ref)
    for k,item in request.items():
        need(item['call']==raw[k]['call']and len(raw[k]['answers'])==1 and
             raw[k]['answers'][0]['source']==sources[k]['file']['sha256'])
    need(set(raw)==set(request))
    return save(after/'OPENED.json',dict(preceded_by=opened,actual=ref,closed_ns=time.time_ns()))


def condense(home,sha):
    path=home/'prospect'
    folder=path/'response_prospect'
    after=folder/'response_reveal'
    opened=pin(after/'OPENED.json')
    need(opened['sha256']==sha)
    raw=loaded(opened)
    seal=loaded(raw['preceded_by'])['before']
    info=loaded(seal)
    conf=loaded(info['protocol'])
    verify_sources(conf['methods'])
    private=pin(path/'PRIVATE.json')
    need(private['sha256']==loaded(conf['prior'])['secret_sha256'])
    truth=loaded(raw['actual'])
    histories={}
    tests={}
    events={}
    known={}
    for arm,chain in info['policies'].items():
        events[arm]=[]
        for n,item in enumerate(chain):
            state=loaded(item)
            ref=state['request']
            name=verify(ref).parent
            log=pin(name/'solver.receipt.json')
            need(not loaded(log)['returncode'])
            seen=state['outcomes']
            msg=loaded(ref)
            work=loaded(msg['batch'])
            timing=dict(worker=loaded(log)['elapsed_s'],duration=state['elapsed_s'],evidence=item,
                        step=msg['step'],stream=msg['arm'],cases=list(work),reads=0)
            if n>0:
                d=folder/('response_'+str(msg['step'])+arm)
                sent=read(d/'SENT.json')
                need(sent['items']==work)
                reported=loaded(sent['ticks'])
                issued=loaded(loaded(sent['capture'])['commit'])
                need(issued['previous']==chain[n-1])
                timing.update(cold=read(d/'tick.receipt.json')['elapsed_s'],reads=sent['demand'],
                              tick=sent['ticks'],signed=loaded(sent['capture'])['commit'])
            events[arm].append(timing)
            for k,s in seen.items():
                rec=loaded(s)
                entry=work[k]
                need(entry==rec['source'])
                hist=[loaded(x)for x in entry['history']]
                if n>0:
                    need(hist[-1]['values']==reported[k]and issued['questions'][k]==hist[-1]['context'])
                if n==0:
                    known.setdefault(k,entry['source'])
                    need(known[k]==entry['source'])
                tag=s['sha256']
                histories.setdefault(k,{}).setdefault(arm,[]).append(tag)
                tests[tag]=dict(actions=rec['next'],evidence=rec['terminal'],stage=msg['step'],
                                stream=msg['arm'],history=hist,prior_heights=rec['prior_heights'],
                                window=rec['window'],cost=rec['start_to_result_s'])
    need(set(histories)==set(truth))
    out=after/'prospect_evidence.json.gz'
    pack.export(out,dict(schema=1,units='metres',charts=conf['charts'],opened=opened,protected=seal,
                salt=loaded(private)['randomness'],source=known,actual=truth,
                histories=histories,measurements=tests,events=events))
    return pin(out)


if __name__=='__main__':
    ensure_isolated()
    mode,root,sha=sys.argv[1:]
    print({'reveal':reveal,'condense':condense}[mode](Path(root).resolve(strict=True),sha))
