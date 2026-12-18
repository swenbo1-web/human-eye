"""Check the frozen research record. No writer, amendment or deployment."""
import argparse,hashlib,json,sys
from pathlib import Path
from collections import Counter

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
MANIFEST='8b0cd91841b97567479d2e35bafd376f1321f84ded0514b440c1a8ef5f292bf0'
CLEAN='b070916f2982a491a5a20d3320286dbfe36b7d824c5e66afccfae9df5de71a7c'


def require(cond,what):
    if not cond:
        raise ValueError(what)


def data(path,pin=None):
    b=path.read_bytes()
    require(pin is None or hashlib.sha256(b).hexdigest()==pin,path.name)
    return json.loads(b)


def verify(directory,items):
    base=directory.resolve(strict=True)
    for rel,(n,pin) in items.items():
        entry=base/rel
        require(entry.resolve(strict=True).is_relative_to(base) and entry.is_file()
                and entry.stat().st_size==n and entry.relative_to(base).as_posix()==rel,rel)
        with entry.open('rb')as f:
            require(hashlib.file_digest(f,'sha256').hexdigest()==pin,rel)


def raw(root):
    inv=data(root/'RAW_INVENTORY.json',MANIFEST)
    require(inv['count']==len(inv['files'])==199 and
            inv['bytes']==sum(row[0]for row in inv['files'].values())==172620980,'inventory')
    verify(root,inv['files'])
    found={v.relative_to(root).as_posix() for v in root.rglob('*')if v.is_file()}
    require(found==set(inv['files'])|{'RAW_INVENTORY.json'},'directory changed')
    c=data(root/'CLEANUP.json',CLEAN)
    require(all(inv['files'][a][1]==v for a,v in c['events'].items()),'cleanup links')
    require(not c['cleanup_complete']and c['counts']['removed']==0,'deletion status')
    require(c['runtime']['recorded']==30 and not c['runtime']['live']
            and not c['runtime']['listeners'],'resources at close')
    require(c['after']['all_stages']==72 and c['after']['recorded_quad_splits']==556416,
            'reread missing')
    require(all(x['exit']==0 for x in data(root/'CLOSING_CHECKS.json')),'exit code')


def decision(result,angles,risk,note):
    old=result['methods']
    for name,n,good in [('dev',13,52),('transfer',84,305)]:
        row=old[name]
        require(sum(row['surface_sites'].values())==n and all(
            t['calls']==8*n for t in row['methods'].values()),'assigned samples')
        require(row['after_reveal']['original']['candidate']==good,'frozen arm')
        require(row['after_reveal']['contour']['candidate']==4*n,'development arm')
    stats=Counter(result['item_classification'].values())
    require(stats==dict(stable=89,switch=4,unresolved=3,no_certain_change=72,
                        excluded_by_area=24),'lost outcomes')
    no={k for k,v in result['item_classification'].items()if v=='switch'}
    require(no==set(result['counterexamples']) and no==set(angles['review']['public']['different']),
            'counterexamples lost')
    g=result['gate']
    require(g['conditional']==89 and g['extra']==16 and
            g['kept']==result['external']['previous']['accepted']==73,'arm transfer')
    require(g['peak_mm']<=.6 and g['total_max_mm']<=16 and g['min_proven_mm']>.021 and
            g['peak_fixed_deg']<=8 and g['peak_native_deg']<=8,'geometric scope')
    require(g['stable_cells']==5948 and old['physical']['stationary_cells']==24832 and
            angles['review']['public']['cases']['certified_full']==89 and
            angles['review']['first']['cases']['certified_full']==386,'diagonals')
    require(not result['authorized']and not risk['authorization']
            and risk['same_points']['wrong_changes_if_applied']==25 and
            not risk['wrong_source'][1]['covers_zero'],'invalid authority or missing negative')
    require(result['photometric']['boundary']['front']['any_channel_worse']==7344,
            'lost image regression')
    require(note['raw_sha256']==MANIFEST and note['cleanup_sha256']==CLEAN and
            not note['cleanup_complete']and note['removed']==0 and
            note['remaining']==2264 and note['logical_bytes']==150296289 and
            note['allocated_before']-note['allocated_after']==50274304,'cleanup')
    require(note['open_processes']==note['listeners']==0 and note['cold_files']==4,
            'resources')
    return dict(research_record='closed_with_counterexamples',conditional=89,changed_inputs=96,
          product_ready=False,edit_authorized=False,cleanup_complete=False,
          deleted_from_request=0,files_remaining=2264,allocation_saving_bytes=50274304)


def mathematics(root):
    import recheck, capsule, outcomes, original_order, boundaries
    depot=root or capsule.open_ledger(HERE/'stencils.xz',recheck.CAP)
    recheck.audit(depot,root is not None,None)
    def plain(x):
        return json.loads(json.dumps(x,allow_nan=False))
    require(plain(boundaries.results(depot))==data(HERE/'BOUNDARIES.json'),'negative controls')
    truth=data(HERE/'ORIGINAL.json')
    if root:
        require(truth['source']==data(root/'source_audit_001/SOURCE.json'),'native reference')
    require(original_order.calculate(depot,truth['source'])==truth['review'],'origin order')
    record=data(HERE/'RESULTS.json')
    measured=outcomes.summary(depot)
    if root:
        import gallery
        measured['photometric']=outcomes.pictures(root)
        require(gallery.build(root)==(root/'VIEW.html').read_bytes(),'viewer')
    else:
        del record['photometric']
    require(record==measured,'totals')


def check(root=None,deep=False):
    meta=data(HERE/'EVIDENCE.json')
    require(meta['inventory']['sha256']==MANIFEST,'inventory key')
    require(set(['RESULTS.json','ORIGINAL.json','BOUNDARIES.json','stencils.xz','gate.py'])<=
            set(meta['bundle']),'missing guard')
    verify(HERE,meta['bundle'])
    if root:
        raw(root)
        c=data(root/'CLEANUP.json',CLEAN)
        a=meta['closure']
        for f,g in [('allocated_before','allocation_before'),('allocated_after','allocation_after'),
                    ('logical_bytes','remaining_logical'),('remaining','remaining'),('removed','removed')]:
            require(a[f]==c['counts'][g],f)
    if deep:
        mathematics(root)
    result=decision(data(HERE/'RESULTS.json'),data(HERE/'ORIGINAL.json'),
                    data(HERE/'BOUNDARIES.json'),meta['closure'])
    result.update(local_originals_checked=bool(root),recomputed=deep)
    return result


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    arg=argparse.ArgumentParser()
    arg.add_argument('--raw',type=Path)
    arg.add_argument('--deep',action='store_true')
    arg.add_argument('--require',choices=['record','product','cleanup'],default='record')
    opt=arg.parse_args()
    result=check(opt.raw,opt.deep)
    print(json.dumps(result,allow_nan=False,sort_keys=True))
    if opt.require=='product'and not result['product_ready']:
        raise SystemExit(3)
    if opt.require=='cleanup'and not result['cleanup_complete']:
        raise SystemExit(4)
