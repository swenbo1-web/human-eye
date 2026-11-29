"""Challenge the independent decision trace and public pixel check with closed original packets."""
from copy import deepcopy
from pathlib import Path
import json
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from allocation_inputs import prior
from allocation_evidence import audit_schedule,public_evidence

def main():
    root=HERE.parents[1];loc=root/'preflight/installed_regression/t18/B'
    cap=prior.read(loc/'CAPTURE.json');prod,=prior.read(loc/'WORK.json')['producer']
    rx,=[j for raw in (loc/'RX.bin').read_bytes().splitlines() if 'content' in (j:=json.loads(raw)).get('result',{})]
    content=rx['result']['content'];body=json.loads(content[0]['text']);img=content[1]
    assert audit_schedule(prod,True)['confirmed_by_view']['RECTANGULAR_CHANNEL_2']==20
    assert public_evidence(body,img,cap)['selected_pixels']==99
    checked=[]
    def fail(name,fn):
        try:fn()
        except (AssertionError,ValueError,IndexError,KeyError) as exc:checked.append(dict(case=name,error=type(exc).__name__))
        else:raise AssertionError('unexpected acceptance '+name)
    def schedule(name,edit):
        p=deepcopy(prod);loc=p['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
        edit(loc,loc['foreground_feedback']['batches'])
        fail(name,lambda:audit_schedule(p,True))
    def expose(name,edit):
        p=deepcopy(body);edit(p);fail(name,lambda:public_evidence(p,img,cap))
    schedule('skip the first untested view',lambda l,b:b[1].update(candidate=b[2]['candidate']))
    schedule('switch after seeing future hits',lambda l,b:b[3].update(candidate=b[0]['candidate']))
    schedule('borrow one hit from another view',lambda l,b:b[-1].update(candidate_hits=b[-1]['candidate_hits']+1))
    schedule('claim 65 shared extra addresses',lambda l,b:b[-1].update(total_samples=65))
    schedule('conceal a reserved allowance',lambda l,b:b[0].update(reserved_samples=8))
    schedule('claim a different excluded address count',lambda l,b:b[0].update(excluded_centres=b[0]['excluded_centres']+1))
    schedule('change the surviving set size',lambda l,b:b[0].update(available_after_update=7))
    schedule('change which angle qualified',lambda l,b:l.update(selected_candidate=b[0]['candidate']))
    def move_pixel(l,b):
        rows=l['candidates'][b[0]['candidate']]['samples'];x=rows[0]
        x['row'],x['column']=rows[1]['row'],rows[1]['column']
    schedule('repeat one pixel under the same camera',move_pixel)
    expose('wrong frame reference',lambda d:d['facts']['focus']['sample'].update(image_ref='unbound'))
    expose('other source in the same object',lambda d:d['facts']['focus']['sample']['sampled_pixel'].update(source_triangle_index=1))
    expose('off-target pixel',lambda d:d['facts']['focus']['sample']['sampled_pixel'].update(row=0,column=0))
    expose('wrong geometry generation',lambda d:d['facts']['focus']['region_ref'].update(document_epoch='past'))
    expose('missing pick in a complete answer',lambda d:d['facts']['focus']['sample'].pop('sampled_pixel'))
    expose('claim whole-surface visibility',lambda d:d['facts']['focus'].update(complete_surface_visibility='complete'))
    expose('PNG digest substitution',lambda d:d['frames'][0].update(image_sha256='0'*64))
    prior.write(HERE/'NEGATIVE.json',checked);print(len(checked),len(set(r['case'] for r in checked)))
if __name__=='__main__':main()
