"""Windows system tray icon and quick-control menu using pystray."""

from __future__ import annotations

import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING

import pystray
from PIL import Image, ImageDraw

if TYPE_CHECKING:
    from .app import BoostGuardController

_APP_ICON_PATH = Path(__file__).resolve().parent.parent / "assets" / "images" / "app-icon.png"

_COLORS = {
    "good": "#22c55e",
    "fair": "#f59e0b",
    "poor": "#ef4444",
    "gaming": "#06b6d4",
    "video": "#a855f7",
    "balanced": "#38bdf8",
}


def build_tray_icon_image(state_key: str) -> Image.Image:
    """Render a crisp 64x64 tray icon using the main app emblem + live status dot."""
    color = _COLORS.get(state_key, "#38bdf8")
    if _APP_ICON_PATH.exists():
        with Image.open(_APP_ICON_PATH) as base:
            img = base.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(img)
        draw.ellipse((43, 43, 61, 61), fill=color, outline="#000000", width=3)
        return img

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), fill=(15, 23, 42, 240), outline=color, width=5)
    bolt = [(35, 13), (20, 35), (31, 35), (27, 51), (44, 28), (33, 28)]
    draw.polygon(bolt, fill=color)
    return img


class TrayController:
    """Manages the pystray icon and reflects live connection/boost state."""

    def __init__(self, controller: BoostGuardController, dashboard_url: str) -> None:
        self.controller = controller
        self.dashboard_url = dashboard_url
        self._last_key = ""
        self.icon = pystray.Icon(
            "WiFiBoostGuard",
            build_tray_icon_image("good"),
            "Wi-Fi Boost Guard",
            menu=self._build_menu(),
        )

    def _build_menu(self) -> pystray.Menu:
        aggr_menu = pystray.Menu(
            pystray.MenuItem(
                "Gentle (QoS + Wi-Fi + TCP only)",
                lambda _i, _m: self.controller.set_aggressiveness("gentle"),
                checked=lambda _m: self.controller.cfg.aggressiveness == "gentle",
                radio=True,
            ),
            pystray.MenuItem(
                "Balanced (Block Hogs + Tuning)",
                lambda _i, _m: self.controller.set_aggressiveness("balanced"),
                checked=lambda _m: self.controller.cfg.aggressiveness == "balanced",
                radio=True,
            ),
            pystray.MenuItem(
                "Strict Lockdown (Block All Non-Whitelisted)",
                lambda _i, _m: self.controller.set_aggressiveness("strict"),
                checked=lambda _m: self.controller.cfg.aggressiveness == "strict",
                radio=True,
            ),
        )

        return pystray.Menu(
            pystray.MenuItem("Open Pro Command Center", self._on_open_dashboard, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Mode: Auto Detect",
                lambda _icon, _item: self.controller.set_mode("auto"),
                checked=lambda _item: self.controller.cfg.mode == "auto",
                radio=True,
            ),
            pystray.MenuItem(
                "Mode: Force Gaming Boost",
                lambda _icon, _item: self.controller.set_mode("gaming"),
                checked=lambda _item: self.controller.cfg.mode == "gaming",
                radio=True,
            ),
            pystray.MenuItem(
                "Mode: Force Video Boost",
                lambda _icon, _item: self.controller.set_mode("video"),
                checked=lambda _item: self.controller.cfg.mode == "video",
                radio=True,
            ),
            pystray.MenuItem(
                "Mode: Normal (Unboosted)",
                lambda _icon, _item: self.controller.set_mode("normal"),
                checked=lambda _item: self.controller.cfg.mode == "normal",
                radio=True,
            ),
            pystray.MenuItem("Aggressiveness Level", aggr_menu),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Flush DNS Cache", lambda _i, _m: self.controller.flush_dns()),
            pystray.MenuItem("Emergency Restore All", lambda _i, _m: self.controller.emergency_restore()),
            pystray.MenuItem("Restore All & Quit", self._on_quit),
        )

    def _on_open_dashboard(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        webbrowser.open(self.dashboard_url)

    def _on_quit(self, icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self.controller.request_stop()
        icon.stop()

    def update_visuals(self, state_key: str, tooltip: str) -> None:
        if state_key != self._last_key:
            self.icon.icon = build_tray_icon_image(state_key)
            self._last_key = state_key
        self.icon.title = tooltip[:120]
        self.icon.update_menu()

    def run(self) -> None:
        self.icon.run()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:  # noqa: BLE001
            pass
