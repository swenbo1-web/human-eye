"""W receipt consolidation after output lock and original truth opening."""
from pathlib import Path
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,need,loaded,read,verify,save,ensure_isolated,verify_sources
import pack


def run(root,before,after):
    base=root/'prospect'
    where=base/'response_alternates'
    stamp=pin(where/'FINISHED.json')
    opened=pin(base/'response_prospect/response_reveal/OPENED.json')
    need(stamp['sha256']==before and opened['sha256']==after)
    z=loaded(stamp)
    ref=loaded(z['evidence'])
    verify_sources(ref['methods'])
    late=loaded(loaded(opened)['preceded_by'])
    need(late['before']==ref['history'])
    forecast=loaded(ref['plan'])
    required=forecast['windows']
    plan=loaded(loaded(forecast['raw'])['lock'])
    verify_sources(plan['rules'])
    session=loaded(late['before'])
    conf=loaded(session['protocol'])
    need(conf['screen']==plan['screen'])
    timeline=[forecast['time_ns'],conf['stamp_ns'],session['finished_ns'],
              ref['start_ns'],z['completed_ns'],late['clock_ns']]
    need(timeline==sorted(timeline))
    sources=loaded(session['issued'])['cases']
    selector={}
    entries={}
    events=[]
    active=set(required)
    for n,index in enumerate(z['chain']):
        r=loaded(index)
        sign=r['request']
        call=loaded(sign)
        folder=verify(sign).parent
        log=read(folder/'solver.receipt.json')
        need(log['returncode']==0 and call['portfolio']==ref['plan'])
        tasks=loaded(call['batch'])
        need(set(tasks)==set(r['outcomes'])==active)
        layer=call['step']
        event=dict(step=layer,scalars=0,keys=list(tasks),worker_s=log['elapsed_s'],
                   seconds=z['seconds'][n],evidence=index)
        if n:
            h=where/('response_'+str(layer)+'H')
            b=read(h/'SENT.json')
            need(b['items']==tasks)
            who=loaded(loaded(b['capture'])['commit'])
            need(who['previous']==z['chain'][n-1])
            observed=loaded(b['ticks'])
            timing=read(h/'tick.receipt.json')
            need(timing['returncode']==0)
            event.update(scalars=b['demand'],cold_s=timing['elapsed_s'],ticks=b['ticks'])
        active=set()
        for k,item in r['outcomes'].items():
            record=loaded(item)
            src=record['source']
            hist=[loaded(t)for t in src['history']]
            need(src==tasks[k]and sources[k]['file']['sha256']==src['source'])
            need(len(hist)==n and record['window']==required[k])
            if n:
                need(hist[-1]['context']==who['questions'][k]and hist[-1]['values']==observed[k])
            if record['next']['H']['decision']=='ask':
                active.add(k)
            key=item['sha256']
            selector.setdefault(k,[]).append(key)
            entries[key]=dict(prior_heights=record['prior_heights'],step=layer,
                         stream=call['arm'],history=hist,evidence=record['terminal'],
                         window=record['window'],actions=record['next'],cost=record['start_to_result_s'])
        events.append(event)
    need(not active and set(required)==set(selector))
    out=where/'alternate_evidence.json.gz'
    pack.export(out,dict(schema=1,units='metres',chart=plan['source']['sha256'],
          before=stamp,main=ref['history'],after=opened,plan=forecast['archive']['sha256'],
          timeline=timeline,histories=selector,measurements=entries,events=events,elapsed_s=z['elapsed_s']))
    return pin(out)


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
