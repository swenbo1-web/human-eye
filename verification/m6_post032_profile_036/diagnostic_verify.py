"""Static036 P algorithm-equivalence proof; no imports from installed product."""
from __future__ import annotations
import ast,hashlib,json
from pathlib import Path
BASE=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g/site-packages/human_eye_plugin/surface_proximity.py')
RAW=Path('D:/HumanEye/runs/M6-036-POST032-PROFILE/diagnostic')
def artifact(p):
    p=Path(p).resolve();b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
class RemoveBoundaryProbe(ast.NodeTransformer):
    def visit_For(self,node):
        node=self.generic_visit(node)
        if (isinstance(node.target,ast.Tuple)and isinstance(node.target.elts[0],ast.Name)
                and node.target.elts[0].id=='_diagnostic_side'):
            assert len(node.target.elts)==2 and isinstance(node.iter,ast.Call)and isinstance(node.iter.func,ast.Name)and node.iter.func.id=='enumerate'
            assert len(node.iter.args)==1 and not node.iter.keywords
            node.target=node.target.elts[1];node.iter=node.iter.args[0]
        return node
    def visit_Assign(self,node):
        if (len(node.targets)==1 and isinstance(node.targets[0],ast.Name)and node.targets[0].id=='_diagnostic_token'):
            assert isinstance(node.value,ast.Call)and node.value.func.id=='_diagnostic_036_start';return None
        return self.generic_visit(node)
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call)and isinstance(node.value.func,ast.Name)and node.value.func.id=='_diagnostic_036_finish':return None
        return self.generic_visit(node)
def main():
    receipt=json.loads((RAW/'DIAGNOSTIC_INSTALL.json').read_bytes());site=Path(receipt['site_packages']);candidate=site/'human_eye_plugin/surface_proximity.py'
    original=ast.parse(BASE.read_bytes());modified=ast.parse(candidate.read_bytes())
    helper_start=next(i for i,n in enumerate(modified.body)if isinstance(n,ast.Import)and any(x.asname=='_diagnostic_036_clock'for x in n.names))
    algorithm=ast.Module(body=modified.body[:helper_start],type_ignores=[])
    restored=RemoveBoundaryProbe().visit(algorithm)
    assert ast.dump(original,include_attributes=False)==ast.dump(restored,include_attributes=False)
    result=dict(status='pass',scope='static algorithm AST equivalence after removing exactly identified diagnostic boundary helpers and enumerate side labels',
        baseline=artifact(BASE),diagnostic=artifact(candidate),diagnostic_install=artifact(RAW/'DIAGNOSTIC_INSTALL.json'),source=artifact(__file__),
        restored_AST_equals_baseline=True,constants_unchanged=True,original_budget_calls_unchanged=True,
        no_new_inner_triangle_or_node_clock=True,product_imports=0,product_observations=0,Blender_started=0,
        dynamic_work_and_fact_equivalence='must be independently checked in actual matched A/P; not implied by static proof',
        suffix_time_isolated=False)
    out=RAW/'STATIC_ALGORITHM_EQUIVALENCE.json'
    with out.open('x',encoding='utf8',newline='\n')as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(artifact(out)))
if __name__=='__main__':main()
