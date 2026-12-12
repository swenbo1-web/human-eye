"""Re-encode independent Blender witnesses for each real ordinary App selection."""
from collections import Counter
from hashlib import sha256
import json
import sys
from context104 import ROOT,FIX,app,pin,save,read


def verify(folder):
    records=[]
    sessions=Counter()
    for result in sorted((ROOT/'consumer').glob('*/*/RESULT.json')):
        for response in app.responses(result.parent):
            solution=response['body'].get('footprint',{})
            sampling=solution.get('linear_sampling')
            if not sampling:
                continue
            owner='artec' if solution['considered_material_faces']>60000 else 'lee'
            archived=folder/(owner+'.json')
            certain={tuple(r['texel_top_left']) for r in solution['proposed']}
            witnesses=[r for r in read(archived)['rows'] if tuple(r['texel_top_left']) in certain]
            digest=sha256()
            for row in witnesses:
                digest.update(json.dumps(row,sort_keys=True,allow_nan=False).encode())
            assert digest.hexdigest()==sampling["paired_rays_sha256"] and len(witnesses)*2==sampling["ray_hits"]
            sessions[str(result.parent.relative_to(ROOT))]+=1
            records.append(dict(result=pin(result),origin=pin(archived),packet=response['service'],byte_offset=response['actual_offset'],
                                operation=response['request']['op'],paired_rays_sha256=digest.hexdigest(),matched_rays=len(witnesses)*2))
    print(sessions)
    save(folder/'APP_MATCH.json',dict(sessions=sessions,wire=records))


if __name__=="__main__":
    handle=(FIX/sys.argv[1]).resolve(strict=True)
    assert handle.parent==FIX
    verify(handle)
