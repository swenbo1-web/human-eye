"""Verify both App and service traffic, all five sets of delivered paths, and the in-file readback."""
from pathlib import Path
import json
from hashlib import sha256
from PIL import Image
from engineering import ROOT, read, checked, wire, delivery, accepted, measure
from effects import sha, rgb

HERE=Path(__file__).resolve().parent
P=ROOT/'consumer/p001/7618e8c3'


def main():
    data=read(P/'APP_ZERO_MODEL_ATTESTATION.json')
    assert data['fs_sandbox']=='read-only' and read(P/'RESULT.json')['count_actual_turns']==0
    assert not data['closes']['app']['forced'] and data['closes']['app']['exit_code']==0
    assert read(checked(data['closes']['owner_exit']))['status']=='pass'
    app=list(wire(P/'app_protocol',app=True))
    calls=[]
    transport=set()
    for d in (P/'service_wire').iterdir():
        calls.extend(wire(d,'IN','OUT'))
        for name in ('IN','OUT'):
            with (d/(name+'.jsonl')).open('rb') as records:
                transport.update(sha256(line).hexdigest() for line in records)
    assert len(app)==len(calls)==len(data['actual_business'])==7
    labels=('COLOUR_GALLERY','LAYER_ASSESSMENT','COLOUR_TRIAL','COLOUR_FOUR_IMAGES','COLOUR_REVIEW','COLOUR_SAVE','COLOUR_VERIFY')
    audit=[]
    for a,b,t,name in zip(app,calls,data['actual_business'],labels,strict=True):
        assert a[1:6]==b[1:6] and not a[3] and t['admitted']==1
        assert t['request_sha256'] in transport and t['response_sha256'] in transport
        assert a[1]['op']==t['op'] and len(a[4])==t['actual_png_blocks']
        body=read(P/('ACTUAL_'+name+'.json'))
        assert a[1]==body['request'] and a[2]==body['body']
        audit.append(dict(app_id=a[0],service_id=b[0],op=t['op'],png_blocks=len(a[4]),
                          elapsed_ns=t['wire_returned_ns']-t['wire_sent_ns']))
    g,a,v,frames,review,save,verify=[x[2] for x in calls]
    assert [r['png_blocks'] for r in audit]==[4,3,0,4,0,0,0]
    assert a['next_requests']['try_colour']==calls[2][1]
    assert calls[2][1]['protection']=='material_and_improvement'
    accepted(a,v,frames,review)
    result=delivery(save,verify,g,frames)
    assert checked(data['delivery'])==Path(save['path'])
    cold=read(HERE/'COLD.json')['b_new_001']
    sw=verify['verification']['readback']['texture_hash_by_switch']
    trial=ROOT/'engineering/b_new_001/texture'
    for d in (P,trial):
        matching=[p for p in d.rglob('corrected-colour.png') if sha256(p.read_bytes()).hexdigest()==sw['1']]
        assert matching and all(sha(rgb(p))==cold['correction_rgb_sha256'] for p in matching)
    planned=read(trial/'DRAFT_ORIGINALS.json')['value']['originals_delivery']['files']
    actual=frames['originals_delivery']['files']
    assert len(actual)==4 and [(p['role'],checked(p).read_bytes()) for p in actual]==[(p['role'],checked(p).read_bytes()) for p in planned]
    assert a['footprint']['proposed']==read(trial/'FORECAST.json')['value']['footprint']['proposed']
    assert a['surround_reference']['uniform_half']['kept_channel']=='G'
    directory=read(ROOT/'intake/OPENABLE.json')
    checked(directory['page'])
    for case in directory['cases']:
        for f in case['retained']:
            checked(f)
    groups=[result]+[entry for entry in read(HERE/'ENGINEERING.json')['ordinary'].values() if 'original_links' in entry]
    paths=set()
    for r in groups:
        assert len(r['original_links'])==5
        for p in map(Path,r['original_links'].values()):
            assert p.is_file()
            paths.add(p)
            if p.suffix=='.png':
                with Image.open(p) as pic:
                    pic.load()
                    assert pic.size==(1440,1440)
            else:
                assert p.suffix=='.blend' and sha256(p.read_bytes()).hexdigest()==r['saved_sha']
    assert len(paths)==25
    out=dict(app_wall_ns=data['wall_ns'],business=audit,model_turns=0,result=result,
             measure=measure(calls[1][1],a),switches=sw,verified_paths=len(paths),four_actual_review_png_match=True,
             original_and_held_out_files_separate=True,operator_only=True)
    print(len(audit),len(paths),sw)
    (HERE/'APP.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    main()
