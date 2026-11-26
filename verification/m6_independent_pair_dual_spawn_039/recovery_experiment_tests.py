"""Isolated journal controls using synthetic receipts and no worker or ETW."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

from common import RAW, read, save
import recovery_experiment as experiment
from recovery_schedule import plan


class JournalControls(TestCase):
    output = RAW / "recovery/repair/experiment"

    def setUp(self):
        self.root = self.output / self._testMethodName
        self.root.mkdir(parents=True, exist_ok=False)
        self.pre = self.root / "preflight/PREFLIGHT.json"
        self.context = self.root / "source/EXECUTION_CONTEXT.json"
        save(self.context, {"synthetic_control": True})
        self.specs = plan()["initial_screen"]
        self.commands = []
        self.executions = []
        self.start_error = self.stop_error = self.execution_error = None
        self.fail_label = None
        self.traces = SimpleNamespace(request=self.request, parse=lambda label: label, close=self.close)
        for target in (
            patch.multiple(experiment, RECOVERY=self.root, SLOTS=self.root / "slots",
                           PRE=self.pre, CONTEXT=self.context, system_context=lambda: {"qpc": 123},
                           bundle_for=lambda workload: ({"synthetic": workload}, {"call_count": 47}),
                           supervise=self.supervise, from_supervisor=lambda *args: {"synthetic": True},
                           tasks_ledger=self.tasks),
            patch.dict(sys.modules, {"recovery_trace_client": self.traces,
                                   "recovery_verify_trace": SimpleNamespace(verify=self.verify)}),
        ):
            target.start()
            self.addCleanup(target.stop)

    def label(self, index=0):
        return self.specs[index]["slot_id"].replace("/", "-")

    def journal(self, label, suffix=""):
        return self.root / "receipts" / (label + suffix + ".json")

    def request(self, action, label):
        self.commands.append((action, label))
        self.assertTrue(self.journal(label, "-attempt").is_file())
        if action == "stop" and self.journal(label, "-consumed").exists():
            self.assertTrue(self.journal(label, "-execution").is_file())
        failure = self.start_error if action == "start" else self.stop_error
        if failure is not None and label == self.fail_label:
            raise failure
        path = self.root / "fixture-trace" / label / (action + ".json")
        save(path, {"status": "trace_ready" if action == "start" else "trace_stopped", "synthetic": True})
        return path

    def close(self):
        self.commands.append(("exit", None))
        path = self.root / "fixture-trace/CLIENT_EXIT.json"
        save(path, {"status": "close_unverified", "synthetic": True})
        return path

    def supervise(self, folder, plan_path, arm, unused, trace_sha):
        self.executions.append(arm)
        self.assertTrue(self.journal(folder.name, "-consumed").is_file())
        self.assertEqual(trace_sha, read(plan_path)["trace_start"]["sha256"])
        save(folder / "EVENTS.jsonl", {"owner": "synthetic", "arm": arm})
        if self.execution_error is not None:
            raise self.execution_error
        return {"T_ns": 123, "samples": [{"group_working_bytes": 456, "group_private_bytes": 789}]}

    def tasks(self, folder, arm):
        path = folder / "TASKS.json"
        save(path, {"arm": arm, "synthetic": True})
        return path, [None] * 47

    def verify(self, parsed, marks, path):
        # This stub exercises the accepted shape. No scheduling data is collected.
        return save(path, {"status": "pass", "qualified_real_dual_core": True,
                           "evidence_kind": "actual_raw_ETW_QPC", "different_core_overlap_ns": 1,
                           "synthetic_control": True})

    def science(self):
        if not self.pre.exists():
            save(self.pre, {"status": "pass", "synthetic": True})
        return read(experiment.science()["path"])

    def identity(self, index=0):
        from common import pin
        return {"slot": self.specs[index], "contract": pin(self.context), "purpose": "screening",
                "qualified_trace_preflight": pin(self.pre)}

    def test_start_failure_seals_unconsumed_and_does_not_retry(self):
        self.fail_label = self.label()
        self.start_error = TimeoutError("trace start delivery ambiguous")
        decision = self.science()
        got = read(decision["controller_slot"]["path"])
        self.assertFalse(got["consumed"])
        self.assertIs(got["execution_started"], False)
        self.assertIn("trace start delivery ambiguous", got["trace_start_error"])
        self.assertEqual(read(decision["trace_cleanup"]["path"])["status"], "close_unverified")
        self.assertEqual(decision["consumed_receipts"], 0)
        self.assertEqual(self.science(), decision)
        self.assertEqual(self.commands, [("start", self.label()), ("exit", None)])
        self.assertEqual(self.executions, [])

    def test_stop_failure_preserves_execution_and_never_replaces_slot(self):
        self.fail_label = self.label()
        self.stop_error = TimeoutError("flush did not return")
        decision = self.science()
        got = read(decision["controller_slot"]["path"])
        self.assertTrue(got["valid"])
        self.assertTrue(got["consumed"])
        self.assertTrue(got["execution_started"])
        self.assertEqual(got["T_ns"], 123)
        self.assertEqual(read(got["supervisor"]["path"])["T_ns"], 123)
        self.assertEqual(read(got["execution"]["path"])["data"]["merged"], {"synthetic": True})
        self.assertIn("flush did not return", got["trace_stop_error"])
        self.assertEqual(decision["consumed_receipts"], 1)
        self.assertIsNone(decision["next_slot"])
        self.assertEqual(self.science(), decision)
        self.assertEqual(self.executions, ["A"])
        self.assertEqual(self.commands, [("start", self.label()), ("stop", self.label()), ("exit", None)])

    def test_execution_and_stop_failures_are_both_persisted(self):
        self.fail_label = self.label()
        self.stop_error = OSError("stop rejected")
        self.execution_error = RuntimeError("supervisor transport error")
        decision = self.science()
        got = read(decision["controller_slot"]["path"])
        self.assertTrue(got["consumed"])
        self.assertFalse(got["valid"])
        self.assertIn("supervisor transport error", got["code_error"])
        self.assertIn("stop rejected", got["trace_stop_error"])
        self.assertTrue(got["raw_execution_events"])
        self.assertEqual(decision["scheduler_before_controller_stop"]["stop_kind"], "hard")

    def test_attempt_without_fence_never_reissues_trace_start(self):
        save(self.pre, {"status": "pass", "synthetic": True})
        experiment.persist(self.journal(self.label(), "-attempt"), self.identity())
        decision = self.science()
        got = read(decision["controller_slot"]["path"])
        self.assertFalse(got["consumed"])
        self.assertIs(got["execution_started"], False)
        self.assertEqual(self.commands, [("exit", None)])
        self.assertEqual(self.executions, [])

    def test_interrupted_consumed_slot_holds_without_receipt_repair_run(self):
        save(self.pre, {"status": "pass", "synthetic": True})
        experiment.persist(self.journal(self.label(), "-attempt"), self.identity())
        experiment.persist(self.journal(self.label(), "-consumed"), self.identity())
        partial = self.journal(self.label()).with_suffix(".json.pending")
        partial.write_bytes(b'{"partial":')
        decision = self.science()
        got = read(decision["controller_slot"]["path"])
        self.assertTrue(got["consumed"])
        self.assertIsNone(got["execution_started"])
        self.assertEqual(decision["consumed_receipts"], 1)
        self.assertEqual(self.executions, [])
        self.assertEqual(partial.with_name(partial.name + ".retained-000").read_bytes(), b'{"partial":')

    def test_reload_sealed_prefix_before_running_next_untouched_slot(self):
        save(self.pre, {"status": "pass", "synthetic": True})
        first = experiment.slot_run(self.specs[0], "screening", self.pre)
        self.fail_label = self.label(1)
        self.start_error = OSError("second slot start failed")
        decision = self.science()
        self.assertEqual(decision["observed_slot_ids"], [self.specs[0]["slot_id"]])
        self.assertEqual(decision["consumed_receipts"], 1)
        self.assertEqual(read(first["path"])["trace_status"], "pass")
        self.assertEqual(read(decision["controller_slot"]["path"])["slot_id"], self.specs[1]["slot_id"])
        self.assertEqual(self.executions, ["A"])
        self.assertEqual(self.commands, [("start", self.label()), ("stop", self.label()),
                                         ("start", self.label(1)), ("exit", None)])

    def test_preflight_start_failure_seals_failed_preflight(self):
        self.fail_label = "trace-preflight-S2"
        self.start_error = OSError("collector unavailable")
        receipt = experiment.preflight()
        self.assertEqual(experiment.preflight(), receipt)
        result = read(receipt["path"])
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["formal_slots_consumed"], 0)
        self.assertIs(read(result["observed"]["path"])["execution_started"], False)
        self.assertEqual(self.executions, [])

    def test_interrupted_after_execution_receipt_keeps_valid_work(self):
        save(self.pre, {"status": "pass", "synthetic": True})
        self.fail_label = self.label()
        self.stop_error = KeyboardInterrupt("simulated controller interruption")
        # Command wrapper handles ordinary transport exceptions. This case drops
        # the controller after execution was sealed, without a terminal receipt.
        with self.assertRaises(KeyboardInterrupt):
            experiment.slot_run(self.specs[0], "screening", self.pre)
        self.assertFalse(self.journal(self.label()).exists())
        decision = self.science()
        got = read(decision["controller_slot"]["path"])
        self.assertTrue(got["valid"])
        self.assertEqual(got["T_ns"], 123)
        self.assertTrue(got["consumed"])
        self.assertEqual(self.executions, ["A"])
        self.assertEqual(self.commands, [("start", self.label()), ("stop", self.label()), ("exit", None)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    JournalControls.output = args.output.resolve()
    assert JournalControls.output.is_relative_to((RAW / "recovery/repair").resolve())
    JournalControls.output.mkdir(parents=True, exist_ok=False)
    main(argv=[sys.argv[0]], verbosity=2)
