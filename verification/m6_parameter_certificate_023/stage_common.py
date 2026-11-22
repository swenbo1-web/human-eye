"""Use the frozen 022 B route and its native cache for 023."""
from collections import Counter
import hashlib
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
OLD = HERE.parent / "m6_shared_candidate_traversal_022"
ROOT = HERE.parents[1]
CYCLE = "M6-PARAMETER-CERTIFICATE-023"
BASE = "be7d62f1aa46ab27cd25b059d60badb9bdbc4ff1"
CONTRACT = "471aaa57aab67ca7433dd67310d676f8a27e1c65"
RESEARCH = "e663c8efd"
REAL = ("arms_up", "reach_forward")
ENDPOINTS = (*REAL, "zero_neutral", "spot")
CLASSES = ("empty", "legal_shared_simplex", "boundary_contact", "coplanar_overlap", "transverse_crossing", "unknown")
CLASS_IDS = {name: index for index, name in enumerate(CLASSES)}
GATE_MINIMUM = .01

sys.path.insert(1, str(OLD))
import benchmark as old
from classification import PairClassifier
from experiment_plan import PYTHON, artifact, fresh, np, read, verify
from input_binding import load_inputs


def pin_contract():
    """Verify the original executable inputs and fix the proof and decision scope."""
    begin = time.perf_counter()
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=HERE, text=True).strip()
    base_ref = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    if branch != "codex/m6-model-selection-001" or base_ref != BASE:
        raise ValueError("wrong_023_implementation_base")
    frozen = OLD / "private/EXECUTION_FREEZE.json"
    previous = read(frozen)
    for ref in [previous["plan"], previous["inputs"], previous["independent_archive_witnesses"], *previous["code"]]:
        verify(ref)
    hash_blob = lambda text: hashlib.sha256(subprocess.check_output(["git","show",text],cwd=HERE)).hexdigest()
    seal = fresh(PRIVATE/"ENDPOINT_PLAN.json", dict(cycle_id=CYCLE, base=BASE, branch=branch,
        contract=CONTRACT, contract_sha256=hash_blob(CONTRACT+":docs/M6_PARAMETER_CERTIFICATE_023_TASK.md"),
        research=RESEARCH, research_probe_sha256=hash_blob(RESEARCH+":verification/m6_candidate_family_research/probe.py"),
        old_execution=artifact(frozen), old_inputs=previous["inputs"],
        old_correctness_gate=artifact(OLD/"private/correctness/v1/GATE.json"),
        old_timing=artifact(OLD/"private/timings/v1/RECEIPT.json"),
        independent_021=previous["independent_archive_witnesses"],
        endpoints=ENDPOINTS, result_class_codes=CLASS_IDS,
        decision_rule=dict(zero_false_exclusions=True, complete_normalized_B_equivalence=True,
            required_fraction=GATE_MINIMUM, base="minimum fraction of actual B exact predicate calls saved for smooth in each pose",
            note="chosen before capture as an absolute opportunity gate; not a wall-clock acceptance threshold"),
        valid_geometry="022 frozen same-pose common native domain only; exact degenerates unproven, never certified",
        measure="real ordered B narrow calls, with original baseline exact cache copied and shared in original candidate order",
        setup_wall_s=time.perf_counter()-begin))
    print(seal["sha256"])
    return seal


def verified_plan():
    plan = read(PRIVATE/"ENDPOINT_PLAN.json")
    for key in ("old_execution","old_inputs","old_correctness_gate","old_timing","independent_021"):
        verify(plan[key])
    for ref in read(Path(plan["old_execution"]["path"]))["code"]:
        verify(ref)
    return plan


class CertificateResults(dict):
    """Expose a proved empty row under exactly the key already probed by 022."""
    def __init__(self, original, policy, record_decisions=False):
        super().__init__(original)
        self.policy = policy
        self.classifier = None
        self.pair = None
        self.tally = Counter()
        self.decisions = [] if record_decisions else None

    def __contains__(self, key):
        if super().__contains__(key):
            return True
        i, j = self.pair
        result = self.policy.separate(i, j)
        self.tally[str(result.reason)] += 1
        if self.decisions is not None:
            self.decisions.append((i, j, bool(result.separated), str(result.reason)))
        if not result.separated:
            return False
        self.tally["certified"] += 1
        native = self.classifier.native
        if native.keys[i] != key[1]:
            i, j = j, i
        if native.keys[i] != key[1] or native.keys[j] != key[3]:
            raise ValueError("certificate_native_pair_disagrees_with_exact_cache_key")
        self[key] = {"classification":"empty", "extra_intersection":False,
            "proper_transverse_crossing":False, "dimension":None, "relation":None,
            "pair_native_keys":(key[1],key[3]), "shared_source_vertex_ids":(),
            "witness_exact_source_units":(),
            "pair_geometry_sha256":(self.classifier.geometry[i][2], self.classifier.geometry[j][2]),
            "context_sha256":key[0], "unknown_reason":None}
        return True


def classified(pairs, classifier, output, *, results=None, trace=False):
    missed, exact, codes = (np.empty(len(pairs),dtype=d) for d in (bool,bool,np.uint8)) if trace else (None,None,None)
    counts = classifier.cache.counts
    for at, (i, j) in enumerate(pairs):
        pair = (int(i), int(j))
        if results is not None:
            results.pair = pair
        if trace:
            before = counts["misses"], counts["exact_predicate_calls"]
        row = classifier.classify(*pair)
        if trace:
            missed[at] = counts["misses"] > before[0]
            exact[at] = counts["exact_predicate_calls"] > before[1]
            codes[at] = CLASS_IDS[row["classification"]]
        if row["classification"] != "empty":
            output[pair] = row
        else:
            output.pop(pair, None)
    return dict(pairs=pairs,missed=missed,exact=exact,codes=codes) if trace else None


def route_trial(name, case, setup, mode="B", policy=None, trace=False):
    """Timed trial. Only active cache misses visit an optional certificate."""
    if mode == "B" and not trace:
        maps, metrics = old.trial("B",case,setup)
        return maps, metrics, None
    if (mode == "B") != (policy is None):
        raise ValueError("B is exact; P/I require a proof policy")
    started = time.perf_counter()
    cache = old.cache_copy(setup["base_cache"])
    results = None
    if policy is not None:
        results = CertificateResults(cache.results,policy,record_decisions=trace)
        cache.results = results
    boxes = old.refit(setup["tree"],setup["versions"])
    refitted = time.perf_counter()
    traversed = old.B(setup["tree"],boxes)
    swept = time.perf_counter()
    answers, traces, by_version = {}, {}, []
    for idx, coords in enumerate(case["vertices"][1:]):
        before_cache = cache.snapshot()
        before_certified = 0 if results is None else results.tally["certified"]
        classifier = PairClassifier(coords,setup["native"],cache=cache,copy_geometry=False)
        preparing = time.perf_counter()
        if results is not None:
            results.classifier = classifier
            policy.select(idx,coords)
        prepared_s = time.perf_counter()-preparing
        output = setup["retained"][idx].copy()
        traces[idx] = classified(traversed.pairs[idx],classifier,output,results=results,trace=trace)
        answers[idx] = output
        after_cache = cache.snapshot()
        after_certified = 0 if results is None else results.tally["certified"]
        measured = {k: after_cache[k]-before_cache[k] for k in after_cache}
        certified = after_certified - before_certified
        by_version.append(dict(cache=measured, proof_preparation_s=prepared_s, cache_hits=measured["hits"]-certified,
            cache_misses=measured["misses"]+certified, certified=certified))
    done = time.perf_counter()
    stats = cache.snapshot()
    accepted = 0 if results is None else results.tally["certified"]
    receipt = dict(mode=mode,wall_s=done-started,cache_and_refit_wall_s=refitted-started,
        traversal_wall_s=swept-refitted,classify_and_assemble_wall_s=done-swept,
        counts=traversed.telemetry,cache=stats, cache_hits=stats["hits"]-accepted, cache_misses=stats["misses"]+accepted,
        certified=accepted,per_version=by_version,filter_counts={} if results is None else dict(results.tally),
        memory=old.high_water())
    if trace and results is not None:
        receipt["trace_filter_decisions"] = results.decisions
    return answers,receipt,traces if trace else None


def fingerprints(maps):
    return [old.fingerprint(value) for value in maps.values()]


def capture():
    """Record ordered B requests and exact cache facts before trying any projections."""
    plan = verified_plan()
    earlier = read(verify(plan["old_correctness_gate"]))
    previous_timing = read(verify(plan["old_timing"]))
    independent = read(verify(plan["independent_021"]))
    t = time.perf_counter()
    inputs = load_inputs(verify_sources=True)
    read_s = time.perf_counter()-t
    target = PRIVATE/"endpoint_capture"
    target.mkdir(parents=True,exist_ok=False)
    workloads = {}
    for name in ENDPOINTS:
        data = old.workload_for(name,inputs)
        cold = time.perf_counter()
        setup = old.prepare_workload(name,data)
        prepared_s = time.perf_counter()-cold
        answers, costs, trace = route_trial(name,data,setup,trace=True)
        recorded = earlier["workloads"][name]
        outprints = fingerprints(answers)
        if outprints != recorded["exact_fingerprints"] or setup["scope"] != recorded["scope"]:
            raise ValueError("endpoint_capture_drifted_from_022")
        receipt = read(verify(recorded["correctness_receipt"]))
        if old.fingerprint(setup["base"]) != old.fingerprint({tuple(key): row for key,row in receipt["baseline"]}):
            raise ValueError("baseline_fingerprint_changed")
        del receipt
        expected = read(verify(previous_timing["results"][name])) if name in REAL else None
        if expected:
            baseline_trial = next(row for row in expected["per_branch"] if row["mode"]=="B")
            if costs["cache"] != baseline_trial["cache"]:
                raise ValueError("instrumented_endpoint_cache_drifted_from_022_B")
        witnesses = old.named_witness_gate(name,inputs,setup["base"],answers,independent)
        flat = {f"{idx}_{key}": value for idx,row in trace.items() for key,value in row.items()}
        path = target/(name+".npz")
        with path.open("xb") as stream:
            np.savez_compressed(stream,**flat)
        workloads[name] = dict(rows=artifact(path), scope=setup["scope"],
            scope_domains=data["domains"], candidate_order=list(data["condition_order"][1:]), expected_native_fingerprints=outprints,
            expected_base_fingerprint=old.fingerprint(setup["base"]),
            known_021_witnesses=witnesses, cold_prepare_wall_s=prepared_s, costs=costs,
            by_candidate=[dict(requests=len(row["pairs"]), misses=int(row["missed"].sum()),
                exact_calls=int(row["exact"].sum()),
                exact_empty_calls=int((row["exact"] & (row["codes"]==CLASS_IDS["empty"])).sum()))
                for row in trace.values()])
        print({"workload":name,"cache":costs["cache"],"named_witnesses":witnesses},flush=True)
    done=fresh(target/"MANIFEST.json",dict(cycle_id=CYCLE, plan=artifact(PRIVATE/"ENDPOINT_PLAN.json"),
        implementation=artifact(HERE/"stage_common.py"), old_input_load_and_source_check_wall_s=read_s, workloads=workloads))
    print(done["sha256"])


if __name__ == "__main__":
    command, = sys.argv[1:]
    {"plan":pin_contract,"capture":capture}[command]()
