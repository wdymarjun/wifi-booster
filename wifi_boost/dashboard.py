"""Local aiohttp dashboard server serving the Scroll-Story UI and static assets."""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web

if TYPE_CHECKING:
    from .app import BoostGuardController

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


class DashboardServer:
    """Runs the local aiohttp web dashboard on a background thread."""

    def __init__(self, controller: BoostGuardController, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.controller = controller
        self.host = host
        self.port = port
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._runner: web.AppRunner | None = None
        self._ready = threading.Event()

    def _build_app(self) -> web.Application:
        @web.middleware
        async def _no_cache_html_css_js(request: web.Request, handler):
            resp = await handler(request)
            if request.path == "/" or request.path.endswith((".css", ".js", ".html")):
                resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
            return resp

        app = web.Application(middlewares=[_no_cache_html_css_js])
        app.router.add_get("/", self._handle_index)
        app.router.add_static("/assets/", path=ASSETS_DIR, show_index=False)
        app.router.add_get("/api/state", self._handle_state)
        app.router.add_get("/api/export.csv", self._handle_export_csv)
        app.router.add_post("/api/mode", self._handle_mode)
        app.router.add_post("/api/aggressiveness", self._handle_aggressiveness)
        app.router.add_post("/api/boost_options", self._handle_boost_options)
        app.router.add_post("/api/thresholds", self._handle_thresholds)
        app.router.add_post("/api/apps", self._handle_apps)
        app.router.add_post("/api/apps/quick", self._handle_quick_app)
        app.router.add_post("/api/speedcheck", self._handle_speedcheck)
        app.router.add_post("/api/dns/benchmark", self._handle_dns_benchmark)
        app.router.add_post("/api/dns/config", self._handle_dns_config)
        app.router.add_post("/api/dns/flush", self._handle_dns_flush)
        app.router.add_post("/api/dns/restore", self._handle_dns_restore)
        app.router.add_post("/api/restore", self._handle_restore)
        return app

    async def _handle_index(self, _request: web.Request) -> web.Response:
        index_path = ASSETS_DIR / "index.html"
        return web.Response(text=index_path.read_text(encoding="utf-8"), content_type="text/html")

    async def _handle_state(self, _request: web.Request) -> web.Response:
        return web.json_response(self.controller.get_state())

    async def _handle_export_csv(self, _request: web.Request) -> web.Response:
        csv_text = self.controller.export_csv()
        return web.Response(
            text=csv_text,
            content_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="wifi-boost-telemetry.csv"'},
        )

    async def _handle_mode(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        ok = self.controller.set_mode(str(data.get("mode", "auto")))
        return web.json_response({"ok": ok, "mode": self.controller.cfg.mode})

    async def _handle_aggressiveness(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        ok = self.controller.set_aggressiveness(str(data.get("level", "balanced")))
        return web.json_response({"ok": ok, "aggressiveness": self.controller.cfg.aggressiveness})

    async def _handle_boost_options(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        self.controller.update_boost_options(data)
        return web.json_response({"ok": True})

    async def _handle_thresholds(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        self.controller.update_thresholds(data)
        return web.json_response({"ok": True})

    async def _handle_apps(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        ok = self.controller.update_app_list(
            action=str(data.get("action", "add")),
            list_name=str(data.get("list", "gaming_apps")),
            app_name=str(data.get("app", "")),
        )
        return web.json_response({"ok": ok})

    async def _handle_quick_app(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        ok = self.controller.quick_app_action(str(data.get("app", "")), str(data.get("action", "")))
        return web.json_response({"ok": ok})

    async def _handle_speedcheck(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, self.controller.run_speed_check)
        return web.json_response(result)

    async def _handle_dns_benchmark(self, _request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, self.controller.run_dns_benchmark)
        return web.json_response({"ok": True, "results": result})

    async def _handle_dns_config(self, request: web.Request) -> web.Response:
        data: dict[str, Any] = await request.json()
        ok = self.controller.set_dns_config(
            preset=str(data.get("preset", "auto_keep")),
            custom_servers=data.get("custom_servers"),
            apply_now=bool(data.get("apply_now", False)),
        )
        return web.json_response({"ok": ok})

    async def _handle_dns_flush(self, _request: web.Request) -> web.Response:
        return web.json_response(self.controller.flush_dns())

    async def _handle_dns_restore(self, _request: web.Request) -> web.Response:
        self.controller.engine.restore_dns()
        return web.json_response({"ok": True})

    async def _handle_restore(self, _request: web.Request) -> web.Response:
        self.controller.emergency_restore()
        return web.json_response({"ok": True})

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="DashboardServer")
        self._thread.start()
        self._ready.wait(timeout=5)

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        app = self._build_app()
        self._runner = web.AppRunner(app)

        async def _boot() -> None:
            assert self._runner is not None
            await self._runner.setup()
            site = web.TCPSite(self._runner, self.host, self.port)
            await site.start()
            self._ready.set()

        self._loop.run_until_complete(_boot())
        try:
            self._loop.run_forever()
        finally:
            if self._runner is not None:
                self._loop.run_until_complete(self._runner.cleanup())
            self._loop.close()

    def stop(self) -> None:
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
