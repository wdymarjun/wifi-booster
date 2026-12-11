"""Main application coordinator for Wi-Fi Boost Guard."""

from __future__ import annotations

import argparse
import atexit
import csv
import io
import signal
import threading
import webbrowser
from collections import deque
from pathlib import Path
from typing import Any

from .boost_engine import BoostEngine
from .config import (
    DEFAULT_CONFIG_PATH,
    DNS_PRESETS,
    VALID_AGGRESSIVENESS,
    VALID_MODES,
    AppConfig,
    load_config,
    save_config,
)
from .dashboard import DashboardServer
from .detector import DetectionSnapshot, TrafficDetector
from .monitor import ConnectionMonitor, HealthEvaluator, NetworkSample
from .tray import TrayController


class BoostGuardController:
    """Coordinates periodic monitoring, app detection, boost control, and UI updates."""

    def __init__(
        self,
        config_path: Path = DEFAULT_CONFIG_PATH,
        dry_run: bool = False,
        port_override: int | None = None,
    ) -> None:
        self.config_path = config_path
        self.cfg: AppConfig = load_config(config_path)
        if port_override is not None:
            self.cfg.dashboard_port = port_override

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

        self.monitor = ConnectionMonitor(
            wifi_interface=self.cfg.wifi_interface,
            targets=self.cfg.probe_targets,
        )
        self.evaluator = HealthEvaluator()
        self.detector = TrafficDetector()
        self.engine = BoostEngine(dry_run=dry_run)

        self.history: deque[dict[str, Any]] = deque(maxlen=120)
        self.latest_sample: NetworkSample | None = None
        self.latest_detection = DetectionSnapshot()
        self.last_speed_check: dict[str, Any] | None = None
        self.last_dns_benchmark: list[dict[str, Any]] | None = None

        self.dashboard_url = f"http://{self.cfg.dashboard_host}:{self.cfg.dashboard_port}"
        self.dashboard = DashboardServer(self, self.cfg.dashboard_host, self.cfg.dashboard_port)
        self.tray: TrayController | None = None
        self._monitor_thread: threading.Thread | None = None

    def set_mode(self, mode: str) -> bool:
        mode = mode.lower()
        if mode not in VALID_MODES:
            return False
        with self._lock:
            self.cfg.mode = mode
            save_config(self.cfg, self.config_path)
            if mode == "normal":
                self.evaluator.reset()
                self.engine.restore()
            self._wake_event.set()
        return True

    def set_aggressiveness(self, level: str) -> bool:
        level = level.lower()
        if level not in VALID_AGGRESSIVENESS:
            return False
        with self._lock:
            self.cfg.aggressiveness = level
            save_config(self.cfg, self.config_path)
            self._wake_event.set()
        return True

    def update_boost_options(self, payload: dict[str, Any]) -> None:
        with self._lock:
            opts = self.cfg.boost_options
            for field_name in opts.__dataclass_fields__:
                if field_name in payload:
                    setattr(opts, field_name, bool(payload[field_name]))
            save_config(self.cfg, self.config_path)
            self._wake_event.set()

    def set_dns_config(self, preset: str, custom_servers: list[str] | None = None, apply_now: bool = False) -> bool:
        preset = preset.lower()
        if preset not in (*DNS_PRESETS.keys(), "custom"):
            return False
        with self._lock:
            self.cfg.dns_preset = preset
            if custom_servers is not None:
                self.cfg.custom_dns_servers = [s.strip() for s in custom_servers if s.strip()]
            save_config(self.cfg, self.config_path)
            if apply_now:
                servers = (
                    self.cfg.custom_dns_servers if preset == "custom" else DNS_PRESETS.get(preset, [])
                )
                if servers:
                    self.engine.apply_dns(servers)
                else:
                    self.engine.restore_dns()
        return True

    def emergency_restore(self) -> None:
        with self._lock:
            self.cfg.mode = "normal"
            save_config(self.cfg, self.config_path)
            self.evaluator.reset()
            self.engine.restore()
            self._wake_event.set()

    def update_thresholds(self, payload: dict[str, Any]) -> None:
        with self._lock:
            t = self.cfg.thresholds
            for key in (
                "ping_bad_ms",
                "ping_good_ms",
                "jitter_bad_ms",
                "packet_loss_bad_pct",
                "check_interval_sec",
            ):
                if key in payload and payload[key] is not None:
                    setattr(t, key, float(payload[key]))
            if "wifi_signal_bad_pct" in payload and payload["wifi_signal_bad_pct"] is not None:
                t.wifi_signal_bad_pct = int(payload["wifi_signal_bad_pct"])
            if "bad_streak_to_boost" in payload and payload["bad_streak_to_boost"] is not None:
                t.bad_streak_to_boost = max(1, int(payload["bad_streak_to_boost"]))
            if "good_streak_to_restore" in payload and payload["good_streak_to_restore"] is not None:
                t.good_streak_to_restore = max(1, int(payload["good_streak_to_restore"]))
            t.check_interval_sec = max(1.5, t.check_interval_sec)
            save_config(self.cfg, self.config_path)
            self._wake_event.set()

    def update_app_list(self, action: str, list_name: str, app_name: str) -> bool:
        if list_name not in (
            "gaming_apps",
            "video_apps",
            "background_hogs",
            "whitelist_apps",
            "manual_blocked_apps",
        ):
            return False
        clean = app_name.strip()
        if not clean:
            return False
        with self._lock:
            lst: list[str] = getattr(self.cfg, list_name)
            lower_map = {x.lower(): x for x in lst}
            if action == "add":
                if clean.lower() not in lower_map:
                    lst.append(clean)
            elif action == "remove":
                if clean.lower() in lower_map:
                    lst.remove(lower_map[clean.lower()])
            else:
                return False
            save_config(self.cfg, self.config_path)
            self._wake_event.set()
        return True

    def quick_app_action(self, app_name: str, role_action: str) -> bool:
        """One-click role reassignment from Live Socket Inspector."""
        clean = app_name.strip()
        if not clean:
            return False
        low = clean.lower()
        with self._lock:
            for lname in ("gaming_apps", "video_apps", "background_hogs", "whitelist_apps", "manual_blocked_apps"):
                lst: list[str] = getattr(self.cfg, lname)
                getattr(self.cfg, lname)[:] = [x for x in lst if x.lower() != low]

            if role_action == "block":
                self.cfg.manual_blocked_apps.append(clean)
            elif role_action == "gaming":
                self.cfg.gaming_apps.append(clean)
            elif role_action == "video":
                self.cfg.video_apps.append(clean)
            elif role_action == "whitelist":
                self.cfg.whitelist_apps.append(clean)
            elif role_action == "unblock":
                pass
            else:
                return False

            save_config(self.cfg, self.config_path)
            self._wake_event.set()
        return True

    def run_speed_check(self) -> dict[str, Any]:
        result = self.monitor.run_speed_check()
        with self._lock:
            self.last_speed_check = result
        return result

    def run_dns_benchmark(self) -> list[dict[str, Any]]:
        results = self.monitor.benchmark_dns()
        with self._lock:
            self.last_dns_benchmark = results
        return results

    def flush_dns(self) -> dict[str, Any]:
        ok, out = self.engine.flush_dns()
        return {"ok": ok, "output": out}

    def export_csv(self) -> str:
        with self._lock:
            rows = list(self.history)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["timestamp", "ping_ms", "gateway_ping_ms", "jitter_ms", "rx_mbps", "tx_mbps", "quality"])
        for r in rows:
            writer.writerow(
                [
                    r.get("ts"),
                    r.get("ping_ms"),
                    r.get("gateway_ping_ms"),
                    r.get("jitter_ms"),
                    r.get("rx_mbps"),
                    r.get("tx_mbps"),
                    r.get("quality"),
                ]
            )
        return buf.getvalue()

    def _compute_stats(self) -> dict[str, Any]:
        pings = [float(r["ping_ms"]) for r in self.history if r.get("ping_ms") is not None]
        if not pings:
            return {"samples": len(self.history), "ping_min": None, "ping_avg": None, "ping_p95": None, "ping_max": None}
        ordered = sorted(pings)
        p95_idx = min(len(ordered) - 1, max(0, int(len(ordered) * 0.95) - 1))
        return {
            "samples": len(self.history),
            "ping_min": round(ordered[0], 1),
            "ping_avg": round(sum(ordered) / len(ordered), 1),
            "ping_p95": round(ordered[p95_idx], 1),
            "ping_max": round(ordered[-1], 1),
        }

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "latest_sample": self.latest_sample.to_dict() if self.latest_sample else None,
                "history": list(self.history),
                "stats": self._compute_stats(),
                "detection": self.latest_detection.to_dict(),
                "boost": self.engine.status.to_dict(),
                "config": self.cfg.to_dict(),
                "streaks": {
                    "bad_streak": self.evaluator.bad_streak,
                    "good_streak": self.evaluator.good_streak,
                },
                "last_speed_check": self.last_speed_check,
                "last_dns_benchmark": self.last_dns_benchmark,
            }

    def run_cycle(self) -> None:
        """Execute one monitor + detect + boost evaluation cycle."""
        with self._lock:
            cfg = self.cfg

        sample = self.monitor.sample(cfg.thresholds)
        detection = self.detector.scan(cfg)

        with self._lock:
            self.latest_sample = sample
            self.latest_detection = detection
            self.history.append(
                {
                    "ts": sample.timestamp,
                    "ping_ms": sample.ping_ms,
                    "gateway_ping_ms": sample.gateway_ping_ms,
                    "jitter_ms": sample.jitter_ms,
                    "rx_mbps": sample.rx_mbps,
                    "tx_mbps": sample.tx_mbps,
                    "quality": sample.quality,
                }
            )

            mode = self.cfg.mode
            if mode == "normal":
                if self.engine.status.active:
                    self.engine.restore()
            elif mode in ("gaming", "video"):
                self.engine.apply_boost(mode, self.cfg, detection)
            else:
                should_boost = self.evaluator.update(sample.quality, self.cfg.thresholds)
                if should_boost:
                    self.engine.apply_boost(detection.recommended_profile, self.cfg, detection)
                elif self.engine.status.active:
                    self.engine.restore()

            if self.tray is not None:
                state_key = self.engine.status.profile if self.engine.status.active else sample.quality
                ping_txt = f"{sample.ping_ms:.0f}ms" if sample.ping_ms is not None else "Timeout"
                boost_txt = f"BOOST:{self.engine.status.profile.upper()}" if self.engine.status.active else "NORMAL"
                tooltip = f"Wi-Fi Boost Guard | {ping_txt} | {sample.quality.upper()} | {boost_txt}"
                self.tray.update_visuals(state_key, tooltip)

    def _monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.run_cycle()
            except Exception as exc:  # noqa: BLE001
                self.engine._log(f"Monitor error: {exc}")  # noqa: SLF001
            interval = self.cfg.thresholds.check_interval_sec
            self._wake_event.wait(timeout=interval)
            self._wake_event.clear()

    def start(self, use_tray: bool = True, open_browser: bool = False) -> None:
        self.engine.cleanup_orphans(self.cfg.wifi_interface)
        atexit.register(self.shutdown)

        self.dashboard.start()
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True, name="MonitorLoop")
        self._monitor_thread.start()

        if open_browser:
            webbrowser.open(self.dashboard_url)

        if use_tray:
            self.tray = TrayController(self, self.dashboard_url)
            self.tray.run()
        else:
            while not self._stop_event.is_set():
                self._stop_event.wait(0.5)

    def request_stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()

    def shutdown(self) -> None:
        self.request_stop()
        if self.tray is not None:
            self.tray.stop()
        self.dashboard.stop()
        self.engine.restore()


def main() -> None:
    parser = argparse.ArgumentParser(description="Wi-Fi Boost Guard")
    parser.add_argument("--no-tray", action="store_true", help="Run without system tray icon")
    parser.add_argument("--open-dashboard", action="store_true", help="Open dashboard in browser on launch")
    parser.add_argument("--port", type=int, default=None, help="Override dashboard port")
    parser.add_argument("--dry-run", action="store_true", help="Simulate Windows boost actions without modifying system")
    args = parser.parse_args()

    controller = BoostGuardController(dry_run=args.dry_run, port_override=args.port)

    def _handle_signal(_sig: int, _frame: Any) -> None:
        controller.shutdown()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        controller.start(use_tray=not args.no_tray, open_browser=args.open_dashboard)
    finally:
        controller.shutdown()


if __name__ == "__main__":
    main()
