"""Reconcile each 108 process wire, including failed starts and unacknowledged id=4 requests."""
from ordinary108 import ENG,read,pin,put,ensure
from interruption108 import lines
from collections import Counter
from base64 import b64decode
from hashlib import sha256
import json

def load_frame(record):
    response=read(record)['response']['result']['result']
    return json.loads(response.split('094_NATIVE=',1)[1])

def protected():
    slot=ENG/'b_shared_001/shared'
    actors=load_frame(slot/'NATIVE_BEFORE.json')
    ensure(actors==load_frame(slot/'NATIVE_FINAL.json'),'Changed original user')
    keys=('Registered surface','Independent UV user')
    materials={k:actors['meshes'][k]['materials'][0]['texture_nodes'] for k in keys}
    ensure(materials[keys[0]]==materials[keys[1]],'Independent base colour does not match')
    v=read(ENG/'b_visibility_002/foreground/FORECAST.json')['value']['footprint']
    old=read(ENG/'b_artec_001/texture/FORECAST.json')['value']['footprint']
    def selected(x):return {tuple(z['texel_top_left']) for z in x['proposed']}
    blocked=[z for z in v['retained'] if 'blocker' in z]
    blocked_sites={tuple(z['texel_top_left']) for z in blocked}
    ensure(not selected(v)&blocked_sites and selected(v)<=selected(old),'Restricted point promoted')
    return dict(untouched_shared_nodes=materials,blocked=blocked,held_relative_to_original=sorted(selected(old)-selected(v)))

def tally(slot):
    srv=slot/'production'
    tx=lines(srv/'TX.jsonl')
    rx={x['id']:x for x in lines(srv/'RX.jsonl')}
    calls=[]
    for request in tx:
        i=request['id']
        params=request['params']
        call=request['method']=='tools/call'
        if call:
            ensure(params['name']=='human_eye_local_refine' and
                   params['arguments']['op']=='assess_skin_appearance','Unexpected write operation')
        blocks=rx.get(i,{}).get('result',{}).get('content',[])
        blobs=[b64decode(b['data'],validate=True) for b in blocks if b['type']=='image']
        clock=srv/f'{i:03d}_CLOCK.json'
        ensure(clock.exists()==(i in rx),'Timing or response missing')
        elapsed=None
        if clock.exists():
            c=read(clock)
            elapsed=c['received_ns']-c['start_ns']
        calls.append(dict(id=i,action='forecast' if call and params['arguments'].get('compare_surround_reference')
                          else 'gallery' if call else request['method'],response=i in rx,business=call,
                          elapsed_ns=elapsed,images=[dict(bytes=len(k),sha256=sha256(k).hexdigest()) for k in blobs]))
    result=read(slot/'RESULT.json') if (slot/'RESULT.json').exists() else None
    record=None
    if result:
        native=result['owned_close']
        actual=read(srv/'CLOSED.json')
        ensure(not actual['forced'] and actual['exit_code']==0 and actual['reader_closed'] and
               not native['forced'] and native['process_reaped'] and not native['released_port']['any_listener'] and
               result['native_unchanged'] and result['source_unchanged'],'Missing closure')
        record=dict(wall_ns=result['wall_ns'],close_ns=native['elapsed_ns'],host_ns=result['host_ready_ns'],
                    client_ready_ns=result['client_ready_ns'],blender=native['pid'],stdio=actual['pid'],
                    port=read(slot/'ARMED.json')['blender']['port'],no_listener=True)
    return dict(location=str(slot),result=record,tx=pin(srv/'TX.jsonl'),rx=pin(srv/'RX.jsonl'),calls=calls)

def summary(rows):
    requests=[c for row in rows for c in row['calls']]
    images=[i for c in requests for i in c['images']]
    return dict(requests=dict(Counter(c['action'] for c in requests)),
                responses=dict(Counter(c['action'] for c in requests if c['response'])),
                unreturned=[r['location'] for r in rows if not all(c['response'] for c in r['calls'])],
                inline_images=len(images),image_bytes=sum(i['bytes'] for i in images),
                distinct_png_sha256=len(set(i['sha256'] for i in images)),
                sum_elapsed_ns_by_op={k:sum(c['elapsed_ns'] or 0 for c in requests if c['action']==k)
                                      for k in sorted(set(c['action'] for c in requests))},
                normal_close_ns=sum(r['result']['close_ns'] for r in rows if r['result']))

if __name__=='__main__':
    entries={s.parent.parent.name:tally(s.parent) for s in sorted(ENG.glob('*/*/ARMED.json'))}
    totals=summary(entries.values())
    combined=read(ENG/'ORDINARY_108.json')['all_attempts']
    ensure(all(sum(x[t]['bytes'] for x in entries.values())==combined['wire_'+t+'_bytes'] for t in ('tx','rx')),
           'Wire length mismatch')
    ensure(sum(totals['responses'][op] for op in ('forecast','gallery'))==combined['replies'] and
           sum(totals['requests'][op] for op in ('forecast','gallery'))==combined['attempts'],'Wrong totals')
    print(totals)
    print(put(ENG/'WIRE_COST_108.json',dict(rows=entries,totals=totals,controls=protected(),
          audit=pin(ENG/'ORDINARY_108.json'),sidecar=pin(ENG/'SIDE_CAR_108.json'))))
