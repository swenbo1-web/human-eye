"""Use the existing ordinary relay with 077's fixed scope and execution limit."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_same_side_surface_transfer_076" / "consumer"))
import relay076 as earlier


CAP = 18
TOOL, WRITE = earlier.TOOL, earlier.WRITE
READ = earlier.READ | {"reference_gallery", "compare_reference"}
inherited, counter, grant = earlier.inherited, earlier.counter, earlier.grant


def command(work, config, python):
    route = earlier.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def entry(config):
    with patch.object(counter, "CAP", CAP), patch.object(earlier, "READ", READ):
        return earlier.entry(config)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    raise SystemExit(entry(parser.parse_args().config))
