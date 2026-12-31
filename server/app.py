"""Web server: static pages, a small JSON API, and the terminal socket."""
import asyncio
import json
import logging
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from . import checker, config, course
from .lab import Lab, LabError
from .store import Store

log = logging.getLogger("lab")
LOCAL_NAMES = {"localhost", "127.0.0.1", "::1"}
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@web.middleware
async def guard(request, handler):
    """This page hands out a shell, so only accept requests from the page itself."""
    host = urlsplit(f"//{request.host}").hostname
    if host not in LOCAL_NAMES and not config.BEHIND_PROXY:
        raise web.HTTPForbidden(text="Open this app through localhost.")
    origin = request.headers.get("Origin")
    scheme = "https" if config.BEHIND_PROXY else "http"
    if origin and origin != f"{scheme}://{request.host}":
        raise web.HTTPForbidden(text="Cross-site request refused.")
    changes = request.method not in ("GET", "HEAD") or request.path.startswith("/ws/")
    if changes and not origin:
        raise web.HTTPForbidden(text="Missing Origin header.")
    try:
        response = await handler(request)
    except LabError as err:
        response = web.json_response({"error": str(err)}, status=503)
    if not response.prepared:
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
    return response


class App:
    def __init__(self, data_dir=config.DATA_DIR):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.levels = course.load()
        self.exercises = course.index(self.levels)
        self.lessons = {ls["id"] for lv in self.levels for ls in lv["lessons"]}
        self.store = Store(data_dir / "progress.db")
        self.lab = Lab()
        self.active = None  # exercise the machine is currently set up for
        self.work = asyncio.Lock()  # setup and checks never overlap

    def build(self):
        app = web.Application(middlewares=[guard], client_max_size=256 * 1024)
        app.add_routes([
            web.get("/", self.page), web.get("/api/course", self.course),
            web.get("/api/lab", self.lab_status), web.post("/api/lab/reset", self.lab_reset),
            web.post("/api/open", self.open), web.post("/api/check", self.check),
            web.post("/api/save", self.save), web.post("/api/reveal", self.reveal),
            web.post("/api/progress/clear", self.clear),
            web.get("/ws/term", self.term), web.static("/web", config.WEB_DIR),
        ])
        app.on_startup.append(self.start)
        return app

    async def start(self, _):
        self.booting = asyncio.create_task(self.boot())

    async def boot(self):
        try:
            await self.lab.ensure()
            log.info("practice machine ready")
        except LabError as err:
            log.error("practice machine: %s", err)

    async def body(self, request):
        try:
            data = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise web.HTTPBadRequest(text="Expected JSON.") from None
        if not isinstance(data, dict):
            raise web.HTTPBadRequest(text="Expected a JSON object.")
        return data

    def exercise(self, data):
        ex = self.exercises.get(data.get("id"))
        if not ex:
            raise web.HTTPNotFound(text="No such exercise.")
        return ex

    async def page(self, _):
        html = (config.WEB_DIR / "index.html").read_text()
        return web.Response(text=html.replace("{{APP_NAME}}", config.APP_NAME), content_type="text/html")

    async def course(self, _):
        return web.json_response({
            "name": config.APP_NAME, "tagline": config.TAGLINE,
            "levels": course.public(self.levels), "progress": self.store.snapshot(),
        })

    async def lab_status(self, _):
        return web.json_response({"status": self.lab.status, "detail": self.lab.detail})

    async def lab_reset(self, _):
        async with self.work:
            self.active = None
            await self.lab.reset()
        return web.json_response({"ok": True})

    async def open(self, request):
        data = await self.body(request)
        ex = self.exercise(data)
        self.store.set("position", ex["id"])
        async with self.work:
            await self.lab.ensure()
            if self.active != ex["id"] or data.get("restart"):
                await checker.prepare(self.lab, ex)
                self.active = ex["id"]
        return web.json_response({"ok": True})

    async def check(self, request):
        data = await self.body(request)
        ex = self.exercise(data)
        answer = data.get("answer")
        if answer is not None and not isinstance(answer, str):
            raise web.HTTPBadRequest(text="answer must be text.")
        async with self.work:
            await self.lab.ensure()
            if self.active != ex["id"]:
                await checker.prepare(self.lab, ex)
                self.active = ex["id"]
            passed, message = await checker.check(self.lab, ex, answer)
        if passed:
            self.store.complete(ex["id"])
        elif data.get("manual"):
            self.store.attempt(ex["id"])
        return web.json_response(
            {"passed": passed, "message": message, "explain": ex["explain"].strip() if passed else None})

    async def save(self, request):
        data = await self.body(request)
        if "note" in data:
            if data.get("lesson") not in self.lessons:
                raise web.HTTPNotFound(text="No such lesson.")
            self.store.note(data["lesson"], str(data["note"])[:50_000])
        else:
            ex = self.exercise(data)
            if "draft" in data:
                self.store.draft(ex["id"], str(data["draft"])[:2000])
            if isinstance(data.get("hints"), int):
                self.store.hints(ex["id"], data["hints"])
        return web.json_response({"ok": True})

    async def reveal(self, request):
        """The solution, plus the explanation if the exercise is already done."""
        data = await self.body(request)
        ex = self.exercise(data)
        if data.get("explain_only"):
            done = self.store.snapshot()["exercises"].get(ex["id"], {}).get("completed_at")
            return web.json_response({"explain": ex["explain"].strip() if done else None})
        self.store.reveal(ex["id"])
        return web.json_response({"solution": ex["solution"].strip()})

    async def clear(self, _):
        self.store.clear()
        return web.json_response({"ok": True})

    async def term(self, request):
        await self.lab.ensure()
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=1024 * 1024)
        await ws.prepare(request)
        term = self.lab.get_terminal()
        queue = asyncio.Queue()
        queue.put_nowait(term.replay())
        term.listeners.add(queue.put_nowait)

        async def pump():
            while (data := await queue.get()) is not None:
                await ws.send_bytes(data)
            await ws.close(code=4000, message=b"shell ended")

        task = asyncio.create_task(pump())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    term.write(msg.data)
                elif msg.type == WSMsgType.TEXT:
                    size = json.loads(msg.data)
                    term.resize(int(size["cols"]), int(size["rows"]))
        except (ValueError, KeyError, TypeError):
            await ws.close(code=1003)
        finally:
            term.listeners.discard(queue.put_nowait)
            task.cancel()
        return ws
