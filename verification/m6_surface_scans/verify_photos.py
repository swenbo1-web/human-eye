"""Recount sparse changes and compare controls at the same illumination."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
from proof_io import unpack,unbox
import numpy as np

ID='df518b6d97a35daa9ab7952878244375582cd592e2ae7cedb479afba49678af1'


def effect(a,b,t):
    u=(a-t)**2
    v=(b-t)**2
    return dict(before=int(3*u.sum()),after=int(3*v.sum()),gain=int(3*(u-v).sum()),
                worse=int(np.sum(v>u)),better=int(np.sum(v<u)),touched=int(np.sum(a!=b)),
                abs_before=int(3*np.abs(a-t).sum()),abs_after=int(3*np.abs(b-t).sum()),
                peak=int(abs(a-b).max(initial=0)))


def recover(q):
    offsets=unpack(q['changes'],'<u4').astype('i8')
    roles=q['roles']
    need(roles==sorted(set(roles))and np.all(np.diff(offsets)>0))
    need(q['counts']==(80 if q['params']['roi']else 640)**2 and offsets.max()<q['counts'])
    vals=unpack(q['values'],'<u2').reshape(len(offsets),len(roles)).astype('i8')
    need(q['bit']in (8,16)and vals.max()<(1<<q['bit']))
    need(np.all(np.any(vals!=vals[:,0,None],1)))
    pairs=dict(zip(roles,vals.T))
    need(np.array_equal(pairs['before'],pairs['repeat']))
    need(q['frame']['before']==q['frame']['repeat'])
    return offsets,pairs


def sheet(tab):
    _,v=recover(tab)
    facts={}
    for role in ('after','alternative'):
        if role in v:
            for aim in ('goal','disclosed'):
                if aim in v:
                    facts[role+'_'+aim]=effect(v['before'],v[role],v[aim])
    return facts


def views(book):
    return {name:{i:sheet(t)for i,t in g['series'].items()}for name,g in book.items()}


def verify():
    start=time.perf_counter()
    images=unbox(HERE/'photos.json.gz',ID)['groups']
    rows=views(images)
    count=sum(v['count']for v in images.values())
    need(count==660)
    for k,g in images.items():
        need(g['count']==sum(len(tab['pins'])for tab in g['series'].values()))
        if 'capture_pack'in k or 'quant_photo'in k:
            for tag,f in g['series'].items():
                if f['bit']==16:
                    other=g['series'][tag[:-2]+'8']
                    need(f['params']==other['params']and other['bit']==8)
                    need(rows[k][tag]['after_goal']['gain']>0)
    matched=0
    for key,repeat in [('314','mixture_photo_001'),('1123','repeat_mix_001/32'),
                   ('42721','repeat_mix_001/128')]:
        a=repeat+'/P180v-smooth'
        b='native_repair_001/'+key
        for t,s in images[a]['series'].items():
            q=images[b]['series'][t]
            need(q['params']==s['params'])
            for role in ('before','repeat','goal'):
                need(q['frame'][role]==s['frame'][role])
                matched+=1
            need((rows[a][t]['after_goal']['gain']<0)==t.startswith('together_'))
            need(rows[b][t]['after_goal']['gain']>0)
        for side in ('front','oblique'):
            need(rows[repeat+'/X382v-base']['five_'+side+'_8']['after_goal']['gain']<0)
    siblings=0
    beam='beam_native_001/cycle'
    for k in ('bit_example_001/cycle','budget_native_001/cycle',beam):
        for t,z in rows[k].items():
            need(z['alternative_goal']['gain']>0 and z['after_goal']==rows[beam][t]['after_goal'])
            if k!=beam:
                q=images[k]['series'][t]
                need(q['params']==images[beam]['series'][t]['params'])
                for role in ('before','repeat','goal','after'):
                    need(q['frame'][role]==images[beam]['series'][t]['frame'][role])
                    siblings+=1
            need((z['after_goal']['gain']<0)==(t=='left_front_8'))
    fixed=images['capture_pack_001/original']['series']
    same=0
    for tag,n in [('full',32),('medium',512)]:
        for b in ('8','16'):
            plate=images['quant_photo_001/init']['series'][tag+'_'+b]
            proc=fixed[f'50236_{n}_front_{b}']
            need(proc['params']==plate['params'])
            for role in plate['roles']:
                need(plate['frame'][role]==proc['frame'][role])
                same+=1
    for h,v in rows['capture_pack_001/original'].items():
        negative=h.startswith('50236_')and h.endswith('front_8')
        need((v['after_goal']['gain']<0)==negative)
    need([rows['quant_photo_001/repeat'][t+'_8']['after_goal']['gain']for t in ['high','fine','check']]
                 ==[9,207,207])
    # A transfer or a state mismatch must invalidate the equal-state check.
    for k,v in images.items():
        sample=next(iter(v['series'].values()))
        invalid=sample|{'frame':dict(sample['frame'],repeat='0'*64)}
        try:
            recover(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(k)
    print(count,'RGB',matched,siblings,same,'reused controls',len(images),'digest rejections')
    return dict(groups=rows,count=count,pairs=sum(len(x)for x in rows.values()),
               reuse=[matched,siblings,same],seconds=time.perf_counter()-start,proof=ID)


if __name__=='__main__':
    ensure_isolated()
    audit=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),audit))
