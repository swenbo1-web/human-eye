"""Match the read-only estimate to the actual first render and the unchanged old proposal."""
from pathlib import Path
from ordinary108 import ENG,read,put,pin,ensure
from audit105 import pixels


def validate(path):
    slot=path.parent
    observed=read(path)['value']
    query=observed.get('photo_direction_research')
    if not query or not query.get('detail'):
        return dict(evidence=pin(path),mode='no_research_detail',reason=observed.get('error',observed.get('reason')))
    source=observed['surround_reference']
    first=source.get('uniform_half')
    binding=first['initial_binding'] if first else source['response_binding']
    views=first['initial_views'] if first else source['views']
    pid=first['initial_render_process']['pid'] if first else source['render_process']['pid']
    frame,=[read(f)['frames'] for f in slot.rglob('RENDER_RESULT.json') if read(f)['pid']==pid]
    proposed=observed['footprint']['proposed']
    old=[{**{k:v for k,v in t.items() if k!='full_delta_rgb'},'delta_rgb':t['full_delta_rgb']} for t in proposed] if first else proposed
    audit=read(query['detail']['path'])
    ensure(query['response']==audit['response']==binding and old==audit['rows']
           and audit['sources']==views,'Different first proposal, source, or session')
    profile=audit['inverse']['sampling']
    xref={tuple(x['texel_top_left']):set(x['native_faces']) for x in old}
    counts={}
    photos={x['role']:x for x in source['originals_delivery']['files']}
    for label,dataset in audit['views'].items():
        image=frame['front' if label=='front' else 'target_angle']
        before,full=(pixels(image[k]['source_image']) for k in ('source','candidate'))
        target=pixels(photos[label+'_registered_reference'])
        service=profile[label]
        ensure(len(dataset['samples'])==service['rows'],'Unexpected sample total')
        used=set()
        total_taps=0
        unlocked=0
        columns={p:0 for p in xref}
        for x,y,f,position,uv,taps,rgb in dataset['samples']:
            ensure((x,y) not in used and rgb==[im[y,x].tolist() for im in (before,full,target)],'Bad pixel values')
            used.add((x,y))
            ensure(len(taps)==4 and abs(sum(k for u,v,k in taps)-1)<1e-9,'Wrong filter')
            total_taps+=len(taps)
            free=[(u,v) for u,v,k in taps if (u,v) in xref]
            ensure(free and all(f in xref[z] for z in free),'Unverified face or outside the original estimable domain')
            for z in free:
                columns[z]+=1
            unlocked+=len(free)
        counts[label]=dict(original_rgb_rows=len(used),free_taps=unlocked,known_taps=total_taps-unlocked,
                           columns_positive=sum(n>0 for n in columns.values()),excluded=dataset['rejected'],
                           raster_tests=dataset['raster_tests'])
    rank_ok=all(profile[v]['rank']==len(old) for v in ('front','oblique','joint'))
    condition=profile['joint']['condition']
    eligible=rank_ok and condition is not None and condition<=10
    ensure(query['eligible']==eligible==audit['inverse']['eligible'],'Unexplained sampling decision')
    return dict(evidence=pin(path),detail=pin(query['detail']['path']),status=query['status'],
                tied_to_first_render=True,columns=len(old),sampling=query['sampling'],views=counts,
                native_readonly_ns=query['elapsed_ns'],sampling_ns=audit['sampling_ns'],solve_ns=audit['solve_ns'],
                unverified_components=query['unverified_components'])


if __name__=='__main__':
    results={f.parent.parent.name:validate(f) for f in sorted(ENG.glob('*/*/FORECAST.json'))}
    print(put(ENG/'SIDE_CAR_108.json',results))
