"""Rebuild isolated A/O/T runtime sources from the fixed Git object only."""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import io
import json
import re
from pathlib import Path,PurePosixPath
import subprocess
import tarfile
import time


HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIVATE=HERE/"private"
BASE="e800667077a6c390dbc1f49aa46ba9a01b153de5"
KERNEL="human_eye_plugin/surface_proximity.py"
KERNEL_BLOB="e357a3b524cde950ee73d10df5f52e82903bfff1"


def git(*args): return subprocess.check_output(["git",*args],cwd=ROOT)


def artifact(path):
    path=Path(path).resolve(strict=True); raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())


def fresh(path,value):
    path=Path(path).resolve()
    if not path.is_relative_to(HERE): raise ValueError("build_output_outside_024")
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False); stream.write("\n")
    return artifact(path)


def source_paths():
    root_names=git("ls-tree","--name-only",BASE).decode("utf8").splitlines()
    roots=[name for name in root_names if name.endswith(".py") or name in ("pyproject.toml","README.md")]
    return ["human_eye_plugin","human_eye_module1_operators",*roots]


def extract_arm(arm,*,instrumented=False):
    if arm not in ("A","O","T"): raise ValueError("fixed_arm_required")
    directory=PRIVATE/("instrumented" if instrumented else "runtime")/arm; repo=directory/"repo"
    if repo.exists():
        manifest=json.loads((directory/"EXTRACTION.json").read_bytes())
        built=json.loads((directory/"BUILD.json").read_bytes()) if (directory/"BUILD.json").exists() else None
        for row in manifest["files"]:
            actual=artifact(repo/row["relative_path"])
            expected=built["kernel"] if built and row["relative_path"]==KERNEL else row
            if any(actual[k]!=expected[k] for k in ("bytes","sha256")): raise ValueError("existing_extraction_changed")
        return manifest
    start=time.perf_counter(); selected=source_paths(); archive=git("archive","--format=tar",BASE,"--",*selected)
    repo.mkdir(parents=True,exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:") as bundle:
        for member in bundle.getmembers():
            name=PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or member.issym() or member.islnk():
                raise ValueError("unsafe_git_archive_member")
            path=repo.joinpath(*name.parts).resolve()
            if not path.is_relative_to(repo.resolve()): raise ValueError("archive_member_outside_runtime")
            if member.isdir(): path.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open("xb") as output: output.write(bundle.extractfile(member).read())
    records=[]
    for entry in git("ls-tree","-r","-z",BASE,"--",*selected).split(b"\0"):
        if not entry: continue
        header,name=entry.split(b"\t",1); mode,kind,blob=header.decode("ascii").split()
        if kind!="blob": continue
        relative=name.decode("utf8"); path=repo/relative; raw=path.read_bytes()
        actual=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        if actual!=blob: raise ValueError("extracted_git_blob_mismatch_"+relative)
        records.append(dict(relative_path=relative,git_blob=blob,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    kernel=next(row for row in records if row["relative_path"]==KERNEL)
    if kernel["git_blob"]!=KERNEL_BLOB: raise ValueError("fixed_kernel_git_blob_changed")
    manifest=dict(status="baseline_sources_extracted",arm=arm,baseline_commit=BASE,kernel_blob=KERNEL_BLOB,
        repo=str(repo.resolve()),source_roots=selected,files=records,wall_s=time.perf_counter()-start,
        git_index_mutations=0,Blender_processes=0)
    fresh(directory/"EXTRACTION.json",manifest)
    return manifest


INDEX_HELPER='''def _source_min_index(roots, budget, trees=None):
    """Minimum original input face row, with the retained tree's lifetime."""
    retained = None if trees is None else trees.get('_source_min_index')
    if (type(retained) is dict and len(retained.get('roots', ())) == 2
            and all(a is b for a, b in zip(retained['roots'], roots))):
        budget.counts['source_min_index_reused'] = True
        budget.counts['source_min_index_entries'] = len(retained['minimum'])
        return retained['minimum']
    minimum = {}
    def visit(node):
        identity = id(node)
        if identity in minimum:
            return minimum[identity]
        budget.consume(1, 'source_min_index')
        budget.counts['source_min_index_nodes'] = budget.counts.get('source_min_index_nodes', 0) + 1
        if node[3] is not None:
            budget.consume(len(node[3]), 'source_min_leaf_indices')
            budget.counts['source_min_leaf_indices'] = budget.counts.get('source_min_leaf_indices', 0) + len(node[3])
            value = min(node[3])
        else:
            value = min(visit(node[4]), visit(node[5]))
        minimum[identity] = value
        return value
    for root in roots:
        visit(root)
    budget.counts['source_min_index_reused'] = False
    budget.counts['source_min_index_entries'] = len(minimum)
    if trees is not None:
        trees['_source_min_index'] = dict(roots=tuple(roots), minimum=minimum)
    return minimum


'''

EQUALITY_HELPER='''def _aabb_equals_best(left, right, best):
    """Exact unshifted integer lower bound equals the rational upper bound.

    Squaring is permitted only within floor(n/d), after an integer isqrt
    guard. The final cross product is <=n, so it fits the existing bit bound.
    No equality is inferred from a shifted heap key or a rounded quotient.
    """
    if best[0] % best[1]:
        return False
    remaining = best[0] // best[1]
    squared = 0
    for (left_min, left_max), (right_min, right_max) in zip(left, right):
        gap = max(left_min - right_max, right_min - left_max, 0)
        if gap > math.isqrt(remaining):
            return False
        term = gap * gap
        remaining -= term
        squared += term
    return squared * best[1] == best[0]


'''


def replace_once(source,old,new):
    if source.count(old)!=1: raise ValueError("fixed_kernel_patch_anchor_not_unique")
    return source.replace(old,new,1)


def semantic_sources():
    base=git("cat-file","blob",KERNEL_BLOB).decode("utf8")
    if git("rev-parse",BASE+":"+KERNEL).decode().strip()!=KERNEL_BLOB: raise ValueError("baseline_kernel_object_mismatch")
    order=replace_once(base,"def _nearest_tree(prepared, roots, budget, witness_pair=None):\n",
        INDEX_HELPER+"def _nearest_tree(prepared, roots, budget, witness_pair=None, *, minimum_source=None):\n"
        "    if minimum_source is None:\n        minimum_source = _source_min_index(roots, budget)\n")
    order=replace_once(order,"        heapq.heappush(pending, (key, serial, left, right))\n",
        "        first_pair = (minimum_source[id(left)], minimum_source[id(right)])\n"
        "        heapq.heappush(pending, (key, first_pair, serial, left, right))\n")
    order=replace_once(order,"        _, _, left, right = heapq.heappop(pending)\n",
        "        _, first_pair, _, left, right = heapq.heappop(pending)\n")
    order=replace_once(order,"    return _nearest_tree(prepared, roots, budget, witness_pair)\n",
        "    trees = prepared_trees\n"
        "    if trees is None and prepared_holder is not None:\n        trees = prepared_holder.get('trees')\n"
        "    minimum_source = _source_min_index(roots, budget, trees)\n"
        "    return _nearest_tree(prepared, roots, budget, witness_pair, minimum_source=minimum_source)\n")
    tie=replace_once(order,"def _source_min_index(roots, budget, trees=None):\n",
        EQUALITY_HELPER+"def _source_min_index(roots, budget, trees=None):\n")
    anchor="                budget.counts['subtree_pruned_pairs'] += left[2]*right[2]\n                continue\n        if left[3] is not None and right[3] is not None:\n"
    addition="                budget.counts['subtree_pruned_pairs'] += left[2]*right[2]\n                continue\n"
    addition+="            if first_pair > best_pair:\n                budget.tick('equal_bound_tests')\n"
    addition+="                if _aabb_equals_best(zip(left[0], left[1]), zip(right[0], right[1]), best):\n"
    addition+="                    budget.counts['equal_bound_pruned_nodes'] = budget.counts.get('equal_bound_pruned_nodes', 0) + 1\n"
    addition+="                    budget.counts['equal_bound_pruned_pairs'] = budget.counts.get('equal_bound_pruned_pairs', 0) + left[2]*right[2]\n"
    addition+="                    budget.counts['subtree_pruned_pairs'] += left[2]*right[2]\n                    continue\n"
    addition+="        if left[3] is not None and right[3] is not None:\n"
    tie=replace_once(tie,anchor,addition)
    for text in (base,order,tie): ast.parse(text)
    return dict(A=base,O=order,T=tie)


TRACE_MODULE='''"""Shared optional 024 kernel timing; no filesystem or semantic budget hooks."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import os
import time
from .telemetry import span

_ROWS = ContextVar('qualification_024_rows', default=None)
_MEASURE = ContextVar('qualification_024_measure', default=None)

@contextmanager
def kernel_trace():
    rows = []
    token = _ROWS.set(rows)
    try:
        yield rows
    finally:
        _ROWS.reset(token)

def _phase(function, name):
    @wraps(function)
    def observed(*args, **kwargs):
        state = _MEASURE.get()
        if state is None:
            return function(*args, **kwargs)
        started = time.perf_counter_ns()
        if name == 'linear': state['path'] = 'linear'
        if name == 'queue': state['path'] = 'dual_tree'
        try:
            return function(*args, **kwargs)
        finally:
            ended = time.perf_counter_ns()
            row = state['phases'].setdefault(name, dict(calls=0, duration_ns=0, first_start_ns=started, last_end_ns=ended))
            row['calls'] += 1
            row['duration_ns'] += ended - started
            row['last_end_ns'] = ended
    return observed

def install_kernel(namespace):
    if os.environ.get('HUMAN_EYE_024_KERNEL_TRACE') != '1':
        return
    for function, phase in (
        ('_admit','admission'),('_integer_frame','integer_prepare'),('_distance_roots','tree_build'),
        ('_source_min_index','source_min_index'),('_nearest_tree','queue'),('_nearest_linear','linear'),
        ('_nearest_pair','exact_triangle'),('_rounded_distance','round_distance'),
        ('_publish_points','publish_points'),('_witness_triangle_provenance','publish_provenance')):
        if function in namespace:
            namespace[function] = _phase(namespace[function],phase)
    original = namespace['measure_surface_proximity']
    @wraps(original)
    def measured(*args, **kwargs):
        rows = _ROWS.get()
        if rows is None:
            return original(*args, **kwargs)
        state = dict(path='not_reached', phases={}, started_ns=time.perf_counter_ns())
        cpu = time.process_time_ns()
        token = _MEASURE.set(state)
        result = None
        try:
            with span('qualification024.surface_kernel', source_name='kernel', kind='cpu'):
                result = original(*args, **kwargs)
            return result
        except BaseException as error:
            state['exception_type'] = type(error).__name__
            raise
        finally:
            state['ended_ns'] = time.perf_counter_ns()
            state['wall_ns'] = state['ended_ns'] - state['started_ns']
            state['CPU_ns'] = time.process_time_ns() - cpu
            if isinstance(result,dict):
                state['work'] = dict(result.get('work',{}))
                state['measurement_valid'] = result.get('measurement_valid')
                state['reason'] = result.get('reason')
                if state['work'].get('zero_witness_reused'):
                    state['path'] = 'boundary_zero'
            state['timing_semantics'] = 'inclusive nested phases; never sum nested timings'
            rows.append(state)
            _MEASURE.reset(token)
    namespace['measure_surface_proximity'] = measured
'''

TRACE_APPEND="\n\n# Shared optional qualification instrumentation; disabled in lean runtime.\nfrom ._qualification_trace import install_kernel as _install_qualification_kernel\n_install_qualification_kernel(globals())\n"


def _diff(before,after,label):
    return ''.join(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),
        fromfile='a/'+label,tofile='b/'+label,n=3))


def _apply(source,patch):
    original=source.splitlines(keepends=True); rows=patch.splitlines(keepends=True); result=[]; position=0; at=0
    while at<len(rows):
        row=rows[at]
        if not row.startswith('@@ '): at+=1; continue
        match=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',row)
        if match is None: raise ValueError('malformed_patch_hunk')
        target=int(match.group(1))-1
        if target<position: raise ValueError('overlapping_patch_hunks')
        result.extend(original[position:target]); position=target; at+=1
        while at<len(rows) and not rows[at].startswith(('@@ ','--- ','+++ ')):
            text=rows[at]; prefix=text[:1]
            if prefix in (' ','-'):
                if position>=len(original) or original[position]!=text[1:]: raise ValueError('patch_context_does_not_match_fixed_source')
                if prefix==' ': result.append(original[position])
                position+=1
            elif prefix=='+': result.append(text[1:])
            elif prefix!='\\': raise ValueError('unsupported_patch_line')
            at+=1
    result.extend(original[position:]); return ''.join(result)


def patches():
    sources=semantic_sources(); directory=HERE/'patches'; directory.mkdir(parents=True,exist_ok=True)
    values={'O.patch':_diff(sources['A'],sources['O'],KERNEL),'T.patch':_diff(sources['O'],sources['T'],KERNEL),
        'shared_instrumentation.patch':_diff(sources['A'],sources['A']+TRACE_APPEND,KERNEL)
            +_diff('',TRACE_MODULE,'human_eye_plugin/_qualification_trace.py')}
    for name,text in values.items():
        path=directory/name
        if path.exists() and path.read_bytes()!=text.encode('utf8'): raise ValueError('retained_patch_changed_'+name)
        if not path.exists(): path.write_bytes(text.encode('utf8'))
    if _apply(sources['A'],values['O.patch'])!=sources['O'] or _apply(sources['O'],values['T.patch'])!=sources['T']:
        raise ValueError('reconstructible_semantic_patch_did_not_roundtrip')
    return sources,{name:artifact(directory/name) for name in values}


def build_arm(arm,*,instrumented=False):
    extracted=extract_arm(arm,instrumented=instrumented); sources,refs=patches()
    directory=Path(extracted['repo']).parent; repo=Path(extracted['repo']); marker=directory/'BUILD.json'
    expected=sources[arm]+(TRACE_APPEND if instrumented else '')
    if marker.exists():
        old=json.loads(marker.read_bytes())
        if (repo/KERNEL).read_bytes()!=expected.encode('utf8'): raise ValueError('existing_built_kernel_changed')
        if instrumented and (repo/'human_eye_plugin/_qualification_trace.py').read_text(encoding='utf8')!=TRACE_MODULE:
            raise ValueError('existing_shared_trace_module_changed')
        return old
    (repo/KERNEL).write_bytes(expected.encode('utf8'))
    if instrumented: (repo/'human_eye_plugin/_qualification_trace.py').write_bytes(TRACE_MODULE.encode('utf8'))
    ast.parse(expected)
    record=dict(status='built',arm=arm,instrumented=instrumented,baseline_commit=BASE,baseline_kernel_blob=KERNEL_BLOB,
        repo=str(repo.resolve()),extraction=artifact(directory/'EXTRACTION.json'),kernel=artifact(repo/KERNEL),
        semantic_patches=[] if arm=='A' else [refs['O.patch']]+([refs['T.patch']] if arm=='T' else []),
        shared_instrumentation=refs['shared_instrumentation.patch'] if instrumented else None,
        trace_module=artifact(repo/'human_eye_plugin/_qualification_trace.py') if instrumented else None,
        semantic_scope='original A; O equal-priority source-row order; T additionally exact unshifted equal-bound pruning only',
        original_budgets_unchanged=True,tree_structure_and_leaf_work_unchanged=True,
        instrumentation_default_disabled=True)
    fresh(marker,record); return record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("extract","build","patches"))
    parser.add_argument("--arms",nargs="+",choices=("A","O","T"),default=["A"])
    parser.add_argument("--instrument",action="store_true")
    args=parser.parse_args()
    if args.stage=='patches':
        print(json.dumps(patches()[1],indent=2)); return
    for arm in args.arms:
        result=build_arm(arm,instrumented=args.instrument) if args.stage=='build' else extract_arm(arm,instrumented=args.instrument)
        print(json.dumps(dict(arm=arm,repo=result["repo"],instrumented=args.instrument,
            kernel_blob=KERNEL_BLOB,status=result["status"])),flush=True)


if __name__=="__main__": main()
