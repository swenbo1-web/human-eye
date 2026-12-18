"""Assemble complete necessary-bound proof trees including both sides of each test."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,save,pin,loaded,ensure_isolated,sources_lock
import edge_last as el

LAST='26ed525f787fbfe935c11e57dbaa214023b3fbf6c57f7327d842ae1cf012aa05'
BROKEN='b5c014410d29bf950a6054d0d98bf7b7c06ed6cafff5ae66bf1f2951ff11b45f'


def package(root):
    early=el.stage(root,'cover_edges_001',el.EARLY)['rows']
    el.stage(root,'dense_edges_001',el.DENSE)
    first=el.stage(root,'traced_edges_001',el.A)['results']
    second=el.stage(root,'traced_edges_002',el.B)['results']
    need(pin(root/'traced_edges_003/FAILURE.json')['sha256']==BROKEN)
    selected=el.stage(root,'traced_edges_004',LAST)['steps']
    def extract(data,route):
        row=loaded(data)
        need(row['status']=='excluded'and row['route']==route)
        if 'items'in row:
            final=loaded(row['items'][-1])['proof']
        else:
            final=row['proofs'][-1]
        note=loaded(final)
        need(note['bound']['upper_pm']==row.get('goal',note['bound']['upper_pm']))
        return note
    def build(ix,route,paths):
        if len(paths)==1 and not paths[0][0]:
            proof=loaded(paths[0][1])
            need(proof['route']==route)
            return extract(paths[0][1],route)
        split=paths[0][0][0][:3]
        need(all(p[0][:3]==split and p[0][3] in (-1,1)for p,_ in paths))
        note=dict(test=split)
        for direction,key in [(1,'le'),(-1,'ge')]:
            next_steps=[(p[1:],h)for p,h in paths if p[0][3]==direction]
            need(next_steps)
            note[key]=build(ix,route+[[*split,direction]],next_steps)
        return note
    trees={}
    for i in (1,6,11,12,13):
        leaves=[p for k,p in early.items()if k.startswith(f'{i}_')and loaded(p)['status']=='excluded']
        leaves+=[p for k,p in first.items()if k.startswith(f'{i}_')and loaded(p)['status']=='excluded']
        if i==1:
            leaves.extend(second.values())
        if i==6:
            leaves.extend(selected.values())
        trees[i]=build(i,[],[(loaded(h)['route'],h)for h in leaves])
    output=root/'traced_edges_004'/'partition.json.gz'
    el.eb.el.ui.pack.export(output,dict(schema=1,units='metres',trees=trees,
                 sources=[el.EARLY,el.DENSE,el.A,el.B,BROKEN,LAST],
                 method=sources_lock([HERE/'compose_trees.py'])))
    print(pin(output))


if __name__=='__main__':
    ensure_isolated()
    package(Path(sys.argv[1]).resolve())
