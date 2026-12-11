"""Configuration management for Wi-Fi Boost Guard."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"

VALID_MODES = ("auto", "gaming", "video", "normal")
VALID_AGGRESSIVENESS = ("gentle", "balanced", "strict")

DNS_PRESETS: dict[str, list[str]] = {
    "auto_keep": [],
    "cloudflare": ["1.1.1.1", "1.0.0.1"],
    "google": ["8.8.8.8", "8.8.4.4"],
    "quad9": ["9.9.9.9", "149.112.112.112"],
    "opendns": ["208.67.222.222", "208.67.220.220"],
}


@dataclass
class Thresholds:
    ping_bad_ms: float = 85.0
    ping_good_ms: float = 55.0
    jitter_bad_ms: float = 25.0
    packet_loss_bad_pct: float = 3.0
    wifi_signal_bad_pct: int = 45
    bad_streak_to_boost: int = 2
    good_streak_to_restore: int = 4
    check_interval_sec: float = 3.0


@dataclass
class BoostOptions:
    pause_windows_updates: bool = True
    firewall_block_hogs: bool = True
    qos_dscp_priority: bool = True
    disable_wifi_background_scan: bool = True
    max_wifi_performance_power: bool = True
    adjust_process_priority: bool = True
    unlock_multimedia_throttling: bool = True
    tcp_low_latency_tuning: bool = True
    tcp_anti_bufferbloat_autotune: bool = False
    switch_fast_dns: bool = False


@dataclass
class AppConfig:
    mode: str = "auto"
    aggressiveness: str = "balanced"
    dashboard_host: str = "127.0.0.1"
    dashboard_port: int = 8765
    wifi_interface: str = "Wi-Fi"
    probe_targets: list[str] = field(default_factory=lambda: ["1.1.1.1", "8.8.8.8"])
    dns_preset: str = "auto_keep"
    custom_dns_servers: list[str] = field(default_factory=lambda: ["1.1.1.1", "1.0.0.1"])
    thresholds: Thresholds = field(default_factory=Thresholds)
    boost_options: BoostOptions = field(default_factory=BoostOptions)
    gaming_apps: list[str] = field(default_factory=list)
    video_apps: list[str] = field(default_factory=list)
    browser_apps: list[str] = field(default_factory=list)
    background_hogs: list[str] = field(default_factory=list)
    whitelist_apps: list[str] = field(default_factory=list)
    manual_blocked_apps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Load configuration from JSON, filling defaults for missing keys."""
    if not path.exists():
        cfg = AppConfig()
        save_config(cfg, path)
        return cfg

    raw = json.loads(path.read_text(encoding="utf-8"))
    thresholds_raw = raw.get("thresholds", {})
    boost_raw = raw.get("boost_options", {})

    mode = str(raw.get("mode", "auto")).lower()
    if mode not in VALID_MODES:
        mode = "auto"

    aggressiveness = str(raw.get("aggressiveness", "balanced")).lower()
    if aggressiveness not in VALID_AGGRESSIVENESS:
        aggressiveness = "balanced"

    dns_preset = str(raw.get("dns_preset", "auto_keep")).lower()
    if dns_preset not in (*DNS_PRESETS.keys(), "custom"):
        dns_preset = "auto_keep"

    return AppConfig(
        mode=mode,
        aggressiveness=aggressiveness,
        dashboard_host=str(raw.get("dashboard_host", "127.0.0.1")),
        dashboard_port=int(raw.get("dashboard_port", 8765)),
        wifi_interface=str(raw.get("wifi_interface", "Wi-Fi")),
        probe_targets=list(raw.get("probe_targets", ["1.1.1.1", "8.8.8.8"])),
        dns_preset=dns_preset,
        custom_dns_servers=list(raw.get("custom_dns_servers", ["1.1.1.1", "1.0.0.1"])),
        thresholds=Thresholds(
            ping_bad_ms=float(thresholds_raw.get("ping_bad_ms", 85.0)),
            ping_good_ms=float(thresholds_raw.get("ping_good_ms", 55.0)),
            jitter_bad_ms=float(thresholds_raw.get("jitter_bad_ms", 25.0)),
            packet_loss_bad_pct=float(thresholds_raw.get("packet_loss_bad_pct", 3.0)),
            wifi_signal_bad_pct=int(thresholds_raw.get("wifi_signal_bad_pct", 45)),
            bad_streak_to_boost=max(1, int(thresholds_raw.get("bad_streak_to_boost", 2))),
            good_streak_to_restore=max(1, int(thresholds_raw.get("good_streak_to_restore", 4))),
            check_interval_sec=max(1.5, float(thresholds_raw.get("check_interval_sec", 3.0))),
        ),
        boost_options=BoostOptions(
            pause_windows_updates=bool(boost_raw.get("pause_windows_updates", True)),
            firewall_block_hogs=bool(boost_raw.get("firewall_block_hogs", True)),
            qos_dscp_priority=bool(boost_raw.get("qos_dscp_priority", True)),
            disable_wifi_background_scan=bool(boost_raw.get("disable_wifi_background_scan", True)),
            max_wifi_performance_power=bool(boost_raw.get("max_wifi_performance_power", True)),
            adjust_process_priority=bool(boost_raw.get("adjust_process_priority", True)),
            unlock_multimedia_throttling=bool(boost_raw.get("unlock_multimedia_throttling", True)),
            tcp_low_latency_tuning=bool(boost_raw.get("tcp_low_latency_tuning", True)),
            tcp_anti_bufferbloat_autotune=bool(boost_raw.get("tcp_anti_bufferbloat_autotune", False)),
            switch_fast_dns=bool(boost_raw.get("switch_fast_dns", False)),
        ),
        gaming_apps=list(raw.get("gaming_apps", [])),
        video_apps=list(raw.get("video_apps", [])),
        browser_apps=list(raw.get("browser_apps", [])),
        background_hogs=list(raw.get("background_hogs", [])),
        whitelist_apps=list(raw.get("whitelist_apps", [])),
        manual_blocked_apps=list(raw.get("manual_blocked_apps", [])),
    )


def save_config(cfg: AppConfig, path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Persist configuration to JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")
