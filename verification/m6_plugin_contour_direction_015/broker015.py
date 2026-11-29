"""Use one 014 read-only broker and expose one of the two direction formats."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
RECHECK = HERE.parent / "m6_plugin_local_recheck_014"
sys.path.insert(0, str(HERE))
from direction import express

spec = spec_from_file_location("local_recheck_broker_014", RECHECK / "broker014.py")
baseline = module_from_spec(spec)
spec.loader.exec_module(baseline)
OLD = baseline.OLD
OLD.BACKEND = HERE / "native015.py"


class DirectionBroker(baseline.RecheckBroker):
    def __init__(self, config):
        self.variant = config["variant"]
        if (config.get("mode"), config.get("arm")) != ("read_only", "B") or self.variant not in ("A", "B"):
            raise ValueError("fixed_015_plugin_read_only_configuration_required")
        baseline.prior.EvidenceBroker.__init__(self, config)
        self.initial_frame = self.initial_stamp = self.initial_version = self.normal_trace = self.post = None
        self.measured_direction = None

    def native(self, label, **parameters):
        job, body = super().native(label, **parameters)
        recorded = job / "DIRECTION.json"
        if label == "contour" and recorded.is_file():
            self.measured_direction = OLD.read(recorded)["measurement"]
        return job, body

    def call(self, name, args):
        body, images = super().call(name, args)
        if self.variant == "B" and name == baseline.prior.CONTOUR:
            started = perf_counter_ns()
            body = express(body, self.measured_direction)
            OLD.save(self.call_path / "DIRECTION_FORMAT.json", {"format_ns": perf_counter_ns() - started})
        return body, images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    config = OLD.read(parser.parse_args().config)
    if config.get("profile", "isolated") != "isolated":
        raise ValueError("fixed_connection_scope_required")
    scope = Path(config["root"]).resolve(strict=True)
    instance = scope / "instances" / str(os.getpid())
    instance.mkdir(parents=True, exist_ok=False)
    OLD.save(instance / "INSTANCE.json", {"pid": os.getpid(), "custody": scope.name,
                                         "started_ns": perf_counter_ns()})
    engine = DirectionBroker({**config, "root": str(instance)})
    baseline.prior.serve(engine, instance, "isolated", OLD.pack, OLD.save, scope)


if __name__ == "__main__":
    main()
