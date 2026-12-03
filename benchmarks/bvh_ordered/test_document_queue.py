import copy
from pathlib import Path
import sys
from threading import Event
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from document_queue import DocumentQueue, Endpoint, SupersededRead


QUERY = {'mode': 'surface_scan'}
MODEL = dict(prior_ms={'surface_scan': {'first': 300, 'repeat': 40}},
             overlap={k:dict(dispatch_ms=0.4, interference=0.1) for k in ('first', 'repeat')},
             aging_ms=5000, busy_fraction=0.85, memory_bytes=100)


def deadline(seconds=3):
    return time.perf_counter_ns() + int(seconds * 1e9)


class Host:
    def __init__(self, block=False):
        self.started = Event()
        self.release = Event()
        self.queries = []
        self.revision = 'v1'
        self.error = None
        if not block:
            self.release.set()

    def __call__(self, query):
        self.queries.append(query)
        self.started.set()
        if not self.release.wait(3):
            raise TimeoutError('test host release')
        if self.error:
            raise self.error
        return {'binding': {'scene_revision': self.revision}}, 100


def endpoint(index, host):
    return Endpoint(Path(f'doc_{index}'), '127.0.0.1', 37000+index, Path(f'state_{index}'), host)


def submit(queue, name, **options):
    return queue.submit(name, QUERY, deadline_ns=deadline(), **options)


class QueueTests(unittest.TestCase):
    def test_independent_read_during_long_rpc_and_transitive_alias_fifo(self):
        slow, alias, other = Host(True), Host(), Host()
        endpoints = {'a':endpoint(1, slow), 'b':Endpoint(Path('doc_2'), '::ffff:127.0.0.1', 37001, Path('state_2'), alias),
                     'c':Endpoint(Path('doc_3'), '127.0.0.1', 37003, Path('state_2'), alias), 'd':endpoint(4, other)}
        with DocumentQueue(endpoints, MODEL, lambda: (2, 200, 0.1)) as queue:
            a = submit(queue, 'a')
            self.assertTrue(slow.started.wait(1))
            b = submit(queue, 'b')
            c = submit(queue, 'c', interactive=True)
            d = submit(queue, 'd', interactive=True)
            d.future.result(1)
            self.assertFalse(alias.started.is_set())
            slow.release.set()
            for request in (a, b, c):
                request.future.result(1)
            self.assertLessEqual(a.end_ns, b.start_ns)
            self.assertLessEqual(b.end_ns, c.start_ns)
            self.assertEqual(len(alias.queries), 2)

    def test_expiry_and_cancel_do_not_release_busy_owner_or_retry(self):
        host = Host(True)
        with DocumentQueue({'a': endpoint(0, host)}, MODEL, self.fail) as queue:
            late = queue.submit('a', QUERY, deadline_ns=deadline(0.25))
            self.assertTrue(host.started.wait(1))
            waiting = queue.submit('a', QUERY, deadline_ns=deadline(0.05))
            cancelled = submit(queue, 'a')
            self.assertTrue(cancelled.future.cancel())
            next_read = submit(queue, 'a')
            with self.assertRaisesRegex(TimeoutError, 'queue deadline'):
                waiting.future.result(1)
            with self.assertRaisesRegex(TimeoutError, 'receipt deadline'):
                late.future.result(1)
            self.assertFalse(next_read.future.running())
            self.assertEqual(len(host.queries), 1)
            host.release.set()
            next_read.future.result(1)
            self.assertEqual(next_read.phase, 'first')
            self.assertEqual(len(host.queries), 2)
            self.assertLessEqual(late.end_ns, next_read.start_ns)

    def test_edit_and_failure_discard_only_their_own_outcome(self):
        host = Host(True)
        with DocumentQueue({'a':endpoint(0, host)}, MODEL, self.fail) as queue:
            old = submit(queue, 'a')
            self.assertTrue(host.started.wait(1))
            queue.invalidate('a')
            with self.assertRaises(SupersededRead):
                old.future.result(1)
            host.revision = 'v2'
            host.release.set()
            first = submit(queue, 'a')
            first.future.result(1)
            self.assertEqual((first.phase, first.source), ('first','query_kind'))
            host.error = ValueError('read failed')
            with self.assertRaisesRegex(ValueError, 'read failed'):
                submit(queue, 'a').future.result(1)
            host.error = None
            host.revision = 'v3'
            changed = submit(queue, 'a')
            changed.future.result(1)
            self.assertEqual(len(host.queries), 4)

    def test_resource_veto_and_fallback_do_not_block_serial_progress(self):
        for sample in ((1,1000,0), (2,0,0), (2,1000,0.99), (2,1000,None), OSError('load data')):
            with self.subTest(sample=sample):
                checked = Event()
                def poll():
                    checked.set()
                    if isinstance(sample, Exception):
                        raise sample
                    return sample
                a, b = Host(True), Host()
                with DocumentQueue({'a':endpoint(0,a),'b':endpoint(1,b)}, MODEL, poll) as queue:
                    first = submit(queue, 'a')
                    self.assertTrue(a.started.wait(1))
                    second = submit(queue, 'b', interactive=True)
                    self.assertTrue(checked.wait(1))
                    self.assertFalse(b.started.is_set())
                    a.release.set()
                    first.future.result(1)
                    second.future.result(1)

    def test_priority_aging_and_immutable_queued_query(self):
        for aging, order in ((5000, ['c','b']), (0, ['b','c'])):
            with self.subTest(aging=aging):
                a, b, c = Host(True), Host(), Host()
                model = dict(MODEL, aging_ms=aging)
                with DocumentQueue({'a':endpoint(0,a),'b':endpoint(1,b),'c':endpoint(2,c)},
                                   model, lambda:(2,200,0), mode='shadow') as queue:
                    first = submit(queue, 'a')
                    self.assertTrue(a.started.wait(1))
                    mutable = dict(QUERY, objects=[{'id':'original'}])
                    expected = copy.deepcopy(mutable)
                    background = queue.submit('b',mutable,deadline_ns=deadline())
                    mutable['objects'][0]['id'] = 'changed'
                    interactive = submit(queue,'c',interactive=True)
                    a.release.set()
                    for r in (first, background, interactive):
                        r.future.result(1)
                    self.assertEqual(b.queries, [expected])
                    self.assertEqual([r.endpoint for r in sorted([background,interactive],key=lambda r:r.start_ns)], order)

    def test_solo_skips_resource_probe_and_close_drains(self):
        host = Host()
        with DocumentQueue({'a':endpoint(0, host)}, MODEL, self.fail) as queue:
            requests = [submit(queue, 'a') for _ in range(3)]
        for request in requests:
            request.future.result(0)
            self.assertFalse(request.decisions)
        self.assertEqual([r.phase for r in requests], ['first','repeat','repeat'])
        self.assertEqual(requests[-1].source, 'document')
        with self.assertRaisesRegex(RuntimeError, 'closed'):
            submit(queue, 'a')

    def test_saturated_exception_requires_history_and_allows_only_one_peer(self):
        a, b = Host(), Host()
        checked = Event()
        def pressure():
            checked.set()
            return 2, 200, 1.0
        model = dict(MODEL, min_repeats=2, max_age_s=30)
        with DocumentQueue({'a':endpoint(0,a),'b':endpoint(1,b)}, model, pressure, mode='confirmed') as queue:
            for key in ('a','b'):
                for _ in range(3):
                    submit(queue,key).future.result(1)
            a.started.clear()
            a.release.clear()
            lead = submit(queue,'a')
            self.assertTrue(a.started.wait(1))
            one = submit(queue,'b',interactive=True)
            one.future.result(1)
            self.assertTrue(one.decisions['confirmed_hot_overlap']['allow'])
            checked.clear()
            second = submit(queue,'b',interactive=True)
            self.assertTrue(checked.wait(1))
            self.assertFalse(second.future.running())
            a.release.set()
            lead.future.result(1)
            second.future.result(1)
            self.assertIn('cpu_busy', second.decisions)

            queue.invalidate('b')
            a.started.clear()
            a.release.clear()
            lead = submit(queue,'a')
            self.assertTrue(a.started.wait(1))
            checked.clear()
            after_edit = submit(queue, 'b', interactive=True)
            self.assertTrue(checked.wait(1))
            self.assertFalse(after_edit.future.running())
            a.release.set()
            lead.future.result(1)
            after_edit.future.result(1)
            self.assertFalse(after_edit.confirmed)

    def test_old_repeat_evidence_expires(self):
        host = Host()
        with DocumentQueue({'a':endpoint(0,host)}, dict(MODEL,min_repeats=2,max_age_s=0),
                           self.fail, mode='confirmed') as queue:
            reads = [submit(queue,'a') for _ in range(5)]
        self.assertTrue(all(not r.confirmed for r in reads))


if __name__ == '__main__':
    unittest.main()
