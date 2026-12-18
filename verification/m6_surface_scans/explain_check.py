"""Recheck every worked example and adverse controls against a pinned oracle."""
from collections import Counter
from pathlib import Path
import sys,time,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,hashed,pin,save,read,ensure_isolated,encoded
import explain as m

ORIG={'common':('CORE_RECHECK','af0b611b95fc41a6d675ff48a8163822835c1be74105b7ebfe7e8202d4256469'),
      'first':('x/LATER_RECHECK','8f3a455ccf3844d0d760d10442ce0906cf5bcdb5c8ae70d99d12145ad13066bd'),
      'further':('x/ALTERNATE_RECHECK','7d89d2ac5a80523c872ea51ff6a89460884430c22371fb2bf1b8961e0f666a36'),
      'light':('SKY_RECHECK','3d6a31c06f5e8b6fffd2a82ea84e373e92d7444df84c55d0501be185564c21a7'),
      'rgb':('PHOTOS_RECHECK','0e53c5d483dc9527e979ee578401ae64eb5f8cb5dd3ee4362df4b320ad7a4135')}


def oracle(root):
    d={}
    for tag,(stem,h)in ORIG.items():
        f=root/(stem+'.json')
        need(pin(f)['sha256']==h)
        d[tag]=read(f)
    x=d['common']
    core=m.pairs()
    duo={}
    for k,v in x['pairs'].items():
        if v['status']=='source_unavailable':
            duo[k]=['unknown']
            continue
        a,b=[x['single'][k.split('-')[0]][i]['status']for i in core['pairs'][k]['targets']]
        code=('common_example'if v['status']=='common'else
              'conflicting_targets'if a==b=='constructive'else'common_excluded')
        need(v['status']in ('common','excluded'))
        duo[k]=[code,v['lower']if code=='common_example'else v['upper'],v['controls']['mean']['worse']]
    lists={}
    for k,v in d['first']['cases'].items():
        if 'Z'in v:
            lists[k]=['no_early_exclusion']
        else:
            q=d['further']['cases'][k]
            lists[k]=['replace_list_worked'if q['solved']else'two_lists_excluded',
                      d['first']['proof']['bounds_pm'][k]/1e9,q['read']]
    lamps={}
    for k,v in d['light']['cases'].items():
        bits=[i['result']=='covered'for i in v['outputs']]
        tag=('model_mix_covered'if bits[5]else 'fixed_target_counterexample'if not bits[2]
              else 'uncertain_target_counterexample')
        lamps[k]=[tag,v['method'],bits]
        if k in ('P180v-smooth','X382v-base'):
            name='together'if k.startswith('P')else'five'
            score=d['rgb']['groups']['repeat_mix_001/128/'+k][name+'_front_8']['after_goal']
            lamps[k].append([score['before'],score['after'],score['worse']])
    return dict(two_targets=duo,one_list=lists,lighting=lamps)


def extract(x):
    f=x['measurements']
    k=x['result']
    row=[k]
    if x['topic']=='two_targets'and f:
        field='construction_lower_mm'if k=='common_example'else'common_upper_mm'
        row.extend([f[field],f['simple_average']['some_normal_worse']])
        need((k=='common_example')==('moved'in f))
    if x['topic']=='one_list'and f:
        row.extend([f['first_upper_mm'],f['second_count']])
        need((k=='replace_list_worked')==('moved'in f))
    if x['topic']=='lighting':
        row.extend([f['vector'],f['known']+f['uncertain']])
        if 'front_rgb8'in f:
            row.append([f['front_rgb8'][i]for i in ('before','after','worse')])
    return row


def run():
    need(pin(HERE/'EXAMPLES.json')['sha256']=='ef53c06638d0c20645d07ed04e80926b70c0873203741bc0745a9603b48839d4')
    book=read(HERE/'EXAMPLES.json')
    need(book['sources']=={a:b for a,(_,b)in ORIG.items()})
    t=time.perf_counter()
    results={}
    stamps={}
    for topic,examples in book['expected'].items():
        counts=Counter()
        for case,goal in examples.items():
            a=m.describe(case,topic,True)
            need(a.get('case')==case and a['topic']==topic and a['archive']==m.SEALED)
            need(a['read_only']and a['edit_authorized']is False)
            need(extract(a)==goal,case)
            stamps[case+'/'+topic]=hashed(encoded(a))
            counts[a['result']]+=1
        results[topic]=dict(counts)
        print(topic,results[topic],flush=True)
    need(len(stamps)==109)
    need(m.describe('X382v-base','lighting')['study_variant']!=
         m.describe('X382v-base','one_list')['study_variant'])
    refused=[]
    def reject(*args):
        v=m.describe(*args)
        need(set(v)=={'result','read_only','edit_authorized','text','scope'}
             and v['result']=='unknown'and v['edit_authorized']is False and v['read_only'])
        refused.append(hashed(encoded(args)))
    for choice in [('G21-cross','lighting'),('G21-cross','one_list'),('P180v-smooth','two_targets'),
                   ('P180v-smooth','one_list'),('X382v-base','two_targets'),('X999v-base','one_list'),
                   ('G00-cross','two_targets'),('G21-cross','edit'),('G21-cross','two_targets',1),
                   ('../G13-split','two_targets'),([],{}),('G13-split',[]),(None,'two_targets')]:
        reject(*choice)
    base=m.SEALED
    try:
        m.SEALED='f'*64
        for pair in [('G13-split','two_targets'),('X382v-base','one_list'),('P180v-smooth','lighting')]:
            reject(*pair)
    finally:
        m.SEALED=base
    # Simulate a changed digest after successfully evaluating a request.
    f=m.replay.inputs
    changes=iter([base,'x'*64])
    try:
        m.replay.inputs=lambda:next(changes)
        reject('G21-cross','two_targets')
    finally:
        m.replay.inputs=f
    m.integrity()
    need(len(set(refused))==len(refused)==17)
    return dict(counts=results,tested=len(stamps),invalid=len(refused),outputs=stamps,seconds=time.perf_counter()-t)


if __name__=='__main__':
    ensure_isolated()
    out=run()
    print(out['tested'],out['invalid'],out['seconds'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
