"""Enumerate the admissible extra responses, with no data about the realized answer.

Use all 16 old measurements and one extra hypothetical measurement.
A result says nothing about the probabilities of individual code words.
No geometry oracle, held-out responses, prices from learned weights,
optimizer or Blender required.
"""
from pathlib import Path
import sys,time
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import verify_swaps as sw
from verify_swaps import ls,io,ev,ui,vr
import lamp_last

LAST='94bd30df5d3d7b96f6c4ac7742067ba23194ad886c1346841a8626f600fe79b3'


def audit():
    start=time.perf_counter()
    seen=set()
    def check(event,args):
        if event=='open'and isinstance(args[0],str)and args[0].endswith('.json.gz'):
            seen.add(Path(args[0]).name)
    sys.addaudithook(check)
    j,a,k,w,cells=ui.br.inputs()
    domain={i for t in j.tri[j.actual_faces].tolist()for i in t if j.moving[i]and j.demand[i]>.03}
    need(len(domain)==66 and set(a)<domain and domain-set(a)==set(cells))
    need(len(a)==16)
    for i,code in a.items():
        need(code in ev.checked(j,a,i))
    notes=io.unbox(HERE/'light_codes.json.gz',ui.CODES)
    supplement=io.unbox(HERE/'interior_reply.json.gz',lamp_last.FIRST)
    final=io.unbox(HERE/'last_reply.json.gz',LAST)
    need(notes['prior']==ui.br.pre.POSITIONS and supplement['prior']==ui.CODES
            and final['prior']==lamp_last.FIRST)
    branch={(u['i'],u['x']):u for u in notes['outcomes']}
    follow={(u['i'],u['x']):u for u in supplement['details']}
    last={(final['i'],final['x']):final['result']}
    need(len(branch)==len(notes['outcomes'])==150 and len(follow)==len(supplement['details'])==7)
    original=ev.bq.original(j,a,w)
    actions={}
    outcomes={}
    budget=Counter()
    for i,states in sorted(cells.items()):
        need(ev.checked(j,a,i)==[tick for tick,_,_ in states])
        need(ls.pc.ps.alphabet(j,i)==[tick for tick,_,_ in states])
        allowed=[]
        words={}
        for tick,score,n in states:
            value,count=ev.bq.response(original,i,tick)
            need(value==score and count==n)
            if score<=ev.GY:
                record=dict(status='excluded',upper_pm=score,cells=n,phase='fixed')
            else:
                u=branch.pop((i,tick))
                b=a|{i:tick}
                if u['status']=='excluded':
                    record=dict(sw.negative(j,b,u),phase='refined')
                else:
                    # The center of every returned interval is itself a member.
                    base=ls.pc.ps.model(j,b).jobs[0]
                    if u['status']=='constructed':
                        record=dict(vr.check(j,base,b,k,u['trial'],3,False),
                                        status='constructed',phase='initial')
                    else:
                        need(u['status']=='open')
                        row=follow.pop((i,tick))
                        if row['status']=='excluded':
                            record=dict(sw.negative(j,b,row,u['witness']),phase='tightened')
                        else:
                            if row['status']=='open':
                                row=last.pop((i,tick))
                            record=dict(sw.supplement(j,base,b,row),phase='curvature')
            if record['status']=='constructed':
                allowed.append(tick)
            else:
                need(record['status']=='excluded'and record['upper_pm']<=ev.GY)
            words[tick]=record
            budget[record['phase']]+=1
        outcomes[i]=dict(allowed=allowed,locked=bool(j.locked[i]),codes=words)
        if allowed:
            actions[i]=allowed
    need(not branch and not follow and not last)
    need(seen=={'later.json.gz',ls.W[0],'beam.json.gz','light_positions.json.gz',
                'light_codes.json.gz','interior_reply.json.gz','last_reply.json.gz'})
    need(actions=={699:[-340],834:list(range(-328,-323)),849:list(range(-1001,-996))})
    need(sum(budget.values())==788)
    return dict(schema=1,methods=dict(budget),case=ev.CASE,total_codes=sum(budget.values()),
          feasible_codes=sum(map(len,actions.values())),reads=sorted(seen),seconds=time.perf_counter()-start,
          observed_before=sorted(a),actions=actions,decisions=outcomes)


if __name__=='__main__':
    ensure_isolated()
    result=audit()
    print(result['methods'],result['actions'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),result))
