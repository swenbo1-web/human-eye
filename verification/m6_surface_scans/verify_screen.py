"""Cold proof check of the P screen. No external optimizer or hidden target values."""
from pathlib import Path
import sys,time,math
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import screen_first as sf
import audit_screen as public
from screen_first import pc,vp

TABLE='c418d4929ed26bbafcefffab88c71fe190002fe13fd4230bad72e840ce29d50b'


def records():
    a,d=vp.load()
    c=pc.io.unbox(HERE/'polar.json.gz',sf.FIRST)
    s=pc.io.unbox(HERE/'stopped.json.gz',TABLE)
    need(c['catalog']==vp.ec.CHARTS and s['source']==sf.FIRST)
    need(set(c['prices'])==set(a['ordered'])==set(s['cases']))
    return a,d,c['prices'],s['cases'],s['checked']


def tally(streams,arm,with_checks=True):
    t=[r[arm]for r in streams.values()]
    def total(field):
        return sum(z[field]for z in t)
    return dict(scope=len(t),before=total('original'),after=total('used'),calls_before=total('calls'),
                calls_after=total('then'),stop=dict(Counter(z['used']for z in t if z['state']=='stop')),
                pass_through=sum(z['state']=='pass'for z in t),unresolved=sum(z['state']=='end'for z in t),
                cost_past_s=total('old_time'),screen_s=total('screen_time'),
                would_keep_s=total('kept_time'),delta_s=total('kept_time')+total('screen_time')-total('old_time'))


def run(full=True):
    a,d,zero,info,pool=records()
    checked={}
    streams={}
    count=0
    for name in a['ordered']:
        j=pc.job(a,name)
        near=vp.ec.admissible(j)
        need(near==pc.window(j))
        scan=zero[name]
        powers=info[name]['scores']
        count+=public.check(j,{},near,scan,powers,full)
        streams[name]=dict(screen=powers['shared'],real_limit=powers['actual'],
                           earlier=scan['upper_mm'],unshared=powers['unshared'])
        for arm in pc.ARMS:
            sequence=d['histories'][name][arm]
            # A cost segment is counted only once in a simulated deployment of an arm.
            cost=[d['measurements'][h]['evidence']['elapsed_s'] for h in sequence]
            cells=info[name]['cells'][arm]
            delivered=d['measurements'][sequence[-1]]['evidence']['status']=='constructed'
            seen={}
            estimate=0.
            for i,item in enumerate(cells):
                key=sequence[i]
                need(item['record']==key)
                old=d['measurements'][key]
                state=old['evidence']['status']
                answers=pc.replies(j,name,arm,d['source'][name],old['history'])
                need(item['read']==len(answers)and seen.items()<=answers.items())
                seen=answers
                n=item['check']
                action=item['outcome']
                if state=='constructed'or i==len(sequence)-1:
                    need(i==len(cells)-1 and n is None and action==('pass'if delivered else 'end'))
                    continue
                if not answers:
                    need(n is None)
                    G=powers
                    # The initial offline discovery ran an extra weak energy bound.
                    estimate+=sum(scan['seconds'])
                else:
                    row=pool[n]
                    G=row['grade']
                    sig=(name,sorted(answers.items()))
                    if n in checked:
                        need(sig==checked[n])
                    else:
                        count+=public.check(j,dict(sorted(answers.items())),near,row,G,full)
                        checked[n]=sig
                    estimate+=sum(row['seconds'])
                estimate+=sum(G['additional_s'])
                need(action==('stop'if G['minimum']<=.021 else 'ask'))
                need((i==len(cells)-1)==(action=='stop'))
            last=cells[-1]
            need((last['outcome']=='pass')==delivered)
            streams[name][arm]=dict(used=last['read'],original=d['measurements'][sequence[-1]]['step'],
                state=last['outcome'],old_time=sum(cost),kept_time=sum(cost[:len(cells)]),
                screen_time=estimate,calls=len(sequence)-1,then=len(cells)-1)
        need((streams[name]['C']['state']=='pass')==(streams[name]['H']['state']=='pass'))
    need(set(pool)==set(checked))
    def excluded(k):
        return sorted(name for name,row in streams.items()if row[k]<=.021)
    return dict(streams=streams,labels=count,verified=len(streams)+len(checked),
                looser=[k for k,q in streams.items()if q['screen']>q['unshared']+1.e-10],
                summary={arm:tally(streams,arm)for arm in pc.ARMS},
                old=excluded('earlier'),scores=excluded('unshared'),shared=excluded('screen'),
                physical=excluded('real_limit'),receipts=TABLE,all_modes=full)


if __name__=='__main__':
    ensure_isolated()
    result=run('--quick'not in sys.argv)
    print(result['summary'])
    if len(sys.argv)>1 and not sys.argv[1].startswith('-'):
        print(save(Path(sys.argv[1]),result))
