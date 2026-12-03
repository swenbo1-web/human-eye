"""Private caller-side scheduling of reads on independently owned, ready documents."""
from collections import OrderedDict, deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from ipaddress import ip_address
import json
import os
from pathlib import Path
from statistics import median
from threading import Condition, Thread, current_thread
from time import perf_counter_ns


@dataclass(frozen=True)
class Endpoint:
    document: Path
    host: str
    port: int
    state_file: Path
    observe: Callable[[dict], tuple[dict, int]]

    def bindings(self):
        address = ip_address(self.host)
        address = getattr(address, 'ipv4_mapped', None) or address
        return {
            ('document', os.path.normcase(str(self.document.resolve()))),
            ('socket', str(address), self.port),
            ('state', os.path.normcase(str(self.state_file.resolve()))),
        }


def owner_groups(endpoints):
    """Aliases sharing any document, socket or state file occupy one FIFO."""
    components = []
    for name, endpoint in endpoints.items():
        bindings = endpoint.bindings()
        names = {name}
        separate = []
        for known, members in components:
            if known.isdisjoint(bindings):
                separate.append((known, members))
            else:
                bindings.update(known)
                names.update(members)
        components = [*separate, (bindings, names)]
    return {name: i for i, (_, names) in enumerate(components) for name in names}


class History:
    def __init__(self, priors):
        self.priors = priors
        self.last = None
        self.repeat_count = 0
        self.last_ns = 0
        self.samples = OrderedDict()

    def predict(self, key, kind):
        phase = 'repeat' if self.last is not None and self.last[0] == key else 'first'
        samples = self.samples.get((key, phase))
        if samples:
            return phase, median(samples), 'document'
        return phase, self.priors[kind][phase], 'query_kind'

    def observe(self, key, revision, service_ms, end_ns):
        phase = 'repeat' if self.last == (key, revision) else 'first'
        self.repeat_count = self.repeat_count + 1 if phase == 'repeat' else 0
        self.last_ns = end_ns
        self.last = key, revision
        self.samples.setdefault((key, phase), deque(maxlen=5)).append(service_ms)
        self.samples.move_to_end((key, phase))
        if len(self.samples) > 32:
            self.samples.popitem(last=False)


@dataclass(eq=False)
class Read:
    sequence: int
    endpoint: str
    owner: int
    key: str
    kind: str
    interactive: bool
    submitted_ns: int
    deadline_ns: int
    future: Future = field(default_factory=Future)
    epoch: int = 0
    start_ns: int = 0
    end_ns: int = 0
    published_ns: int = 0
    phase: str = ''
    prior_ms: float = 0
    source: str = ''
    confirmed: bool = False
    busy_companion: bool = False
    last_foreground_ns: int = 0
    decisions: dict = field(default_factory=dict)


class SupersededRead(Exception):
    """A local edit invalidated an in-flight read."""


class DocumentQueue:
    def __init__(self, endpoints, model, resources, mode='foreground'):
        if mode not in ('fifo', 'shadow', 'two', 'adaptive', 'confirmed', 'foreground'):
            raise ValueError(mode)
        self.endpoints = dict(endpoints)
        self.owners = owner_groups(self.endpoints)
        self.epochs = dict.fromkeys(self.owners.values(), 0)
        self.history = {key: History(model['prior_ms']) for key in endpoints}
        self.mode = mode
        self.model = model
        self.resources = resources
        self.pending = []
        self.active = {}
        self.completed = deque()
        self.sequence = 0
        self.closing = False
        self.cv = Condition()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='document-read')
        self.dispatcher = Thread(target=self._run, name='document-queue')
        self.dispatcher.start()

    def submit(self, endpoint, query, *, interactive=False, deadline_ns):
        start = perf_counter_ns()
        key = json.dumps(query, sort_keys=True, allow_nan=False, separators=(',', ':'))
        kind = query['mode']
        if kind not in self.model['prior_ms']:
            raise ValueError('unsupported read kind')
        with self.cv:
            if self.closing:
                raise RuntimeError('queue is closed')
            self.sequence += 1
            request = Read(self.sequence, endpoint, self.owners[endpoint], key, kind,
                           interactive, start, deadline_ns)
            self.pending.append(request)
            self.cv.notify()
            return request

    def invalidate(self, endpoint):
        with self.cv:
            owner = self.owners[endpoint]
            self.epochs[owner] += 1
            for name, group in self.owners.items():
                if group == owner:
                    self.history[name].last = None
                    self.history[name].repeat_count = 0
            self.cv.notify()

    def close(self):
        with self.cv:
            self.closing = True
            self.cv.notify()
        if current_thread() is self.dispatcher:
            return
        self.dispatcher.join()
        self.pool.shutdown()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _heads(self, now):
        heads = {}
        for job in self.pending:
            if job.owner not in self.active:
                heads.setdefault(job.owner, job)
        if self.mode == 'fifo':
            return list(heads.values())
        def priority(job):
            if now - job.submitted_ns >= self.model['aging_ms'] * 1e6:
                return 0, job.sequence
            return (1 if job.interactive else 2), job.sequence
        return sorted(heads.values(), key=priority)

    def _overlap(self, job, running, now):
        try:
            slots, free, busy = self.resources()
        except (OSError, ValueError):
            slots, free, busy = 1, 0, None
        sample = {'busy': busy, 'slots': slots}
        if slots < 2 or free < self.model['memory_bytes'] or busy is None:
            return False, 'resources', sample
        saturated = busy >= self.model['busy_fraction']
        quiet_reads = (self.mode == 'confirmed' and job.confirmed and running.confirmed
                       and not running.busy_companion and running.epoch == self.epochs[running.owner]
                       and not running.future.done()
                       and now-self.history[running.endpoint].last_ns <= self.model['max_age_s'] * 1e9)
        elapsed = max(0, (now-running.start_ns)/1e6)
        age = self.model['aging_ms']
        foreground = (self.mode == 'foreground' and job.interactive and not running.interactive
                      and not running.future.done() and running.epoch == self.epochs[running.owner]
                      and now-job.submitted_ns >= age*1e6 and elapsed-running.prior_ms >= max(age, job.prior_ms)
                      and now-running.last_foreground_ns >= age*1e6)
        if saturated and not (quiet_reads or foreground):
            return False, 'cpu_busy', sample

        remaining = max(0, running.prior_ms - elapsed)
        # An edit can turn a predicted hit into a long read. An interactive arrival
        # may bypass an overdue background read without guessing its residual work.
        overdue = remaining == 0 and job.interactive and not running.interactive
        cost = self.model['overlap']['repeat' if job.phase == running.phase == 'repeat' else 'first']
        extra = cost['dispatch_ms'] + min(remaining, job.prior_ms) * cost['interference']
        sample.update(remaining_ms=remaining, extra_ms=extra)
        if (job.prior_ms + extra) * 1.2 >= (job.deadline_ns - now) / 1e6:
            return False, 'deadline', sample
        if saturated and foreground:
            return True, 'overdue_foreground', sample
        if running.interactive and not job.interactive and (
                extra > max(5, 0.1 * running.prior_ms) or
                (remaining + extra) * 1.2 >= (running.deadline_ns - now) / 1e6):
            return False, 'protect_interactive', sample
        if job.interactive and not running.interactive and (overdue or remaining - extra >= 5):
            return True, 'confirmed_hot_overlap' if saturated else 'interactive_wait', sample
        saved = min(remaining, job.prior_ms) - extra
        allow = saved >= max(5, 0.10 * (remaining + job.prior_ms))
        if allow:
            return True, 'confirmed_hot_overlap' if saturated else 'net_gain', sample
        return False, 'small_gain', sample

    def _dispatch(self, now):
        while len(self.active) < 2 and (heads := self._heads(now)):
            job = heads[0]
            history = self.history[job.endpoint]
            job.phase, job.prior_ms, job.source = history.predict(job.key, job.kind)
            if self.mode == 'confirmed':
                job.confirmed = (job.phase == 'repeat' and history.repeat_count >= self.model['min_repeats']
                                 and now-history.last_ns <= self.model['max_age_s'] * 1e9)
            companion = None
            foreground_peer = None
            if self.active:
                if self.mode == 'fifo':
                    return
                if self.mode != 'two':
                    running = next(iter(self.active.values()))
                    allow, reason, sample = self._overlap(job, running, now)
                    job.decisions.setdefault(reason, dict(at_ns=now, allow=allow, **sample))
                    if not allow or self.mode == 'shadow':
                        return
                    if reason == 'confirmed_hot_overlap':
                        companion = running
                    if reason == 'overdue_foreground':
                        foreground_peer = running
            self.pending.remove(job)
            if not job.future.set_running_or_notify_cancel():
                continue
            if companion is not None:
                companion.busy_companion = True
                # This request has also used its one overlapping peer under saturation.
                job.busy_companion = True
            job.start_ns = perf_counter_ns()
            if foreground_peer is not None:
                foreground_peer.last_foreground_ns = job.start_ns
            job.epoch = self.epochs[job.owner]
            self.active[job.owner] = job
            self.pool.submit(self._call, job)

    def _call(self, job):
        try:
            if perf_counter_ns() >= job.deadline_ns:
                raise TimeoutError('queue deadline')
            receipt = self.endpoints[job.endpoint].observe(json.loads(job.key))
            outcome = (receipt, receipt[0]['binding']['scene_revision'], None)
        except BaseException as error:
            outcome = (None, None, error)
        with self.cv:
            job.end_ns = perf_counter_ns()
            self.completed.append((job, *outcome))
            self.cv.notify()

    def _collect(self, now):
        deliveries = []
        while self.completed:
            job, receipt, revision, error = self.completed.popleft()
            del self.active[job.owner]
            if job.future.done():
                self.history[job.endpoint].repeat_count = 0
                continue
            if now >= job.deadline_ns:
                error = TimeoutError('receipt deadline')
            if job.epoch != self.epochs[job.owner]:
                error = SupersededRead()
            deliveries.append((job, receipt, revision, error))
        for job in list(self.pending):
            if job.future.cancelled():
                self.pending.remove(job)
            elif now >= job.deadline_ns:
                self.pending.remove(job)
                if job.future.set_running_or_notify_cancel():
                    deliveries.append((job, None, None, TimeoutError('queue deadline')))
        for job in self.active.values():
            if not job.future.done():
                if job.epoch != self.epochs[job.owner]:
                    deliveries.append((job, None, None, SupersededRead()))
                elif now >= job.deadline_ns:
                    deliveries.append((job, None, None, TimeoutError('receipt deadline')))
        return deliveries

    def _run(self):
        while True:
            with self.cv:
                now = perf_counter_ns()
                deliveries = self._collect(now)
                if not deliveries:
                    self._dispatch(now)
                    if self.closing and not self.pending and not self.active:
                        self.pool.shutdown(wait=False)
                        return
                    due = [job.deadline_ns for job in (*self.pending, *self.active.values())
                           if not job.future.done()]
                    if self.pending and self.active and self.mode in ('adaptive', 'confirmed', 'foreground', 'shadow'):
                        due.append(now + 100_000_000)
                    timeout = max(0, (min(due) - perf_counter_ns()) / 1e9) if due else None
                    self.cv.wait(timeout)
            # User callbacks may submit another request. Release the queue lock before publication.
            for job, value, revision, error in deliveries:
                with self.cv:
                    job.published_ns = perf_counter_ns()
                    if error is None:
                        if job.published_ns >= job.deadline_ns:
                            error = TimeoutError('receipt deadline')
                        elif job.epoch != self.epochs[job.owner]:
                            error = SupersededRead()
                    if error is None:
                        self.history[job.endpoint].observe(job.key, revision, (job.end_ns-job.start_ns)/1e6, job.end_ns)
                    elif job.start_ns:
                        self.history[job.endpoint].repeat_count = 0
                if error is None:
                    job.future.set_result(value)
                else:
                    job.future.set_exception(error)
