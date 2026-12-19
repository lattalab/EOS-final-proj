"""One real Core at a time. Measure a fixed, unplayed round at 250 ms intervals."""
import json
import resource
import statistics
import sys
import time

from game.adapter.hospital import Hospital, board
from game.core.engine import Engine
from game.core.scenario import S


def profile(power=None, nurses=None):
    if nurses:
        S["nurses"] = nurses
    h = Hospital()
    latency = []
    original = h.call

    def clocked(*args):
        start = time.perf_counter()
        result = original(*args)
        latency.append((time.perf_counter() - start) * 1000)
        return result

    h.call = clocked
    try:
        opts = {"power": power} if power else {}
        game = Engine("exam", 43, h, **opts)
        for limit in (20, 60, 150, 180):
            start, previous = time.process_time(), game.t
            patients = queue = traffic = 0
            latency.clear()
            for tick in range(int(game.t * 4) + 1, limit * 4 + 1):
                game.advance(tick / 4)
                data = board(h.state)
                patients = max(patients, len(data["patients"]))
                queue = max(queue, len(data["queue"]))
                packet = game.snapshot()
                size = lambda x: len(json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode())
                traffic += size(data) + size(packet)
                if "logs" in packet and hasattr(game, "wire"):
                    packet = game.wire(False, False)
                traffic += size(packet) * (25 / 4 - 1)
            print(limit, "patients", patients, "queue", queue, "calls", len(latency),
                  "p50/p95 ms", round(statistics.median(latency), 2),
                  round(statistics.quantiles(latency, n=20)[18], 2),
                  "estimated KiB/s", round(traffic / (limit - previous) / 1024),
                  "python CPU s", round(time.process_time() - start, 2), flush=True)
        print(game.director.stats)
    finally:
        h.close()
    for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN):
        r = resource.getrusage(who)
        print("self" if who == resource.RUSAGE_SELF else "children",
              "CPU s", round(r.ru_utime + r.ru_stime, 2), "peak KiB", r.ru_maxrss)


if __name__ == "__main__":
    profile(*sys.argv[1:2], nurses=int(sys.argv[2]) if len(sys.argv) > 2 else None)
