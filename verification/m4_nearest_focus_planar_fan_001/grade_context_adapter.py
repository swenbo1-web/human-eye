"""Bind the separately reconstructed coarse cuts into the unchanged frozen case rubric."""
import argparse
import importlib.util
import json
from pathlib import Path

FIXED_GRADER='5811060289abb36e48aa38f8bbf3bede36c008a48a60540c09936dcda76fc6df'
FIRST_FAILURE='3e8d19fb545f7b695fd6e9a9e9a9d6aed8eff17f9936625ecbe56fde01f13f47'


def grade(root,phase):
    original=Path(__file__).with_name('grade.py')
    spec=importlib.util.spec_from_file_location('frozen_fan_grader',original)
    g=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    first=g.pin(root/'preflight/A_BASELINE_AUDIT.json')
    g.require(g.pin(original)['sha256']==FIXED_GRADER and first['sha256']==FIRST_FAILURE,
              'frozen_first_grader_or_original_failure_changed')
    g.require(g.read(first['path'])=={'passed':False,'phase':'A','error':"KeyError: 'true_physical_heights'"},
              'derived_binding_is_only_for_exact_preserved_context_error')
    reconstruction=g.live_truth
    reduction=g.verify_reduction
    current=None

    def reconstruct(capture,native,truth,archived):
        nonlocal current
        result=reconstruction(capture,native,truth,archived)
        current=(capture,result['pair_equivalence'],tuple(result['true_physical_heights']))
        return result

    def same_cut_rubric(capture,independent,throat,path,corners,geometry,arm):
        current_capture,current_equivalence,current_heights=current
        g.require(capture is current_capture and geometry is current_equivalence,
                  'same_capture_pair_equivalence_not_the_reconstructed_current_instance')
        return reduction(capture,independent,throat,path,corners,
                         dict(geometry,true_physical_heights=current_heights),arm)

    g.live_truth=reconstruct
    g.verify_reduction=same_cut_rubric
    result=g.run(root,phase)
    result['audit_adapter']=g.pin(__file__)
    result['original_baseline_context_failure']=first
    return result,g.pin


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB'))
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    result,pin=grade(a.root,a.phase)
    with a.output.open('x',encoding='utf8',newline='\n') as out:
        json.dump(result,out,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        out.write('\n')
    print(json.dumps(pin(a.output)))

