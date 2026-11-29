"""Repeat the same no-turn real client checks with the final A/B launcher."""
from pathlib import Path
import sys

import preflight


if __name__ == "__main__":
    preflight.BROKER = Path(__file__).resolve().with_name("broker_route.py")
    sys.argv[1:] = ["--generation", "preflight_006", "--profile", "isolated"]
    preflight.main()
