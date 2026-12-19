"""Exercise public boundaries on a loopback-only instance with short timeouts."""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from game.adapter.hospital import ROOT


class SessionLimits(unittest.TestCase):
    def test_ownership_limits_and_process_cleanup(self):
        server = subprocess.Popen(
            [sys.executable, "-m", "game.app"], cwd=ROOT.parent, text=True,
            stdout=subprocess.PIPE, env=dict(os.environ, GAME_IDLE_SECONDS="3",
                GAME_RECONNECT_SECONDS="1", GAME_MESSAGE_RATE="8", GAME_MESSAGE_BYTES="512"),
        )
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait, 10)
        self.addCleanup(server.terminate)
        url = server.stdout.readline().split("http://")[1].split()[0]
        origin = "http://" + url
        with urlopen(origin) as res:
            cookie = res.headers["Set-Cookie"]
            self.assertIn("HttpOnly", cookie)
            self.assertIn("samesite=strict", cookie.lower())
            cookie = cookie.split(";")[0]
        with urlopen(origin + "/healthz") as res:
            self.assertEqual(json.load(res), {"status":"ok"})
        for path in ("/docs", "/openapi.json", "/eos/app.py", "/ui/../app.py"):
            with self.assertRaises(HTTPError) as error:
                urlopen(origin + path)
            self.assertEqual(error.exception.code, 404)

        def browser(value=cookie, source=origin):
            return connect("ws://" + url + "/play", origin=source, proxy=None,
                           additional_headers={"Cookie": value}, close_timeout=2)

        def closed(ws, code):
            with self.assertRaises(ConnectionClosed) as error:
                while True:
                    ws.recv(timeout=6)
            self.assertEqual(error.exception.rcvd.code, code)

        with self.assertRaises(InvalidStatus):
            browser(source="https://example.invalid")
        with browser(cookie + "invalid") as ws:
            closed(ws, 4001)
        with browser() as ws:
            ws.send(" " * 513)
            closed(ws, 1009)
        with browser() as ws:
            for _ in range(12):
                try:
                    ws.send('{"action":"blur"}')
                except ConnectionClosed:
                    break
            closed(ws, 4009)
        with browser() as ws:
            ws.send('{"action":"start","mode":"exam"}')
            while json.loads(ws.recv(timeout=6)).get("mode") != "exam":
                pass
            processes = []
            if sys.platform.startswith("linux"):
                for path in Path(f"/proc/{server.pid}/task").glob("*/children"):
                    for pid in path.read_text().split():
                        processes.append(Path("/proc", pid))
                self.assertEqual(len(processes), 1)
            closed(ws, 4008)
        deadline = time.monotonic() + 5
        while any(p.exists() for p in processes) and time.monotonic() < deadline:
            time.sleep(.1)
        self.assertFalse(any(p.exists() for p in processes))
