"""Portable evidence export for the fixed L validation. No solve or selection."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import read,loaded,pin,need,ensure_isolated
import validation_run as v
from pack import subset,motion,export,add_target,surface,pair,variation


def store(root,dest):
    r=root/'validation'
    choices=pin(r/'eval01/DECISIONS.json')
    results=pin(r/'answers01/RESULTS.json')
    physical=pin(r/'physical01/SUMMARY.json')
    need(choices["sha256"]=="aaf6422c98d5ffbd9b7e177b1a04d50c3a20b9484d980d507694aff1f1054e6d")
    need(results['sha256']=='902dad48da65d468b27b2139f326c891ad652ede828e8668d9cf631d3ff90839')
    need(loaded(results)['choices']==choices)
    cases={}
    scenes={}
    labels={}
    for name,p in loaded(choices)['sites'].items():
        row=loaded(p)
        source=row['registration']
        wire=subset(source.get('wire',{}),'calls','reason','unchanged','elapsed_s','writes','entered_scope')
        info=labels[name]=dict(status=source["status"],source=p,wire=wire,
                registration={k:subset(d,'status','reason')for k,d in source.get("inputs",{}).items()})
        if source['status']=='before_session':
            info['phase']=source["failure"]
        for finish,b in row["cases"].items():
            k=name+'-'+finish
            m=loaded(b)
            result=cases[k]=dict(status=m["status"],source=b)
            if 'paired' not in m:
                continue
            where=read(r/'trial01'/name/'base/workspace/PROFILE.json')['profile']['stations'][2]['point']
            for u in ('base',finish):
                field=source['inputs'][u]
                j=v.get_job(field,where)
                if name not in scenes:
                    scenes[name]=surface(j,dict(default='base'))
                add_target(scenes[name],u,j,field['request'])
                if u=='base':
                    first=j
            result["targets"]=['base',finish]
            d=dict(m['paired'],motion=m['keys'])
            if 'views' in m:
                d.update(visibility=m["views"])
            result["agreement"]=pair(first,d)
            if "local" not in m:
                continue
            result['prior_violations']=m["prior_violations"]
            q=m['local']
            proof=variation(first,q)
            if q["status"]=="unresolved":
                proof["dual"]=subset(q['dual'],'price','upper')
                if 'saved_numeric'in q:
                    proof['key']=motion(first,q['saved_numeric'],q['generation']['state'])
                    proof['energy']=q.get("energy")
            result["variation"]=proof
            if "choice"in m:
                result["questions"]=m["choice"]
                result["answers"]=loaded(results)["answers"][k]["conditions"]
    export(dest,dict(schema=1,worlds=scenes,pairs=cases,units='metres',status=labels,
        sources=[choices,results,physical],models=loaded(physical)["examples"]))


if __name__=='__main__':
    ensure_isolated()
    store(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve())
