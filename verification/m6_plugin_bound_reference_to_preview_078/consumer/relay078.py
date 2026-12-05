"""Use the ordinary relay and the same 18-execution limit for the two questions."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_model_guided_reference_077" / "consumer"))
import relay077 as prior


CAP = prior.CAP
TOOL, WRITE, READ = prior.TOOL, prior.WRITE, prior.READ
inherited, counter, grant = prior.inherited, prior.counter, prior.grant
SECOND_QUESTION_OPERATIONS = frozenset({"preview", "commit", "revert"})


def command(work, config, python):
    route = prior.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def prepare_questions(ledger):
    with counter.connect(ledger) as db, counter._transaction(db):
        db.execute("CREATE TABLE IF NOT EXISTS question078 (id INTEGER PRIMARY KEY, posted_ns INTEGER)")
        counter.require(db.execute("INSERT OR IGNORE INTO question078(id) VALUES (1)").rowcount == 1,
                        "Question admission is already armed")


def allow_second_question(ledger, posted_ns):
    with counter.connect(ledger) as db, counter._transaction(db):
        changed = db.execute("UPDATE question078 SET posted_ns=? WHERE id=1 AND posted_ns IS NULL",
                             (posted_ns,)).rowcount
        counter.require(changed == 1, "The second question was not armed exactly at its first submission")


def entry(config):
    spec = json.loads(config.read_bytes())
    operations = set(spec.pop("read_only_operations"))
    counter.require(operations and operations <= READ | WRITE, "Experiment operation is outside the pinned scope")

    def pass_request(db, namespace, frame, raw):
        if db.execute("SELECT phase FROM phase063").fetchone()[0] != "formal":
            return inherited.request(db, namespace, frame, raw)
        # The real plugin holds the draft count and protects unsuccessful
        # attempts. The relay only controls permission and real call budget.
        params = frame["params"]
        allowed = prior.earlier.permitted(params, operations)
        op = params.get("arguments", {}).get("op") if params.get("name") == TOOL else None
        if allowed and op in SECOND_QUESTION_OPERATIONS:
            state = db.execute("SELECT posted_ns FROM question078 WHERE id=1").fetchone()
            allowed = state is not None and state[0] is not None
        return counter.admit(db, namespace, frame, raw, allowed=allowed)

    with patch.object(counter, "CAP", CAP), patch.object(inherited.old.ordinary, "admit", pass_request), \
         patch.object(inherited.old.ordinary, "denials", inherited.denials):
        return inherited.old.ordinary.relay(spec)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    raise SystemExit(entry(cli.parse_args().config))
