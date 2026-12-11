"""Detects active gaming, video/streaming, background hogs, and all live networked apps."""

from __future__ import annotations

import ctypes
import socket
from dataclasses import asdict, dataclass, field
from typing import Any

import psutil

from .config import AppConfig


@dataclass
class DetectedApp:
    name: str
    pid: int
    exe: str
    category: str  # "gaming" | "video" | "hog" | "other"
    connections: int = 0
    tcp_conns: int = 0
    udp_conns: int = 0
    is_foreground: bool = False
    is_whitelisted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DetectionSnapshot:
    foreground_pid: int | None = None
    foreground_name: str = ""
    recommended_profile: str = "balanced"  # "gaming" | "video" | "balanced"
    gaming_apps: list[DetectedApp] = field(default_factory=list)
    video_apps: list[DetectedApp] = field(default_factory=list)
    background_hogs: list[DetectedApp] = field(default_factory=list)
    other_network_apps: list[DetectedApp] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "foreground_pid": self.foreground_pid,
            "foreground_name": self.foreground_name,
            "recommended_profile": self.recommended_profile,
            "gaming_apps": [a.to_dict() for a in self.gaming_apps],
            "video_apps": [a.to_dict() for a in self.video_apps],
            "background_hogs": [a.to_dict() for a in self.background_hogs],
            "other_network_apps": [a.to_dict() for a in self.other_network_apps],
        }


def get_foreground_pid() -> int | None:
    """Return the PID owning the current Windows foreground window, or None."""
    try:
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) if pid.value else None
    except Exception:  # noqa: BLE001
        return None


def _is_windows_core_exe(exe: str) -> bool:
    low = exe.lower()
    return low.startswith(r"c:\windows\system32") or low.startswith(r"c:\windows\syswow64")


def classify_processes(
    processes: list[dict[str, Any]],
    conn_stats: dict[int, tuple[int, int]],
    foreground_pid: int | None,
    cfg: AppConfig,
) -> DetectionSnapshot:
    """Pure classification logic for running processes and socket counts."""
    gaming_set = {x.lower() for x in cfg.gaming_apps}
    video_set = {x.lower() for x in cfg.video_apps}
    browser_set = {x.lower() for x in cfg.browser_apps}
    hog_set = {x.lower() for x in cfg.background_hogs} | {x.lower() for x in cfg.manual_blocked_apps}
    whitelist_set = {x.lower() for x in cfg.whitelist_apps}

    snapshot = DetectionSnapshot(foreground_pid=foreground_pid)
    grouped: dict[str, DetectedApp] = {}

    for proc in processes:
        pid = int(proc["pid"])
        name = str(proc.get("name") or "")
        if not name:
            continue
        exe = str(proc.get("exe") or "")
        lname = name.lower()
        is_fg = foreground_pid is not None and pid == foreground_pid
        tcp_c, udp_c = conn_stats.get(pid, (0, 0))
        total_c = tcp_c + udp_c

        if is_fg:
            snapshot.foreground_name = name

        existing = grouped.get(lname)
        if existing is None:
            grouped[lname] = DetectedApp(
                name=name,
                pid=pid,
                exe=exe,
                category="other",
                connections=total_c,
                tcp_conns=tcp_c,
                udp_conns=udp_c,
                is_foreground=is_fg,
                is_whitelisted=lname in whitelist_set,
            )
        else:
            existing.connections += total_c
            existing.tcp_conns += tcp_c
            existing.udp_conns += udp_c
            if is_fg:
                existing.is_foreground = True
                existing.pid = pid
            if not existing.exe and exe:
                existing.exe = exe

    for lname, app in grouped.items():
        if lname in gaming_set:
            app.category = "gaming"
            snapshot.gaming_apps.append(app)
        elif lname in video_set or (lname in browser_set and (app.is_foreground or app.connections >= 2)):
            app.category = "video"
            snapshot.video_apps.append(app)
        elif lname in hog_set and not app.is_whitelisted:
            app.category = "hog"
            snapshot.background_hogs.append(app)
        elif (
            cfg.aggressiveness == "strict"
            and app.connections > 0
            and not app.is_foreground
            and not app.is_whitelisted
            and lname not in browser_set
            and app.exe
            and not _is_windows_core_exe(app.exe)
        ):
            app.category = "hog"
            snapshot.background_hogs.append(app)
        elif app.connections > 0:
            app.category = "other"
            snapshot.other_network_apps.append(app)

    snapshot.other_network_apps.sort(key=lambda a: a.connections, reverse=True)
    snapshot.other_network_apps = snapshot.other_network_apps[:20]

    if snapshot.gaming_apps:
        snapshot.recommended_profile = "gaming"
    elif snapshot.video_apps:
        snapshot.recommended_profile = "video"
    else:
        snapshot.recommended_profile = "balanced"

    return snapshot


class TrafficDetector:
    """Scans local processes and active sockets to identify priority and hog apps."""

    def scan(self, cfg: AppConfig) -> DetectionSnapshot:
        fg_pid = get_foreground_pid()
        conn_stats: dict[int, tuple[int, int]] = {}
        try:
            for conn in psutil.net_connections(kind="inet"):
                if not conn.pid:
                    continue
                tcp_c, udp_c = conn_stats.get(conn.pid, (0, 0))
                if conn.type == socket.SOCK_DGRAM:
                    udp_c += 1
                else:
                    tcp_c += 1
                conn_stats[conn.pid] = (tcp_c, udp_c)
        except (psutil.AccessDenied, OSError):
            pass

        procs: list[dict[str, Any]] = []
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                info = proc.info
                if info.get("name"):
                    procs.append(info)
            except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                continue

        return classify_processes(procs, conn_stats, fg_pid, cfg)
