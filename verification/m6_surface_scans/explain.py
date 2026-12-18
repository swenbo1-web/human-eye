"""Read-only worked examples for a host-side summary. No endpoint or live input.

Example: python -IB explain.py G21-cross --detail
No file, proposed stroke, permissions, camera, answer or private access token
can be specified. Names select one previously sealed comparison only.
"""
from pathlib import Path
from functools import lru_cache
import argparse
import contextlib
import io
import json
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from paths import need,ensure_isolated,encoded,hashed
import replay

SEALED='2133346911981db88d6f1e8cafddc6a3128e7d2f3213a69731026fb7c5274a59'
PAIR='70e69c2fb8adffa6e8fad2183e0360997249e7fb44697e298d1f5aeffcbb8683'
MARGIN=.021
MODES=('two_targets','one_list','lighting')
FLOOR=('本批已建材料对应、指定参照与保护范围，场景毫米。'
       '整片轴向 RMS 须改善超过 0.021，每面几何法线误差不增。')
RAY=('固定正视材料面积、平面漫反射、无阴影反弹。方向以正 z 归一，'
     '横纵斜率绝对值各不超过给定半宽。')
BRIEF='本机封存研究复读，不证明现场或编辑许可。'


def integrity():
    p=HERE/'MANIFEST.json'
    need(hashed(p.read_bytes())==SEALED and replay.inputs()==SEALED)


def valid(case):
    return type(case)is str and re.fullmatch(
        r'(?:[GH][0-9]{2}|J[0-9]{3}|[PX][0-9]{3}v)-(?:cross|base|smooth|split)',case) is not None


def names(case,topic):
    # Selecting a study entry never nominates a new region or a new reference.
    need(valid(case))
    need(type(topic)is str and topic in MODES)
    if topic=='two_targets':
        need(case[0]in 'GHJ')
    elif topic=='one_list':
        need(case[0]=='X')
    else:
        need(case[0]in 'PX')


@lru_cache(maxsize=1)
def pairs():
    from proof_io import unbox
    return unbox(HERE/'verified_core.json.gz',PAIR)


def common(case):
    import verify_math as v
    book=pairs()
    row=book['pairs'][case]
    if row['status']=='source_unavailable':
        return ('unknown','缺少已签发的来源。不能给共同动作、方向或幅度。',{},
                'verify_math','未能复核输入来源。')
    world=book['worlds'][case.split('-')[0]]
    sides=row['targets']
    jobs=tuple(v.io.parse(world,u)for u in sides)
    # Re-derive the positive witness and the bound. The mean control is
    # a separate counterexample, not a fallback for the recommended state.
    _,q=v.check_pair(jobs,row['agreement'])
    need(q['status']==row['status']and len(sides)==2)
    individuals=[v.one(j,world['targets'][u],False) for j,u in zip(jobs,sides)]
    mean=v.control(jobs,[v.io.key(j.xyz,world['targets'][u]['key'])for j,u in zip(jobs,sides)])['mean']
    found=all(r['status']=='constructive'for r in individuals)
    facts=dict(targets=sides,individual=[dict(result=t['status'],lower_mm=t['verified'],
             upper_mm=t['upper'])for t in individuals],simple_average=dict(lesser_gain_mm=mean['gain'],
             some_normal_worse=mean['worse']))
    if q['status']=='common':
        lower=q['lower']
        need(lower>MARGIN and not any(r['worse']for r in q['sides']))
        text='有同一笔能兼顾两份参照，已验算两边的整片改善都达到 '+format_floor(lower)+' mm。'
        if mean['worse']:
            text+='直接平均另两笔会使局部法线偏得更远。'
        # Only a verified example contributes dose, never the upper bound.
        a,b=q['sides']
        need(all(a[k]==b[k]for k in ('moved','peak_mm','total_mm')))
        facts.update(construction_lower_mm=lower,moved=a['moved'],peak_mm=a['peak_mm'],
                     outcomes=[{'gain_mm':r['gain_mm'],'remaining_mm':r['residual_mm']}for r in q['sides']])
        return 'common_example',text,facts,'verify_math',FLOOR
    if q['status']=='excluded':
        upper=q['upper']
        need(upper<=MARGIN)
        lead=('两份参照各自可行，无法兼顾。请先区分目标。' if found else
              '按原范围不能兼顾两个目标。单独选一份也要另核。')
        text=lead+'同一笔在较弱一侧的整片改善至多 '+format_ceil(upper)+' mm。'
        facts['common_upper_mm']=upper
        return 'conflicting_targets'if found else'common_excluded',text,facts,'verify_math',FLOOR
    return 'unknown','界仍跨过要求，暂不能下结论。',facts,'verify_math',FLOOR


def format_floor(x):
    from decimal import Decimal,ROUND_FLOOR
    return str(Decimal(str(x)).quantize(Decimal('.000001'),rounding=ROUND_FLOOR))


def format_ceil(x):
    from decimal import Decimal,ROUND_CEILING
    return str(Decimal(str(x)).quantize(Decimal('.000001'),rounding=ROUND_CEILING))


@lru_cache(maxsize=1)
def reassigned():
    # These seven claims are hypotheses about the old list only.
    import alternate_verify as av
    import audit_fast
    from proof_io import unbox
    stamps=replay.NUMBERS
    original=audit_fast.check(HERE/'later.json.gz',stamps[0],HERE/'later_fast.json.gz',stamps[1])
    d=av.inspect(HERE,*stamps)
    need(set(original['bounds_pm'])==set(d['screening'])==set(d['cases']))
    return d,original['bounds_pm'],frozenset(unbox(HERE/'later.json.gz',stamps[0])['ordered'])


def question(case):
    d,bounds,names=reassigned()
    need(case in names)
    if case not in bounds:
        return ('no_early_exclusion','这里没有该名单的提前排除证据。不能因此声称读完一定能修。',{},
                'alternate_verify',FLOOR)
    value=bounds[case]
    item=d['cases'][case]
    need(value==d['screening'][case]['initial_pm']and value<=21_000_000)
    msg='即便原清单的读数最有利，改善也不超过 '+format_ceil(value/10**9)+' mm。'
    facts=dict(first_upper_mm=value/10**9,second_count=item['read'])
    if item['solved']:
        x=item['stages'][-1]
        need(item['final']=='constructed'and x['actual_mm'][0]>MARGIN and item['read']==16)
        msg+='换一组 16 个位置后，实测回答支持一笔几何改动。此处未判定光照。'
        if case=='X382v-base':
            msg+='这里用的是 W 稿，光照试验另有一稿。'
        facts.update(constructed_gain_mm=x['actual_mm'][0],moved=x['vertices'])
        status='replace_list_worked'
    else:
        need(item['final']=='excluded')
        msg+='另一个清单的实际回答也不足。未排除所有其他清单。'
        status='two_lists_excluded'
    return status,msg,facts,'alternate_verify',FLOOR+' 此处只对冻结清单计价。'


@lru_cache(maxsize=1)
def illumination():
    import verify_sky as vs
    return {row[0]:row for row in vs.ms.cases()},vs.load()


def lighting(case):
    import verify_sky as vs
    rows,raw=illumination()
    row=rows[case]
    catalog,z,a,b,c=raw
    status=[]
    observed=catalog[case]
    need(observed['variant']==row[1])
    single=vs.test_one(row)
    need(single>0)
    for i,(o,v)in enumerate(zip(observed['rows'],z[case],strict=True)):
        need(o['width']==1+i%3 and o['known']is(i<3))
        x=vs.trial(row,o,v,a,b,c)
        need(x['result']in ('covered','adverse'))
        status.append(x['result']=='covered')
    need(len(status)==6 and all(not status[j]or status[j-3]for j in range(3,6)))
    for unit in (status[:3],status[3:]):
        need(unit==sorted(unit,reverse=True))
    tested=status[3:].count(True)
    need(tested>=1)
    outcome=('uncertain_target_counterexample'if status[2] else'fixed_target_counterexample')
    label={'initial':'原几何笔','point':'逐点重分配稿','last':'去掉 850、补测 849 的单灯验证稿'}[row[1]]
    text=label+'在半宽 3 以内，逐灯打开时总误差均有保证。'
    if tested==3:
        text+='在同一模型内，对相容量测的全部参照，多灯任意非负组合也通过。'
        outcome='model_mix_covered'
    else:
        text+='允许参照存在量测误差时，任意混光可证至所测半宽 '+str(tested)+'。'
        text+=('半宽 3 时，用原目标就有反例。' if not status[2]else
               '半宽 3 时，存在一个与量测相容的目标使它退步。')
    facts=dict(vector=row[1],known=status[:3],uncertain=status[3:],widths=[1,2,3],
               where='true 表示这一条件通过，false 表示已复算反例。')
    if case in ('P180v-smooth','X382v-base'):
        import verify_photos as ph
        series=ph.unbox(HERE/'photos.json.gz',ph.ID)['groups']
        prior=series['repeat_mix_001/128/'+case]['series']
        later=series['native_repair_001/42721']['series']
        lamp='together_front_8'if case=='P180v-smooth'else'five_front_8'
        origin=prior[lamp]
        example=ph.sheet(origin)['after_goal']
        facts['front_rgb8']=dict(lamp=lamp,before=example['before'],after=example['after'],
                                 worse=example['worse'],samples=128,seed=42721)
        if case=='P180v-smooth':
            facts['other_note']='另一版为专门针对两灯的再分配稿，混光范围的布尔表只属于本案前一稿。'
            need(all(later[lamp]['frame'][role]==origin['frame'][role]for role in ['before','goal']))
            need(later[lamp]['params']==origin['params'])
            # This distinct proposal is only measured in the one displayed frame here.
            note=ph.sheet(later[lamp])['after_goal']
            facts['other_front_rgb8']=dict(after=note['after'],worse=note['worse'])
    return outcome,text,facts,'verify_sky',RAY+' 对应的是这份指定重分配或保留稿。不能外推至其他材料或实际图像。'


def describe(case,topic,detail=False):
    refusal=dict(result='unknown',text='输入、身份或证据未通过核对。保持未决。',read_only=True,
                 edit_authorized=False,scope=BRIEF)
    try:
        need(type(detail)is bool)
        names(case,topic)
        integrity()
        # A result only leaves this routine after a check of the same archive.
        with contextlib.redirect_stdout(io.StringIO()):
            condition,text,facts,check,rule=dict(two_targets=common,one_list=question,
                                                 lighting=lighting)[topic](case)
        integrity()
    except (KeyError,TypeError,ValueError,IOError,AssertionError,IndexError,ArithmeticError):
        return refusal
    result=refusal|dict(case=case,topic=topic,result=condition,text=text,
             scope=rule+' '+BRIEF,check=check+'.py')
    if case=='X382v-base':
        result['study_variant']={'one_list':'W','lighting':'850_to_849'}[topic]
    if detail:
        result.update(measurements=facts,archive=SEALED)
    return result


def main():
    ensure_isolated()
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('case')
    cli.add_argument('--topic',choices=MODES,default=MODES[0])
    cli.add_argument('--detail',action='store_true')
    req=cli.parse_args()
    result=describe(req.case,req.topic,req.detail)
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
