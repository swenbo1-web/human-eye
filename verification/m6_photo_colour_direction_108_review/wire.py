"""Count actual calls and recover the exact original answer and in-process PNG payloads."""
from observe import R,HERE,pin,read
from hashlib import sha256
import json,base64
from pathlib import Path


def verify():
    root=R/'engineering'
    official=read(root/'ORDINARY_108.json')
    done={root/d['relative']:d for d in official['rows']}
    lost={Path(d['location']):d for d in map(read,root.glob('INTERRUPTION*.json'))}
    assert set(done).isdisjoint(lost)
    out={}
    for f in sorted(root.glob('b_*/*/production/TX.jsonl')):
        slot=f.parent.parent
        wire=f.with_name('RX.jsonl')
        calls,actual={},set()
        with f.open('rb') as lines:
            for line in lines:
                packet=json.loads(line)
                if packet.get('method')!='tools/call':continue
                req=packet['params']
                assert req['name']=='human_eye_local_refine'
                assert req['arguments']['op']=='assess_skin_appearance'
                assert packet['id'] not in calls
                calls[packet['id']]=dict(received=False,png=[])
        with wire.open('rb') as lines:
            for line in lines:
                packet=json.loads(line)
                i=packet['id']
                if i not in calls:continue
                assert i not in actual
                actual.add(i)
                answer=packet['result']
                body=json.loads(answer['content'][0]['text'])
                calls[i].update(received=True,status=body.get('status'),error=answer.get('isError',False))
                if 'photo_direction_research' in body:
                    evidence=body['photo_direction_research']
                    assert evidence['write_authority'] is False and evidence['trial_consumed'] is False
                    assert body['read_only'] and not body['writes']
                for block in answer['content']:
                    if block['type']=='image':
                        payload=base64.b64decode(block['data'],validate=True)
                        assert payload.startswith(b'\x89PNG\r\n\x1a\n')
                        calls[i]['png'].append(sha256(payload).hexdigest())
        missing=sorted(set(calls)-actual)
        if slot in lost:
            assert pin(lost[slot]['raw_rx'])==wire and pin(lost[slot]['raw_tx'])==f
            assert missing==[4] and len(calls)==2
        else:
            rec=done[slot]
            assert not missing and not rec['closed']['exit_code'] and not rec['listener']['owned_listener']
            assert {c['id'] for c in rec['calls'].values()}==actual
            for c in rec['calls'].values():
                assert [p['sha256'] for p in c['inline_png']]==calls[c['id']]['png']
        out[slot.parent.name]=dict(calls=calls,missing=missing,sent=len(calls),received=len(actual))
    assert set(out)=={s.parent.name for s in set(done)|set(lost)}
    totals=official['all_attempts']
    assert sum(x['sent'] for x in out.values())==totals['attempts']==30
    assert sum(x['received'] for x in out.values())==totals['replies']==28
    gallery=read(R/'intake/OPENABLE.json')
    pin(gallery['page'])
    retained=sum(pin(item).is_file() for group in gallery['cases'] for item in group['retained'])
    return dict(reconciled=totals,closed=len(done),interrupted=len(lost),slots=out,retained_gallery_paths=retained)

if __name__=='__main__':
    result=verify()
    print(result['reconciled'],result['retained_gallery_paths'])
    (HERE/'WIRE.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')
