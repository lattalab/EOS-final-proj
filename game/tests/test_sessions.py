"""Exercise public boundaries on a loopback-only instance with short timeouts."""
import json
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from threading import BoundedSemaphore
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from game.adapter.hospital import ROOT


class SessionLimits(unittest.TestCase):
    def test_render_environment(self):
        from game import sessions
        host = "https://reaper-challenge-1.onrender.com"
        self.assertEqual(sessions.public_origin("", host + "/"), host)
        self.assertEqual(sessions.public_origin("https://game.example", host), "https://game.example")
        self.assertEqual(sessions.public_origin("", ""), "")
        for invalid in ("http://test.onrender.com", "https://*.onrender.com", host + ".example",
                        host + "/x", host + "?x", "https://user@test.onrender.com", host + ":1234"):
            with self.assertRaises(ValueError):
                sessions.public_origin("", invalid)
        with patch.dict(os.environ, PORT="10000"):
            self.assertEqual(sessions.server_port(), 10000)
        with patch.dict(os.environ, PORT="65536"):
            with self.assertRaises(ValueError):
                sessions.server_port()

    def test_single_active_hospital_and_release(self):
        from game import sessions
        from game.app import Session
        with patch.object(sessions, "capacity", BoundedSemaphore(1)):
            first, second = Session(), Session()
            try:
                with patch("game.app.Hospital", side_effect=RuntimeError("startup failed")):
                    with self.assertRaises(RuntimeError):
                        first.start("exam", seed=43)
                self.assertFalse(first.has_slot)
                first.start("exam", seed=43)
                hospital = first.hospital
                second.start("story", 1)
                self.assertIn("忙碌", second.error)
                self.assertIsNone(second.hospital)
                second.start("practice")
                self.assertEqual(second.game.mode, "practice")
                self.assertIsNone(hospital.process.poll())
                first.handle({"action":"menu"})
                self.assertIsNotNone(hospital.process.poll())
                second.start("story", 1)
                self.assertTrue(second.has_slot)
                # Replacing one Core must work even when the only slot is ours.
                second.start("story", 2)
                self.assertEqual(second.game.chapter, 2)
                second.close()
                self.assertFalse(second.has_slot)
            finally:
                first.close()
                second.close()

    def test_lab_timeout_releases_hospital_for_another_player(self):
        from game import sessions
        from game.app import Session
        with patch.object(sessions, "capacity", BoundedSemaphore(1)):
            first, second = Session(), Session()
            try:
                first.start("lab", seed=43)
                first.game.input("touch", value=True)
                process = first.hospital.process
                first.last -= 181
                first.tick()
                self.assertEqual(first.game.mode, "practice")
                self.assertTrue(first.game.touch)
                self.assertIsNone(first.hospital)
                self.assertIsNotNone(process.poll())
                second.start("story", 1)
                self.assertTrue(second.has_slot)
            finally:
                first.close()
                second.close()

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
