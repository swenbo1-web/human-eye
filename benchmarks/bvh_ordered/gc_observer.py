"""Record GC intervals to a private file while the unmodified installed launcher serves stdio."""
import atexit
import gc
import json
from pathlib import Path
import runpy
import sys
import time


def main():
    output = Path(sys.argv[1])
    sys.argv = sys.argv[2:]
    started = [0,0,0]
    events = []

    def callback(phase, info):
        generation = info['generation']
        now = time.perf_counter_ns()
        if phase == 'start':
            started[generation] = now
        elif started[generation]:
            events.append((generation,started[generation],now))
            started[generation] = 0

    def finish():
        gc.callbacks.remove(callback)
        output.write_bytes(json.dumps(events).encode())

    gc.callbacks.append(callback)
    atexit.register(finish)
    runpy.run_path(sys.argv[0],run_name='__main__')


if __name__=='__main__':
    main()
