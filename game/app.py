"""Local PC launcher. Run from the repository with python -m game.app."""

import asyncio
import json
import logging
import secrets
import socket
import sys
import time
from contextlib import asynccontextmanager, suppress
from game import sessions

import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from game.adapter.hospital import ROOT, Hospital, Rejected, board, build
from game.core.engine import DIALOGUE, B, Engine
from game.core.scenario import STORY, S

WEB = ROOT.parent / "web"
logger = logging.getLogger(__name__)


class Session:
    def __init__(self):
        self.hospital = self.game = self.client = None
        self.replay = self.comparison = None
        self.replay_batch = 2
        self.has_slot = False
        self.error = ""
        self.id = ""
        self.last = self.disconnected = time.monotonic()

    def release_slot(self):
        if self.has_slot:
            self.has_slot = False
            sessions.capacity.release()

    def stop_replay(self):
        if self.replay:
            self.replay.director.h.close()
            self.replay = None

    def compare(self):
        # Called only after the exam process has exited. Keep the frozen report
        # and board independent from the replay, including on Core failure.
        if self.comparison is not None or not self.client:
            return
        try:
            if not self.replay:
                control = Hospital()
                try:
                    self.replay = Engine("exam", self.game.seed, control, power=None)
                except Exception:
                    control.close()
                    raise
            self.replay.advance(self.replay.t + self.replay_batch)
            if self.replay.ended:
                self.comparison = self.replay.director.stats.copy()
                self.stop_replay()
                self.release_slot()
        except (OSError, ValueError, RuntimeError, Rejected):
            logger.exception("Comparison unavailable")
            self.stop_replay()
            self.comparison = {"unavailable": True}
            self.release_slot()

    def close(self, *, keep_slot=False):
        self.stop_replay()
        self.comparison = None
        if self.hospital:
            self.hospital.close()
        self.hospital = self.game = None
        self.id = ""
        if not keep_slot:
            self.release_slot()

    def start(self, mode, chapter=0, seed=None, power="disturb"):
        if mode not in ("exam", "practice", "tutorial", "story", "lab"):
            return
        if mode == "story" and (type(chapter) != int or not 1 <= chapter <= len(STORY)):
            return
        if not isinstance(power, str) or not B["powers"].get(power, {}).get("enabled"):
            return
        if seed is None:
            seed = secrets.randbelow(2147483647) + 1
        if type(seed) != int or not 1 <= seed <= 2147483647:
            return
        needs_core = mode in ("exam", "story", "lab")
        self.close(keep_slot=needs_core)
        self.error = ""
        if needs_core:
            if not self.has_slot and not sessions.capacity.acquire(blocking=False):
                self.error = "醫院目前忙碌，已有玩家進行模擬。可先使用假人訓練，稍後再試。"
                return
            self.has_slot = True
        try:
            if needs_core:
                self.hospital = Hospital()
            self.game = Engine(mode, seed, self.hospital, chapter if mode == "story" else 0, power)
        except Exception:
            self.close()
            raise
        logger.info("Started %s seed=%d", mode, seed)
        self.id = secrets.token_hex(12)
        self.last = time.monotonic()

    def tick(self):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        g = self.game
        if not g:
            return
        if g.ended:
            if g.mode == "exam" and self.hospital:
                self.compare()
            return
        if g.brief and not g.brief.ready:
            # Bound each batch. Engine.advance still observes every Core tick.
            if g.brief.skipping:
                dt = 2
            elif g.brief.mode == "fast_forward":
                dt = min(dt * 3, 1)
        g.advance(g.t + dt)
        if self.hospital and g.mode == "practice":
            # The lab transitions back to local dummies at the time limit.
            self.hospital.close()
            self.hospital = None
            self.release_slot()
        if g.ended and self.hospital:
            self.hospital.close()

    def handle(self, m):
        self.tick()
        if not isinstance(m, dict):
            return
        action = m.get("action")
        if not isinstance(action, str):
            return
        if "id" in m and m["id"] != self.id:
            return
        if action == "start":
            self.start(m.get("mode"), m.get("chapter"), power=m.get("power", "disturb"))
            return
        if action == "menu":
            self.error = ""
            self.close()
            return
        g = self.game
        if not g or g.ended or m.get("id") != self.id:
            return
        if g.brief and not g.paused and action == "next":
            g.brief.next()
        elif g.brief and not g.paused and action in ("prev", "replay"):
            seek = max(0, g.brief.index - int(action == "prev"))
            self.start("story", g.chapter)
            if self.game:
                self.game.brief.seek = seek
        elif action == "pause":
            g.paused = m.get("value") is True
            g.path.clear()
            g.held = g.stick_until = 0
            g.blink_aim = None
        elif action == "blur":
            g.held = g.stick_until = 0
            g.blink_aim = None
            g.path.clear()
        elif (
            action == "speed"
            and g.chapter
            and type(m.get("value")) == int
            and m["value"] in (1, 2, 4)
        ):
            self.hospital.present("speed", m["value"])
            g.director.version += 1
        elif isinstance(m.get("point"), (list, str, type(None))):
            g.input(action, m.get("point"), m.get("value"))

    def safe(self, fn, *args):
        try:
            fn(*args)
        except (OSError, ValueError, RuntimeError, Rejected):
            logger.exception("Session stopped")
            self.close()
            self.error = "醫院連線中斷，請重新開始。"


manager = sessions.Manager(Session)
traffic = sessions.Bucket(sessions.HTTP_RATE)
handshakes = sessions.Bucket(15, 30)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(manager.reap())
    try:
        yield
    finally:
        await manager.shutdown(task)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=sessions.HOSTS)
app.mount("/ui", StaticFiles(directory=ROOT / "frontend"))


@app.middleware("http")
async def limit_requests(request, call_next):
    if request.url.path != "/healthz" and not traffic.take():
        return HTMLResponse("伺服器忙碌，請稍後再試。", 429)
    return await call_next(request)


@app.get("/healthz")
async def health():
    return {"status": "ok"}


@app.get("/")
def index(request: Request):
    # Reuse the original floor DOM and its JS renderer without editing the dashboard.
    html = (WEB / "dashboard.html").read_text(encoding="utf8")
    floor = html[html.index('<div id="floor"') : html.index('<output id="simulation-hud"')].rstrip()
    floor = floor.rsplit("</div>", 1)[0]
    return sessions.issue(request, HTMLResponse(
        (ROOT / "frontend/index.html").read_text(encoding="utf8").replace("<!--FLOOR-->", floor)
    ))


@app.get("/art/poster")
def poster():
    return FileResponse(
        ROOT / "assets/references/game_concept_art.png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/eos/{file}")
def asset(file: str):
    if file in ("floor.js", "shared.js", "dashboard.css", "style.css"):
        return FileResponse(WEB / file)
    return HTMLResponse("", 404)


class Stream:
    """Build a coherent wire snapshot in the same worker that advances this session."""
    def __init__(self, session):
        self.session = session
        self.version = self.log_version = self.finished = None
        self.sent_comparison = False
        self.menu = False

    def frame(self, commands, shared):
        s = self.session
        # Reduce background demand when another browser owns a slot.
        s.replay_batch = .5 if shared else 2
        if commands:
            for message in commands:
                s.safe(s.handle, message)
        else:
            s.safe(s.tick)
        g = s.game
        if not g:
            if self.menu and not commands:
                return None, .25
            self.menu = True
            data = {"mode": "menu", "error": s.error}
            interval = .15
        elif g.ended and self.finished == s.id:
            if s.comparison is None or self.sent_comparison:
                return None, .04 if s.comparison is None else .25
            self.sent_comparison = True
            data = {"id": s.id, "comparison": s.comparison}
            interval = .25
        else:
            self.menu = False
            log_key = (s.id, g.mode, g.logs[0][0] if g.logs else 0)
            changed = g.director and self.version != (s.id, g.director.version)
            if g.brief and g.brief.skipping and self.version and self.version[0] == s.id:
                changed = False
            data = g.wire(log_key != self.log_version, changed)
            self.log_version = log_key
            data["id"] = s.id
            if g.ended:
                self.finished = s.id
                self.sent_comparison = s.comparison is not None
                data["comparison"] = s.comparison
            if changed:
                self.version = (s.id, g.director.version)
                data["board"] = board(s.hospital.state)
            if g.paused or (g.brief and g.brief.ready):
                interval = .15
            elif g.chapter or g.swing or g.path or g.stick_until > g.t or g.held > g.t:
                interval = .04
            else:
                # NPC interpolation runs on the client between 250 ms Core ticks.
                # Input still wakes the loop immediately.
                interval = min(.125, .25 - g.t % .25)
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")), interval


@app.websocket("/play")
async def socket_game(ws: WebSocket):
    key = sessions.owner(ws)
    if not sessions.same_origin(ws) or not handshakes.take():
        await ws.close(code=1008)
        return
    if not key:
        await ws.accept()
        await ws.close(code=4001, reason="reload")
        return
    player = await manager.attach(key, ws)
    if not player:
        return
    try:
        await play(ws, player)
    except (WebSocketDisconnect, OSError, asyncio.TimeoutError):
        pass
    finally:
        try:
            await asyncio.to_thread(player.call, player.detach)
            if not player.game.game:
                await manager.expire(key, player)
        finally:
            player.connected.release()


async def play(ws, player):
    await ws.accept()
    await ws.send_json({"balance": B, "story": STORY, "scenarios": S, "dialogue": DIALOGUE})
    stream = Stream(player.game)
    pending = asyncio.create_task(ws.receive())
    messages = []
    deadline = 0
    try:
        while True:
            now = time.monotonic()
            if now - player.activity >= sessions.IDLE:
                await ws.close(code=4008, reason="idle")
                break
            if now >= deadline:
                text, interval = await asyncio.to_thread(player.call, stream.frame, messages, len(manager.players) > 1)
                messages.clear()
                # The peer can close while its Core is advancing in a worker.
                if pending.done() and pending.result()["type"] == "websocket.disconnect":
                    break
                if text:
                    try:
                        await asyncio.wait_for(ws.send_text(text), 5)
                    except RuntimeError as exc:
                        if "Unexpected ASGI message 'websocket.send'" not in str(exc):
                            raise
                        break
                deadline = max(now + interval, time.monotonic() + .005)
            done, _ = await asyncio.wait([pending], timeout=max(0, deadline - time.monotonic()))
            if not done:
                continue
            event = pending.result()
            if event["type"] == "websocket.disconnect":
                break
            raw = event.get("text")
            if not raw or len(raw.encode()) > sessions.MESSAGE_BYTES or not player.messages.take():
                await ws.close(code=4009, reason="input limit")
                break
            try:
                message = json.loads(raw)
            except (ValueError, RecursionError):
                message = None
            if not isinstance(message, dict) or not isinstance(message.get("action"), str):
                await ws.close(code=4009, reason="invalid message")
                break
            if message["action"] in ("start", "prev", "replay") and not player.starts.take():
                await ws.close(code=4009, reason="restart limit")
                break
            player.activity = time.monotonic()
            messages.append(message)
            deadline = min(deadline, player.activity + .012)
            pending = asyncio.create_task(ws.receive())
    finally:
        pending.cancel()
        with suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await pending



if __name__ == "__main__":
    build()
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        port = sessions.server_port()
        if sys.argv[1:] == ["--container"]:
            listener.bind(("0.0.0.0", port))
        else:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError:
                listener.bind(("127.0.0.1", 0))
        listener.listen()
        print(
            f"ER Command · http://127.0.0.1:{listener.getsockname()[1]}   Ctrl+C 離開",
            flush=True,
        )
        uvicorn.Server(uvicorn.Config(app, ws_max_size=sessions.MESSAGE_BYTES, ws_max_queue=16, access_log=False)).run(
            sockets=[listener]
        )
