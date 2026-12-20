"""One real Core at a time. Measure a fixed, unplayed round at 250 ms intervals."""

import json
import resource
import socket
import statistics
import sys
import time
from threading import Thread

from game.adapter.hospital import Hospital, board
from game.core.engine import Engine
from game.core.scenario import S


def size(data):
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())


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
                traffic += size(data) + size(packet)
                if "logs" in packet and hasattr(game, "wire"):
                    packet = game.wire(False, False)
                traffic += size(packet) * (25 / 4 - 1)
            print(
                limit,
                "patients",
                patients,
                "queue",
                queue,
                "calls",
                len(latency),
                "p50/p95 ms",
                round(statistics.median(latency), 2),
                round(statistics.quantiles(latency, n=20)[18], 2),
                "estimated KiB/s",
                round(traffic / (limit - previous) / 1024),
                "python CPU s",
                round(time.process_time() - start, 2),
                flush=True,
            )
        print({k: v for k, v in game.director.stats.items() if k not in ("timeline", "summoned")})
    finally:
        h.close()
    for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN):
        r = resource.getrusage(who)
        print(
            "self" if who == resource.RUSAGE_SELF else "children",
            "CPU s",
            round(r.ru_utime + r.ru_stime, 2),
            "peak KiB",
            r.ru_maxrss,
        )


def render(power=None, *, touch=False):
    """Sample actual WebSocket text and frame intervals without modifying the launcher."""
    import uvicorn
    from playwright.sync_api import sync_playwright

    from game.app import app, manager, Session

    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        client = pw.chromium.launch()
        try:
            # Start before the thread. The clock is real throughout the measurement.
            session = Session()
            manager.factory = lambda: session
            session.start("exam", seed=43, **({"power": power} if power else {}))
            session.game.advance(90)
            session.last = time.monotonic()
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            thread = Thread(target=server.run, kwargs={"sockets": [sock]})
            thread.start()
            viewport = {"width": 844, "height": 390} if touch else {"width": 1366, "height": 768}
            page = client.new_page(viewport=viewport, is_mobile=touch, has_touch=touch)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.add_init_script("""window.framesSeen = []; window.delays = [];
            class Observed extends WebSocket {
              constructor(...args) {
                super(...args);
                window.connection = this;
                this.addEventListener('message',e=>{
                  const g=JSON.parse(e.data);
                  if(g.id) window.gid=g.id;
                  if(window.sent && g.aim?.[0]===window.probe) {
                    delays.push(performance.now()-sent);
                    window.sent=0;
                  }
                  window.framesSeen.push([performance.now(),new TextEncoder().encode(e.data).length]);
                });
              }
            }
            window.WebSocket=Observed;""")
            page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}")
            page.locator("#floor .grim-reaper").first.wait_for(state="visible")
            page.wait_for_timeout(1000)
            result = page.evaluate("""()=>new Promise(resolve=>{
              let last=performance.now(),start=last,count=0;
              const deltas=[];
              window.probe=10;
              const poll=setInterval(()=>{
                if(window.sent) return;
                window.sent=performance.now();
                connection.send(JSON.stringify({id:gid,action:'aim',point:[++window.probe,40]}));
              },500);
              function sample(t) {
                if(t>last) deltas.push(t-last);
                last=t;
                if(t-start<6000) return requestAnimationFrame(sample);
                clearInterval(poll);
                delays.sort((a,b)=>a-b);
                const packets=framesSeen.filter(r=>r[0]>=start && r[0]<=t);
                const secs=(t-start)/1000;
                deltas.sort((a,b)=>a-b);
                resolve({fps:deltas.length/secs,p95:deltas[Math.floor(.95*deltas.length)],
                  aimMedianMs:delays[Math.floor(delays.length/2)], maxPacket:Math.max(...packets.map(r=>r[1])),
                  KiB:packets.reduce((sum,r)=>sum+r[1],0)/secs/1024,packets:packets.length/secs});
              }
              requestAnimationFrame(sample);
            })""")
            print(
                "Chromium 844x390 touch" if touch else "Chromium 1366x768",
                {k: round(v, 1) for k, v in result.items()},
                errors[:2],
            )
            if errors:
                raise RuntimeError(errors[0])
        finally:
            manager.factory = Session
            client.close()
            if "thread" in locals():
                server.should_exit = True
                thread.join(10)
            else:
                session.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--render"]:
        render(*[arg for arg in sys.argv[2:] if arg != "--touch"], touch="--touch" in sys.argv)
    else:
        profile(*sys.argv[1:2], nurses=int(sys.argv[2]) if len(sys.argv) > 2 else None)
