"""Compare the two delivered originals with an analyst-supplied independent native reference."""
import argparse
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

from context_optics import rgb_metrics


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "child", "reference"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--top", type=int, required=True)
    p.add_argument("--left", type=int, required=True)
    p.add_argument("--width", type=int, default=200)
    p.add_argument("--height", type=int, default=200)
    args = p.parse_args()
    window = {key: getattr(args, key) for key in ("top", "left", "width", "height")}
    report = rgb_metrics(args.parent.read_bytes(), args.child.read_bytes(), window, args.reference.read_bytes())
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
