"""Bind current exact coarse cuts at the shared case entry for post-close B scoring."""
import argparse
import importlib.util
import json
from pathlib import Path

FIXED_GRADER='5811060289abb36e48aa38f8bbf3bede36c008a48a60540c09936dcda76fc6df'
FIRST_ADAPTER='644cc8cb60aa10fd92eb84d6244120c1372344208d4fda2ceec55b5c957b7f6a'
FIRST_A_FAILURE='3e8d19fb545f7b695fd6e9a9e9a9d6aed8eff17f9936625ecbe56fde01f13f47'
DERIVED_A='b736a1209cf2a31f6f2ad11878284f3fae81e44b21c203df2f9056ea0c7393eb'
FIRST_AB_FAILURE='2357b50cf9d10375d9ad793817cbc21a1377dbb49df22c6e5032c2ec4528aca9'


def grade(root):
    original=Path(__file__).with_name('grade.py')
    spec=importlib.util.spec_from_file_location('frozen_fan_grader',original)
    g=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    proofs={
        'original_grade':(g.pin(original),FIXED_GRADER),
        'first_A_adapter':(g.pin(Path(__file__).with_name('grade_context_adapter.py')),FIRST_ADAPTER),
        'first_A_failure':(g.pin(root/'preflight/A_BASELINE_AUDIT.json'),FIRST_A_FAILURE),
        'derived_A_grade':(g.pin(root/'preflight/A_BASELINE_AUDIT_DERIVED.json'),DERIVED_A),
        'first_AB_failure':(g.pin(root/'postflight/FORMAL_AUDIT_CONTEXT_FAILURE.json'),FIRST_AB_FAILURE),
    }
    g.require(all(row['sha256']==sha for row,sha in proofs.values()),
              'frozen_first_grades_or_context_failure_changed')
    reconstruct=g.live_truth
    audit=g.audit_call
    context=None

    def record_truth(capture,native,truth,archived):
        nonlocal context
        verified=reconstruct(capture,native,truth,archived)
        context=(capture,verified['pair_equivalence'],tuple(verified['true_physical_heights']))
        return verified

    def use_current_geometry(arm,label,scope,tx,reply,producer,capture,rtt,case,independent,geometry):
        current_capture,equivalence,heights=context
        g.require(arm=='B' and capture is current_capture and geometry is equivalence,
                  'common_audit_requires_same_current_B_capture_and_reconstructed_pair')
        return audit(arm,label,scope,tx,reply,producer,capture,rtt,case,independent,
                     dict(geometry,true_physical_heights=heights))

    g.live_truth=record_truth
    g.audit_call=use_current_geometry
    result=g.run(root,'AB')
    result['derived_common_case_adapter']=g.pin(__file__)
    result['prior_context_custody']={name:pin for name,(pin,_) in proofs.items()}
    return result,g.pin


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    result,pin=grade(a.root)
    with a.output.open('x',encoding='utf8',newline='\n') as out:
        json.dump(result,out,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        out.write('\n')
    print(json.dumps(pin(a.output)))

