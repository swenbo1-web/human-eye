"""Fixed 027 A/B and an online, complete-partition lower-bound D candidate."""
from __future__ import annotations
import argparse, ast, difflib, hashlib, io, json, re, subprocess, tarfile, time
from pathlib import Path, PurePosixPath

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIVATE=HERE/'private'
BASE='ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6'
B_REF='ff4b928fc36b3f999977e64be2871fc73e7e3d6f:verification/m6_bounded_surface_scan_027/patches/B.patch'
B_SHA='84b85546968b3b88617cfcb0658422c9ce6bc120fd623a391f661218b43fae21'
KERNEL='human_eye_plugin/surface_proximity.py'

def git(*args): return subprocess.check_output(['git',*args],cwd=ROOT)
def artifact(path):
    path=Path(path).resolve(strict=True); raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def blob(raw): return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def once(path,raw):
    path=Path(path).resolve()
    if not path.is_relative_to(HERE): raise ValueError('033 output scope')
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=raw: raise ValueError('retained output differs: '+str(path))
    else:
        with path.open('xb') as stream: stream.write(raw)
    return artifact(path)
def fresh(path,doc): return once(path,json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')

def apply_one(raw,rows):
    original=raw.decode().splitlines(keepends=True); result=[];position=0;at=0
    while at<len(rows):
        m=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',rows[at])
        if m is None: raise ValueError('patch hunk')
        target=int(m.group(1))-1
        if target<position: raise ValueError('patch overlap')
        result.extend(original[position:target]);position=target;at+=1
        while at<len(rows) and not rows[at].startswith('@@ '):
            row=rows[at]
            if row[:1] in (' ','-'):
                if position>=len(original) or original[position]!=row[1:]: raise ValueError('patch context')
                if row[0]==' ': result.append(original[position])
                position+=1
            elif row.startswith('+'): result.append(row[1:])
            else: raise ValueError('patch line')
            at+=1
    result.extend(original[position:]);return ''.join(result).encode()

def apply_files(sources,patch):
    groups={};current=None;rows=patch.decode().splitlines(keepends=True);at=0
    while at<len(rows):
        row=rows[at]
        if row.startswith('--- a/'):
            current=row[6:].rstrip('\r\n');at+=1
            if rows[at]!='+++ b/'+current+'\n' or current in groups or current not in sources: raise ValueError('patch path')
            groups[current]=[]
        elif current is None: raise ValueError('patch prefix')
        else: groups[current].append(row)
        at+=1
    updated=dict(sources)
    for name,lines in groups.items(): updated[name]=apply_one(sources[name],lines)
    return updated

def baseline_sources():
    paths=('human_eye_plugin/surface_proximity.py','human_eye_plugin/scene_cache.py',
           'human_eye_plugin/surface_scan.py','human_eye_plugin/task_query.py')
    return {p:git('show',BASE+':'+p) for p in paths}
def b_sources():
    patch=git('show',B_REF)
    if hashlib.sha256(patch).hexdigest()!=B_SHA: raise ValueError('fixed B patch')
    ref=once(PRIVATE/'patch_inputs/B.patch',patch);ref.update(source=B_REF,blob=git('rev-parse',B_REF).decode().strip())
    return apply_files(baseline_sources(),patch),ref

NEGATIVE = '''class _SurfaceScanNegative:
    """Private d>threshold proof, optionally also d²>=complete lower_key."""
    __slots__ = ('threshold_key', 'work', 'lower_key', 'lower_strict')

    def __init__(self, threshold_key, work=None, *, lower_key=None):
        self.threshold_key = tuple(threshold_key)
        self.work = {} if work is None else dict(work)
        self.lower_key = None if lower_key is None else tuple(lower_key)
        self.lower_strict = False

    def _cache_payload(self):
        value = {'_surface_scan_negative_v1': list(self.threshold_key)}
        if self.lower_key is not None:
            value.update(_surface_scan_lower_v1=list(self.lower_key), _surface_scan_lower_strict=False)
        return value

    def _exclusion_kind(self, threshold_key, checkpoint):
        if _compare_distance_keys(threshold_key, self.threshold_key, checkpoint) <= 0:
            return 'threshold'
        if self.lower_key is not None:
            checkpoint('surface_scan_lower_cache_compare')
            if _compare_distance_keys(threshold_key, self.lower_key, checkpoint) < 0:
                return 'lower_bound'
        return None

    @classmethod
    def _from_cache(cls, value):
        if type(value) is not dict or '_surface_scan_negative_v1' not in value:
            return None
        base = {'_surface_scan_negative_v1'}
        enhanced = base | {'_surface_scan_lower_v1', '_surface_scan_lower_strict'}
        if set(value) not in (base, enhanced):
            raise ValueError('Invalid private surface scan negative proof fields')
        def key(raw):
            if (type(raw) is not list or len(raw) != 3 or any(type(x) is not int for x in raw)
                    or raw[0] < 0 or raw[1] <= 0 or raw[0].bit_length() > MAX_BITS
                    or raw[1].bit_length() > MAX_BITS or abs(raw[2]) > 4 * MAX_BITS):
                raise ValueError('Invalid private surface scan negative proof')
            return raw
        threshold = key(value['_surface_scan_negative_v1'])
        lower = None
        if set(value) == enhanced:
            if value['_surface_scan_lower_strict'] is not False:
                raise ValueError('Unsupported private lower-bound strictness')
            lower = key(value['_surface_scan_lower_v1'])
        return cls(threshold, lower_key=lower)
'''

COLLECTOR = '''SCAN_LOWER_PROOF_MAX_UNITS = 65536
SCAN_LOWER_PROOF_HEADROOM = 128


class _ScanLowerUnavailable(Exception):
    pass


class _ScanLowerProof:
    """Scalar min over the original disjoint terminal Cartesian partition.

    Node exits discharge count(left)*count(right), leaf exits discharge1.
    Full negative traversal plus remaining==0 permits d²>=min(terminal bounds).
    No source arrays or traversal log are retained by the certificate or cache.
    Optional arithmetic uses its own frozen allowance; B Work is not changed.
    Original checkpoint exceptions are never caught as optional refusals.
    """
    def __init__(self, bound, budget, factor, total_pairs):
        self.bound, self.budget, self.factor = bound, budget, factor
        self.total = self.remaining = total_pairs
        self.minimum = None
        self.active = True
        self.units = 0
        self.result_key = None
        budget.counts.update(scan_lower_bound_status='collecting', scan_lower_bound_private_units=0,
            scan_lower_bound_obligations_total=total_pairs, scan_lower_bound_obligations_completed=0,
            scan_lower_bound_terminals=0)

    def stop(self, reason):
        self.active = False
        self.minimum = None
        self.budget.counts.update(scan_lower_bound_status='no_upgrade', scan_lower_bound_fallback_reason=reason)

    def _charge(self, name, amount=1):
        if MAX_WORK_UNITS - self.budget.counts['work_units'] < SCAN_LOWER_PROOF_HEADROOM:
            raise _ScanLowerUnavailable('B_work_headroom')
        if self.units + amount > SCAN_LOWER_PROOF_MAX_UNITS:
            raise _ScanLowerUnavailable('private_work_limit')
        self.budget.checkpoint('surface_scan_lower_' + name)
        self.units += amount
        self.budget.counts['scan_lower_bound_private_units'] = self.units

    def _integer(self, value, cap):
        if type(value) is not int or abs(value).bit_length() > cap:
            raise _ScanLowerUnavailable('integer_width')
        return value

    def _add(self, a, b):
        self._charge('arithmetic')
        self._integer(a, _MAX_SCRATCH_BITS); self._integer(b, _MAX_SCRATCH_BITS)
        if a and b and max(abs(a).bit_length(), abs(b).bit_length()) + 1 > _MAX_SCRATCH_BITS:
            raise _ScanLowerUnavailable('integer_width')
        return a + b

    def _mul(self, a, b):
        self._charge('arithmetic')
        self._integer(a, _MAX_SCRATCH_BITS); self._integer(b, _MAX_SCRATCH_BITS)
        if a and b and abs(a).bit_length() + abs(b).bit_length() > _MAX_SCRATCH_BITS:
            raise _ScanLowerUnavailable('integer_width')
        return a * b

    def _compare(self, a, b):
        self._charge('compare')
        left, right = self._mul(a[0], b[1]), self._mul(b[0], a[1])
        return (left > right) - (left < right)

    def _record(self, kind, weight, make):
        if not self.active:
            return
        try:
            self._charge('terminal')
            if type(weight) is not int or not 0 < weight <= self.remaining:
                raise _ScanLowerUnavailable('coverage_invariant')
            numerator, denominator = make()
            self._integer(numerator, _MAX_SCRATCH_BITS); self._integer(denominator, _MAX_SCRATCH_BITS)
            if numerator < 0 or denominator <= 0:
                raise _ScanLowerUnavailable('invalid_ratio')
            self._charge('normalize', 3)
            divisor = math.gcd(numerator, denominator)
            ratio = (numerator // divisor, denominator // divisor)
            self._integer(ratio[0], MAX_BITS); self._integer(ratio[1], MAX_BITS)
            if self._compare(ratio, self.bound) <= 0:
                raise _ScanLowerUnavailable('terminal_not_strictly_above_request')
            if self.minimum is None or self._compare(ratio, self.minimum) < 0:
                self.minimum = ratio
            self.remaining -= weight
            counts = self.budget.counts
            counts['scan_lower_bound_obligations_completed'] = self.total - self.remaining
            counts['scan_lower_bound_terminals'] += 1
            name = 'scan_lower_bound_' + kind
            counts[name] = counts.get(name, 0) + 1
        except _ScanLowerUnavailable as exc:
            self.stop(str(exc))

    def aabb(self, left, right, weight=1, kind='leaf_aabb'):
        def make():
            total = 0
            for (lo, hi), (other_lo, other_hi) in zip(left, right):
                gap = max(self._add(lo, -other_hi), self._add(other_lo, -hi), 0)
                total = self._add(total, self._mul(gap, gap))
            return total, 1
        self._record(kind, weight, make)

    def plane(self, a, b, planes):
        def make():
            if planes is None:
                raise _ScanLowerUnavailable('missing_plane_exit')
            distances, squared = (planes[0], a[2]) if planes[1] is None else (planes[1], b[2])
            if not squared or not distances or not (all(x > 0 for x in distances) or all(x < 0 for x in distances)):
                raise _ScanLowerUnavailable('unqualified_plane_exit')
            gap = min(abs(x) for x in distances)
            return self._mul(gap, gap), squared
        self._record('plane', 1, make)

    def exact_leaf(self, candidate):
        def make():
            if candidate is None:
                raise _ScanLowerUnavailable('missing_exact_leaf')
            return candidate[0], candidate[1]
        self._record('exact_leaf', 1, make)

    def finish(self):
        if self.result_key is not None:
            return list(self.result_key)
        if not self.active:
            return None
        try:
            self._charge('finish')
            if self.remaining != 0 or self.minimum is None:
                raise _ScanLowerUnavailable('incomplete_terminal_partition')
            self.result_key = tuple(_exact_distance_key(*self.minimum, self.factor))
            self.active = False
            self.budget.counts.update(scan_lower_bound_status='complete', scan_lower_bound_key=list(self.result_key),
                                     scan_lower_bound_relation='ge')
            return list(self.result_key)
        except _ScanLowerUnavailable as exc:
            self.stop(str(exc))
            return None


'''

def one(text,old,new):
    if text.count(old)!=1:raise ValueError('D anchor not unique: '+old[:100])
    return text.replace(old,new,1)
def function(text,name,change):
    nodes=[n for n in ast.walk(ast.parse(text)) if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name]
    if len(nodes)!=1:raise ValueError('D function not unique: '+name)
    n=nodes[0];lines=text.splitlines(keepends=True);old=''.join(lines[n.lineno-1:n.end_lineno]);new=change(old)
    return ''.join(lines[:n.lineno-1])+new+''.join(lines[n.end_lineno:])

def d_sources(sources):
    updated=dict(sources);text=sources[KERNEL].decode()
    text=function(text,'_SurfaceScanNegative',lambda old:NEGATIVE.rstrip())
    text=one(text,'def _nearest_linear(',COLLECTOR+'def _nearest_linear(')
    def linear(old):
        old=one(old,'_search_bound=None):','_search_bound=None, _lower_proof=None):')
        old=one(old,"                    budget.counts['aabb_pruned_pairs'] += 1\n                    continue", "                    budget.counts['aabb_pruned_pairs'] += 1\n                    if _lower_proof is not None:\n                        _lower_proof.aabb(left[4], right[4])\n                    continue")
        old=one(old,'                best = candidate\n            if best is not None',"                best = candidate\n                if _lower_proof is not None:\n                    _lower_proof.stop('positive_hit')\n                    _lower_proof = None\n            elif _lower_proof is not None:\n                _lower_proof.exact_leaf(candidate)\n            if best is not None")
        return old
    text=function(text,'_nearest_linear',linear)
    def tree(old):
        old=one(old,'_search_bound=None):','_search_bound=None, _lower_proof=None):')
        old=one(old,"                budget.counts['subtree_pruned_pairs'] += left[2]*right[2]\n                continue", "                budget.counts['subtree_pruned_pairs'] += left[2]*right[2]\n                if _lower_proof is not None:\n                    _lower_proof.aabb(tuple(zip(left[0], left[1])), tuple(zip(right[0], right[1])), left[2]*right[2], 'node_aabb')\n                continue")
        old=one(old,"                            budget.counts['aabb_pruned_pairs'] += 1\n                            continue", "                            budget.counts['aabb_pruned_pairs'] += 1\n                            if _lower_proof is not None:\n                                _lower_proof.aabb(a[4], b[4])\n                            continue")
        old=one(old,"                            budget.counts['plane_pruned_pairs'] += 1\n                            continue", "                            budget.counts['plane_pruned_pairs'] += 1\n                            if _lower_proof is not None:\n                                _lower_proof.plane(a, b, planes)\n                            continue")
        old=one(old,'                            and candidate[0] * _search_bound[1] > _search_bound[0] * candidate[1])):\n                        continue', '                            and candidate[0] * _search_bound[1] > _search_bound[0] * candidate[1])):\n                        if _lower_proof is not None:\n                            _lower_proof.exact_leaf(candidate)\n                        continue')
        old=one(old,'                    if best is None:\n                        best,best_pair = candidate,pair',"                    if best is None:\n                        if _lower_proof is not None:\n                            _lower_proof.stop('positive_hit')\n                            _lower_proof = None\n                        best,best_pair = candidate,pair")
        return old
    text=function(text,'_nearest_tree',tree)
    def nearest(old):
        old=one(old,'_search_bound=None):','_search_bound=None, _lower_proof=None):')
        return old.replace('_search_bound=_search_bound)','_search_bound=_search_bound, _lower_proof=_lower_proof)')
    text=function(text,'_nearest',nearest)
    def measure(old):
        old=one(old,'        if contact is None:\n            trees = None',"        lower_proof = (_ScanLowerProof(search_bound, budget, factor, len(prepared[0])*len(prepared[1]))\n                       if search_bound is not None else None)\n        if contact is None:\n            trees = None")
        old=one(old,'                              _search_bound=search_bound)','                              _search_bound=search_bound, _lower_proof=lower_proof)')
        old=one(old,'                negative = _SurfaceScanNegative(scan_key, budget.counts)',"                lower_key = lower_proof.finish() if lower_proof is not None else None\n                negative = _SurfaceScanNegative(scan_key, budget.counts, lower_key=lower_key)")
        return old
    text=function(text,'measure_surface_proximity',measure);updated[KERNEL]=text.encode()
    name='human_eye_plugin/scene_cache.py';text=sources[name].decode()
    text=one(text,"                usable = (negative is None or (dependency_bound and _surface_scan_threshold_key is not None\n                    and _compare_distance_keys(_surface_scan_threshold_key, negative.threshold_key, proof_checkpoint) <= 0))", "                negative_kind = (negative._exclusion_kind(_surface_scan_threshold_key, proof_checkpoint)\n                    if negative is not None and dependency_bound and _surface_scan_threshold_key is not None else None)\n                usable = negative is None or negative_kind is not None")
    text=one(text,"                        _diagnostics['surface_negative_cache_hit'] = True", "                        _diagnostics['surface_negative_cache_hit'] = True\n                        _diagnostics['surface_lower_bound_cache_hit'] = negative_kind == 'lower_bound'\n                        _diagnostics['surface_negative_threshold_key'] = list(negative.threshold_key)\n                        if negative.lower_key is not None:\n                            _diagnostics['surface_lower_bound_key'] = list(negative.lower_key)\n                            _diagnostics['surface_lower_bound_relation'] = 'ge'")
    text=one(text,"            encoded = _encode(value._cache_payload() if is_negative else value)","            if is_negative and value.lower_key is not None and _diagnostics is not None:\n                _diagnostics.update(surface_lower_bound_issued=True, surface_lower_bound_key=list(value.lower_key),\n                    surface_lower_bound_relation='ge', surface_negative_threshold_key=list(value.threshold_key))\n            encoded = _encode(value._cache_payload() if is_negative else value)")
    updated[name]=text.encode()
    name='human_eye_plugin/surface_scan.py';text=sources[name].decode()
    text=one(text,"        if _compare_distance_keys(threshold_key, measured.threshold_key, checkpoint) <= 0:","        if measured._exclusion_kind(threshold_key, checkpoint) is not None:")
    text=one(text,'        return _SurfaceScanNegative(measured.threshold_key)','        return _SurfaceScanNegative(measured.threshold_key, lower_key=measured.lower_key)')
    text=one(text,"                        entry['negative_threshold_sq_key'] = list(measured.threshold_key)","                        entry['negative_threshold_sq_key'] = list(measured.threshold_key)\n                        if measured.lower_key is not None:\n                            entry['lower_bound_sq_key'] = list(measured.lower_key)\n                            entry['lower_bound_relation'] = 'ge'")
    updated[name]=text.encode()
    return updated

def build(arm):
    if arm not in ('A','B','D'): raise ValueError('A/B/D required')
    directory=PRIVATE/'runtime'/arm;repo=directory/'repo';marker=directory/'BUILD.json'
    if marker.exists():
        doc=json.loads(marker.read_bytes())
        for ref in doc['files']:
            now=artifact(ref['path'])
            if any(now[k]!=ref[k] for k in ('bytes','sha256')): raise ValueError('frozen source changed')
        return doc
    if repo.exists(): raise ValueError('partial build retained')
    started=time.perf_counter();names=git('ls-tree','--name-only',BASE).decode().splitlines()
    roots=['human_eye_plugin','human_eye_module1_operators',*[n for n in names if n.endswith('.py') or n in ('pyproject.toml','README.md')]]
    repo.mkdir(parents=True,exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(git('archive','--format=tar',BASE,'--',*roots)),mode='r:') as archive:
        for entry in archive:
            name=PurePosixPath(entry.name);target=repo.joinpath(*name.parts).resolve()
            if name.is_absolute() or '..' in name.parts or entry.issym() or entry.islnk() or not target.is_relative_to(repo.resolve()): raise ValueError('unsafe archive')
            if entry.isdir():target.mkdir(parents=True,exist_ok=True)
            elif entry.isfile():once(target,archive.extractfile(entry).read())
    baseline=[]
    for entry in git('ls-tree','-r','-z',BASE,'--',*roots).split(b'\0'):
        if not entry:continue
        head,name=entry.split(b'\t',1);mode,kind,expected=head.decode().split()
        if kind!='blob':continue
        name=name.decode();raw=(repo/name).read_bytes()
        if blob(raw)!=expected:raise ValueError('Git blob differs')
        baseline.append(dict(artifact(repo/name),relative_path=name,blob=expected))
    fresh(directory/'EXTRACTION.json',dict(arm=arm,baseline=BASE,repo=str(repo.resolve()),files=baseline))
    patches=[]
    if arm!='A':
        sources,ref=b_sources();patches.append(ref)
        if arm=='D':
            updated=d_sources(sources)
            diff=''.join(''.join(difflib.unified_diff(sources[p].decode().splitlines(keepends=True),raw.decode().splitlines(keepends=True),fromfile='a/'+p,tofile='b/'+p)) for p,raw in updated.items() if raw!=sources[p]).encode()
            if apply_files(sources,diff)!=updated:raise ValueError('D patch roundtrip')
            patches.append(once(HERE/'D.patch',diff));sources=updated
        for name,raw in sources.items():ast.parse(raw);(repo/name).write_bytes(raw)
    files=[];changed=[]
    for old in baseline:
        name=old['relative_path'];raw=(repo/name).read_bytes();h=blob(raw)
        files.append(dict(artifact(repo/name),relative_path=name,baseline_blob=old['blob'],actual_blob=h))
        if h!=old['blob']:changed.append(name)
    builder=Path(__file__).read_bytes();builder=once(PRIVATE/'build_sources'/(hashlib.sha256(builder).hexdigest()+'.py'),builder)
    doc=dict(schema='m6-033-isolated-runtime-v1',status='built',arm=arm,baseline_commit=BASE,repo=str(repo.resolve()),files=files,
        changed_modules=changed,patches=patches,patch=patches[-1] if patches else None,builder_snapshot=builder,
        extraction=artifact(directory/'EXTRACTION.json'),built_at_UTC=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
        wall_s=time.perf_counter()-started,Blender_started=False,Git_mutations=0,installation='source-only checkout')
    fresh(marker,doc);return doc

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--arms',nargs='+',choices=('A','B','D'),default=['A','B']);a=p.parse_args()
    for arm in a.arms:
        doc=build(arm);print(json.dumps(dict(arm=arm,repo=doc['repo'],files=len(doc['files']),status=doc['status'])),flush=True)
