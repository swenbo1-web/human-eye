"""Audit the actual 070 stdio windows using the previous collector."""
from run070 import ROOT, put
from costs069 import costs


if __name__ == "__main__":
    slots = {path.parent.relative_to(ROOT).as_posix(): costs(path.parent)
             for path in sorted((ROOT / "ordinary").rglob("RESULT.json"))}
    put(ROOT / "COSTS.json", {"ordinary": slots, "units": "nanoseconds and bytes",
        "totals": "Each slot records the full owned GUI, ordinary client and exit window, including independent reopen if run."})
