"""Bounded single-player ownership and connection lifetime for one ASGI worker."""

import asyncio
import os
import re
import secrets
import time
from contextlib import suppress
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit

from itsdangerous import BadSignature, Signer


def limit(name, default):
    value = int(os.getenv("GAME_" + name, default))
    if value < 1:
        raise ValueError(name + " must be positive")
    return value


MAX_SESSIONS = limit("MAX_SESSIONS", 2)
IDLE = limit("IDLE_SECONDS", 300)
RECONNECT = limit("RECONNECT_SECONDS", 30)
MESSAGE_BYTES = limit("MESSAGE_BYTES", 2048)
MESSAGE_RATE = limit("MESSAGE_RATE", 120)
HTTP_RATE = limit("HTTP_RATE", 160)
# Connected menus cost no Core. Bound actual hospital processes separately.
MAX_ACTIVE = limit("MAX_ACTIVE", 1)
capacity = BoundedSemaphore(MAX_ACTIVE)


def public_origin(explicit, render_url):
    raw = explicit or render_url
    if not raw:
        return ""
    # Trust only a literal HTTPS authority, never a forwarded or request host.
    match = re.fullmatch(r"https://([a-zA-Z0-9.-]+)(?::([0-9]{1,5}))?/?", raw)
    if not match:
        raise ValueError("Expected a single public HTTPS origin")
    host, port = match.groups()
    host = host.lower()
    if len(host) > 253 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                              for label in host.split(".")):
        raise ValueError("Invalid public hostname")
    if not explicit and (not host.endswith(".onrender.com") or port):
        raise ValueError("Expected Render's HTTPS service URL")
    if port and not 1 <= int(port) <= 65535:
        raise ValueError("Invalid public port")
    return "https://" + host + (f":{int(port)}" if port and int(port) != 443 else "")


def server_port():
    port = int(os.getenv("PORT", "8765"))
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be in 1..65535")
    return port


PUBLIC = public_origin(os.getenv("GAME_PUBLIC_ORIGIN"), os.getenv("RENDER_EXTERNAL_URL"))
external = urlsplit(PUBLIC)
HOSTS = ["localhost", "127.0.0.1"] + ([external.hostname] if PUBLIC else [])
COOKIE = "reaper_player"
signer = Signer(secrets.token_bytes(32), salt="reaper-browser")


def owner(request):
    value = request.cookies.get(COOKIE, "")
    try:
        return signer.unsign(value).decode("ascii") if value else None
    except (BadSignature, UnicodeError):
        return None


def issue(request, response):
    if not owner(request):
        value = signer.sign(secrets.token_urlsafe(32)).decode("ascii")
        response.set_cookie(COOKIE, value, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https" or
                            (bool(PUBLIC) and request.headers.get("host") == external.netloc))
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )
    return response


def same_origin(ws):
    host = ws.headers.get("host")
    origin = ws.headers.get("origin")
    if not host or not origin:
        return False
    if PUBLIC and host == external.netloc:
        return origin == PUBLIC
    return host.split(":")[0] in ("localhost", "127.0.0.1") and origin in (
        "http://" + host, "https://" + host
    )


class Bucket:
    def __init__(self, rate, capacity=None):
        self.rate = rate
        self.capacity = self.left = capacity or rate
        self.last = time.monotonic()

    def take(self):
        now = time.monotonic()
        self.left = min(self.capacity, self.left + (now - self.last) * self.rate)
        self.last = now
        if self.left < 1:
            return False
        self.left -= 1
        return True


class Player:
    def __init__(self, game):
        self.game = game
        self.connected = asyncio.Lock()
        self.guard = Lock()
        self.messages = Bucket(MESSAGE_RATE)
        self.starts = Bucket(2, 5)
        self.activity = time.monotonic()

    def call(self, fn, *args):
        # Cancellation of an asyncio task cannot interrupt an in-flight TCP call.
        # Serialize shutdown and detach with that last worker operation too.
        with self.guard:
            return fn(*args)

    def detach(self):
        session = self.game
        session.client = None
        session.disconnected = time.monotonic()
        session.stop_replay()
        if session.game:
            session.game.held = session.game.stick_until = 0
            session.game.blink_aim = None
            session.game.path.clear()


class Manager:
    def __init__(self, factory):
        self.factory = factory
        self.players = {}

    async def attach(self, key, ws):
        deadline = time.monotonic() + 5
        while True:
            player = self.players.get(key)
            if not player:
                if len(self.players) >= MAX_SESSIONS:
                    await ws.accept()
                    await ws.close(code=4013, reason="busy")
                    return None
                player = self.players[key] = Player(self.factory())
            try:
                await asyncio.wait_for(player.connected.acquire(), timeout=deadline-time.monotonic())
            except asyncio.TimeoutError:
                await ws.close(code=1008)
                return None
            if self.players.get(key) is player:
                player.activity = time.monotonic()
                player.game.client = ws
                return player
            # The previous connection released a menu-only slot during handoff.
            player.connected.release()

    async def expire(self, key, player):
        if self.players.get(key) is player:
            del self.players[key]
            await asyncio.to_thread(player.call, player.game.close)

    async def reap(self):
        while True:
            await asyncio.sleep(.5)
            for key, player in list(self.players.items()):
                if player.connected.locked():
                    continue
                session = player.game
                if not session.game or time.monotonic() - session.disconnected >= RECONNECT:
                    await self.expire(key, player)

    async def shutdown(self, task):
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        for key, player in list(self.players.items()):
            await self.expire(key, player)
