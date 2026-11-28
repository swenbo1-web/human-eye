"""Bind the frozen grader's missing heading name to its prior exact helper."""
import argparse
import importlib.util
import json
from pathlib import Path

ORIGINAL_SHA = 'efd9924e24e5f40d36cadd27cd1bebbf0db57e19be65415e15bd95b869fc5d92'
ORIGINAL = Path(__file__).with_name('grade.py')
spec = importlib.util.spec_from_file_location('frozen_thick_grader',ORIGINAL)
grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grade)
grade.require(grade.pin(ORIGINAL)['sha256']==ORIGINAL_SHA,'original_frozen_grader_changed')
grade.heading=grade.thin.heading


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda path:Path(path).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB'))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    failure=args.root/'preflight/A_BASELINE_AUDIT_INITIAL_FAILURE.json'
    recorded=grade.read(failure)
    grade.require(recorded['passed'] is False and recorded['error']=="NameError: name 'heading' is not defined"
                  and recorded['audit_script']==grade.pin(ORIGINAL),'original_A_score_failure_receipt_changed')
    try:
        value=grade.run(args.root,args.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration,NameError) as err:
        value={'passed':False,'phase':args.phase,'error':f'{type(err).__name__}: {err}'}
    value.update(original_A_audit_failure=grade.pin(failure),compat_script=grade.pin(__file__),
                 audit_compatibility='Bind existing thin.heading for unchanged physical camera world yaw')
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')
    print(json.dumps(grade.pin(args.output)))
    if not value['passed']:
        print(value['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()

