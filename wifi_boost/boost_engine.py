"""Windows Boost Engine: reversible QoS, Firewall, Wi-Fi, TCP, DNS, and priority controls."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import psutil

from .config import DNS_PRESETS, AppConfig
from .detector import DetectionSnapshot

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_FIREWALL_GROUP = "WiFiBoostGuard"
_QOS_PREFIX = "WiFiBoostGuard_"
_BG_SERVICES = ("BITS", "wuauserv", "DoSvc")

_SUB_WLAN = "19cbb8fa-5279-450e-9fac-8a3d5fedd0c1"
_SET_WLAN_POWER = "12bbebe6-58d6-4636-95bb-3217ef867c1a"
_MM_REG_PATH = r"HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"


def is_admin() -> bool:
    """Return True if the current process has Windows Administrator privileges."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return False


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


@dataclass
class BoostStatus:
    active: bool = False
    profile: str = "none"  # "none" | "gaming" | "video" | "balanced"
    aggressiveness: str = "balanced"
    is_admin: bool = False
    blocked_apps: list[str] = field(default_factory=list)
    prioritized_apps: list[str] = field(default_factory=list)
    paused_services: list[str] = field(default_factory=list)
    wifi_scan_disabled: bool = False
    wifi_max_perf: bool = False
    multimedia_unthrottled: bool = False
    tcp_tuned: bool = False
    dns_overridden: list[str] = field(default_factory=list)
    qos_policies_count: int = 0
    boost_activations: int = 0
    total_boost_seconds: float = 0.0
    actions_log: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BoostEngine:
    """Applies and cleanly reverses Windows traffic prioritization & tuning."""

    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        self._admin = is_admin()
        self.status = BoostStatus(is_admin=self._admin)
        self._original_priorities: dict[int, int] = {}
        self._applied_hog_exes: dict[str, str] = {}
        self._applied_priority_names: set[str] = set()
        self._wifi_interface: str = "Wi-Fi"
        self._boost_started_at: float | None = None

        self._orig_mm_vals: tuple[int, int] | None = None
        self._orig_tcp_rsc: str | None = None
        self._orig_tcp_autotune: str | None = None
        self._orig_dns_servers: list[str] | None = None

    def _log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.status.actions_log.insert(0, f"[{stamp}] {message}")
        if len(self.status.actions_log) > 40:
            self.status.actions_log = self.status.actions_log[:40]

    def _run_ps(self, script: str, timeout: int = 12) -> tuple[bool, str]:
        if self.dry_run:
            return True, "dry-run"
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=_CREATE_NO_WINDOW,
            )
            out = (proc.stdout or proc.stderr or "").strip()
            return proc.returncode == 0, out
        except (subprocess.SubprocessError, OSError) as exc:
            return False, str(exc)

    def _run_cmd(self, args: list[str], timeout: int = 8) -> tuple[bool, str]:
        if self.dry_run:
            return True, "dry-run"
        try:
            proc = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=_CREATE_NO_WINDOW,
            )
            out = (proc.stdout or proc.stderr or "").strip()
            return proc.returncode == 0, out
        except (subprocess.SubprocessError, OSError) as exc:
            return False, str(exc)

    def cleanup_orphans(self, wifi_interface: str = "Wi-Fi") -> None:
        """Remove any leftover firewall/QoS rules and restore Wi-Fi autoconfig on startup."""
        self._wifi_interface = wifi_interface
        if not self._admin:
            return
        self._run_ps(
            f"Remove-NetFirewallRule -DisplayGroup {_ps_quote(_FIREWALL_GROUP)} -ErrorAction SilentlyContinue; "
            f"Get-NetQosPolicy -ErrorAction SilentlyContinue | Where-Object {{ $_.Name -like '{_QOS_PREFIX}*' }} | "
            f"Remove-NetQosPolicy -Confirm:$false -ErrorAction SilentlyContinue"
        )
        self._run_cmd(["netsh", "wlan", "set", "autoconfig", "enabled=yes", f"interface={wifi_interface}"])

    def apply_boost(self, profile: str, cfg: AppConfig, snapshot: DetectionSnapshot) -> BoostStatus:
        """Activate or update Boost Mode for the chosen profile ('gaming' | 'video' | 'balanced')."""
        self._wifi_interface = cfg.wifi_interface
        if profile not in ("gaming", "video", "balanced"):
            profile = "balanced"

        was_active = self.status.active
        self.status.active = True
        self.status.profile = profile
        self.status.aggressiveness = cfg.aggressiveness
        self.status.is_admin = self._admin

        if not was_active:
            self._boost_started_at = time.monotonic()
            self.status.boost_activations += 1
            self._log(f"Boost ENGAGED ({profile.upper()} | {cfg.aggressiveness.upper()})")

        if cfg.boost_options.adjust_process_priority:
            self._apply_process_priorities(profile, snapshot)

        if not self._admin:
            if not was_active:
                self._log("Running without Admin: system-level Firewall/QoS/TCP/DNS tweaks skipped")
            return self.status

        if cfg.boost_options.pause_windows_updates and not was_active:
            self._pause_background_services()

        if cfg.boost_options.disable_wifi_background_scan and not self.status.wifi_scan_disabled:
            ok, _ = self._run_cmd(
                ["netsh", "wlan", "set", "autoconfig", "enabled=no", f"interface={cfg.wifi_interface}"]
            )
            if ok:
                self.status.wifi_scan_disabled = True
                self._log(f"Disabled Wi-Fi background scanning on {cfg.wifi_interface}")

        if cfg.boost_options.max_wifi_performance_power and not self.status.wifi_max_perf:
            ok_ac, _ = self._run_cmd(
                ["powercfg", "/SETACVALUEINDEX", "SCHEME_CURRENT", _SUB_WLAN, _SET_WLAN_POWER, "0"]
            )
            ok_dc, _ = self._run_cmd(
                ["powercfg", "/SETDCVALUEINDEX", "SCHEME_CURRENT", _SUB_WLAN, _SET_WLAN_POWER, "0"]
            )
            self._run_cmd(["powercfg", "/SETACTIVE", "SCHEME_CURRENT"])
            if ok_ac or ok_dc:
                self.status.wifi_max_perf = True
                self._log("Set Wi-Fi adapter power mode to Maximum Performance")

        if cfg.boost_options.unlock_multimedia_throttling and not self.status.multimedia_unthrottled:
            self._enable_multimedia_unthrottle()

        if (
            cfg.boost_options.tcp_low_latency_tuning or cfg.boost_options.tcp_anti_bufferbloat_autotune
        ) and not self.status.tcp_tuned:
            self._apply_tcp_tuning(
                low_latency=cfg.boost_options.tcp_low_latency_tuning,
                anti_bufferbloat=cfg.boost_options.tcp_anti_bufferbloat_autotune,
            )

        if cfg.boost_options.switch_fast_dns and not self.status.dns_overridden:
            servers = (
                cfg.custom_dns_servers
                if cfg.dns_preset == "custom"
                else DNS_PRESETS.get(cfg.dns_preset, [])
            )
            if servers:
                self.apply_dns(servers)

        if cfg.boost_options.firewall_block_hogs and cfg.aggressiveness in ("balanced", "strict"):
            self._sync_firewall_blocks(snapshot)
        elif self._applied_hog_exes:
            self._clear_firewall_blocks()

        if cfg.boost_options.qos_dscp_priority:
            self._sync_qos_policies(profile, snapshot)

        return self.status

    def _apply_process_priorities(self, profile: str, snapshot: DetectionSnapshot) -> None:
        if profile == "gaming":
            priority_apps = snapshot.gaming_apps or snapshot.video_apps
        elif profile == "video":
            priority_apps = snapshot.video_apps or snapshot.gaming_apps
        else:
            priority_apps = snapshot.gaming_apps + snapshot.video_apps

        for app in priority_apps:
            self._set_proc_priority(app.pid, psutil.ABOVE_NORMAL_PRIORITY_CLASS)
        for hog in snapshot.background_hogs:
            self._set_proc_priority(hog.pid, psutil.IDLE_PRIORITY_CLASS)

    def _set_proc_priority(self, pid: int, target_nice: int) -> None:
        if self.dry_run:
            self._original_priorities.setdefault(pid, psutil.NORMAL_PRIORITY_CLASS)
            return
        try:
            proc = psutil.Process(pid)
            if pid not in self._original_priorities:
                self._original_priorities[pid] = int(proc.nice())
            if int(proc.nice()) != target_nice:
                proc.nice(target_nice)
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            pass

    def _pause_background_services(self) -> None:
        svc_list = ",".join(_ps_quote(s) for s in _BG_SERVICES)
        script = (
            f"$stopped = @(); "
            f"foreach ($name in @({svc_list})) {{ "
            f"  $svc = Get-Service -Name $name -ErrorAction SilentlyContinue; "
            f"  if ($svc -and $svc.Status -eq 'Running') {{ "
            f"    try {{ Stop-Service -Name $name -Force -ErrorAction Stop; $stopped += $name }} catch {{}} "
            f"  }} "
            f"}}; "
            f"$stopped -join ','"
        )
        ok, out = self._run_ps(script)
        if ok and out and out != "dry-run":
            paused = [s.strip() for s in out.split(",") if s.strip()]
            self.status.paused_services.extend(s for s in paused if s not in self.status.paused_services)
            if paused:
                self._log(f"Paused Windows services: {', '.join(paused)}")

    def _enable_multimedia_unthrottle(self) -> None:
        if self._orig_mm_vals is None:
            ok, out = self._run_ps(
                f"$p = Get-ItemProperty -Path {_ps_quote(_MM_REG_PATH)} -ErrorAction SilentlyContinue; "
                f"if ($p) {{ \"$($p.NetworkThrottlingIndex),$($p.SystemResponsiveness)\" }}"
            )
            if ok and out and "," in out and out != "dry-run":
                parts = out.split(",")
                try:
                    self._orig_mm_vals = (int(parts[0]), int(parts[1]))
                except ValueError:
                    self._orig_mm_vals = (10, 20)
            else:
                self._orig_mm_vals = (10, 20)

        ok, _ = self._run_ps(
            f"Set-ItemProperty -Path {_ps_quote(_MM_REG_PATH)} -Name NetworkThrottlingIndex -Value 0xffffffff -Type DWord; "
            f"Set-ItemProperty -Path {_ps_quote(_MM_REG_PATH)} -Name SystemResponsiveness -Value 10 -Type DWord"
        )
        if ok:
            self.status.multimedia_unthrottled = True
            self._log("Disabled Windows Multimedia NetworkThrottlingIndex")

    def _apply_tcp_tuning(self, low_latency: bool, anti_bufferbloat: bool) -> None:
        if self._orig_tcp_rsc is None or self._orig_tcp_autotune is None:
            ok, out = self._run_cmd(["netsh", "int", "tcp", "show", "global"])
            if ok and out != "dry-run":
                m_rsc = re.search(r"Receive Segment Coalescing State\s*:\s*(\S+)", out, re.IGNORECASE)
                m_auto = re.search(r"Receive Window Auto-Tuning Level\s*:\s*(\S+)", out, re.IGNORECASE)
                self._orig_tcp_rsc = m_rsc.group(1).lower() if m_rsc else "enabled"
                self._orig_tcp_autotune = m_auto.group(1).lower() if m_auto else "normal"
            else:
                self._orig_tcp_rsc = "enabled"
                self._orig_tcp_autotune = "normal"

        changed: list[str] = []
        if low_latency:
            ok, _ = self._run_cmd(["netsh", "int", "tcp", "set", "global", "rsc=disabled"])
            if ok:
                changed.append("RSC=disabled")
        if anti_bufferbloat:
            ok, _ = self._run_cmd(["netsh", "int", "tcp", "set", "global", "autotuninglevel=highlyrestricted"])
            if ok:
                changed.append("AutoTune=highlyrestricted")

        if changed:
            self.status.tcp_tuned = True
            self._log(f"Applied TCP tuning ({', '.join(changed)})")

    def apply_dns(self, servers: list[str]) -> bool:
        """Override Wi-Fi IPv4 DNS servers while remembering the original configuration."""
        clean = [s.strip() for s in servers if s.strip()]
        if not clean or not self._admin:
            return False

        if self._orig_dns_servers is None:
            ok, out = self._run_ps(
                f"(Get-DnsClientServerAddress -InterfaceAlias {_ps_quote(self._wifi_interface)} "
                f"-AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses -join ','"
            )
            if ok and out and out != "dry-run":
                self._orig_dns_servers = [s.strip() for s in out.split(",") if s.strip()]
            else:
                self._orig_dns_servers = []

        addr_list = ",".join(_ps_quote(s) for s in clean)
        ok, _ = self._run_ps(
            f"Set-DnsClientServerAddress -InterfaceAlias {_ps_quote(self._wifi_interface)} "
            f"-ServerAddresses @({addr_list}) -ErrorAction SilentlyContinue"
        )
        if ok:
            self.status.dns_overridden = clean
            self._run_cmd(["ipconfig", "/flushdns"])
            self._log(f"Switched Wi-Fi DNS to {', '.join(clean)}")
        return ok

    def restore_dns(self) -> None:
        if not self._admin or self._orig_dns_servers is None:
            self.status.dns_overridden = []
            return
        if self._orig_dns_servers:
            addr_list = ",".join(_ps_quote(s) for s in self._orig_dns_servers)
            self._run_ps(
                f"Set-DnsClientServerAddress -InterfaceAlias {_ps_quote(self._wifi_interface)} "
                f"-ServerAddresses @({addr_list}) -ErrorAction SilentlyContinue"
            )
        else:
            self._run_ps(
                f"Set-DnsClientServerAddress -InterfaceAlias {_ps_quote(self._wifi_interface)} "
                f"-ResetServerAddresses -ErrorAction SilentlyContinue"
            )
        self._orig_dns_servers = None
        self.status.dns_overridden = []
        self._run_cmd(["ipconfig", "/flushdns"])
        self._log("Restored original Wi-Fi DNS settings")

    def flush_dns(self) -> tuple[bool, str]:
        ok, out = self._run_cmd(["ipconfig", "/flushdns"])
        if ok:
            self._log("Flushed Windows DNS resolver cache")
        return ok, out

    def _clear_firewall_blocks(self) -> None:
        if not self._applied_hog_exes:
            return
        self._run_ps(
            f"Remove-NetFirewallRule -DisplayGroup {_ps_quote(_FIREWALL_GROUP)} -ErrorAction SilentlyContinue"
        )
        self._applied_hog_exes.clear()
        self.status.blocked_apps = []
        self._log("Cleared background Firewall block rules")

    def _sync_firewall_blocks(self, snapshot: DetectionSnapshot) -> None:
        desired_exes: dict[str, str] = {}
        for hog in snapshot.background_hogs:
            if hog.exe and (self.dry_run or os.path.exists(hog.exe)):
                desired_exes[hog.exe.lower()] = hog.exe

        to_remove = [k for k in self._applied_hog_exes if k not in desired_exes]
        to_add = [exe for k, exe in desired_exes.items() if k not in self._applied_hog_exes]

        cmds: list[str] = []
        for k in to_remove:
            rule_name = self._applied_hog_exes.pop(k)
            cmds.append(f"Remove-NetFirewallRule -DisplayName {_ps_quote(rule_name)} -ErrorAction SilentlyContinue")

        added_names: list[str] = []
        for exe in to_add:
            base = os.path.basename(exe)
            rule_name = f"{_FIREWALL_GROUP}_{base}"
            cmds.append(
                f"if (-not (Get-NetFirewallRule -DisplayName {_ps_quote(rule_name)} -ErrorAction SilentlyContinue)) {{ "
                f"New-NetFirewallRule -DisplayName {_ps_quote(rule_name)} -DisplayGroup {_ps_quote(_FIREWALL_GROUP)} "
                f"-Direction Outbound -Action Block -Program {_ps_quote(exe)} -Profile Any -ErrorAction SilentlyContinue | Out-Null }}"
            )
            self._applied_hog_exes[exe.lower()] = rule_name
            added_names.append(base)

        if cmds:
            self._run_ps("; ".join(cmds))
            self.status.blocked_apps = sorted({os.path.basename(k) for k in self._applied_hog_exes})
            if added_names:
                self._log(f"Blocked background hogs: {', '.join(added_names)}")

    def _sync_qos_policies(self, profile: str, snapshot: DetectionSnapshot) -> None:
        dscp = 46 if profile == "gaming" else 34
        targets = snapshot.gaming_apps if profile == "gaming" else snapshot.video_apps
        if not targets:
            targets = snapshot.gaming_apps + snapshot.video_apps

        new_names: list[str] = []
        for app in targets:
            key = f"{profile}:{app.name.lower()}"
            if key not in self._applied_priority_names:
                new_names.append(app.name)
                self._applied_priority_names.add(key)

        if not new_names:
            return

        cmds = []
        for app_name in new_names:
            pol_name = f"{_QOS_PREFIX}{profile}_{app_name}"
            cmds.append(
                f"Remove-NetQosPolicy -Name {_ps_quote(pol_name)} -Confirm:$false -ErrorAction SilentlyContinue; "
                f"New-NetQosPolicy -Name {_ps_quote(pol_name)} -AppPathNameMatchCondition {_ps_quote(app_name)} "
                f"-DSCPAction {dscp} -NetworkProfile All -ErrorAction SilentlyContinue | Out-Null"
            )
            if app_name not in self.status.prioritized_apps:
                self.status.prioritized_apps.append(app_name)

        if cmds:
            self._run_ps("; ".join(cmds))
            self.status.qos_policies_count = len(self._applied_priority_names)
            self._log(f"QoS DSCP {dscp} prioritized: {', '.join(new_names)}")

    def restore(self) -> BoostStatus:
        """Restore all modified Windows settings, processes, firewall rules, TCP, DNS, and services."""
        was_active = self.status.active
        if self._boost_started_at is not None:
            self.status.total_boost_seconds = round(
                self.status.total_boost_seconds + max(0.0, time.monotonic() - self._boost_started_at), 1
            )
            self._boost_started_at = None

        for pid, orig_nice in list(self._original_priorities.items()):
            if not self.dry_run:
                try:
                    psutil.Process(pid).nice(orig_nice)
                except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                    pass
        self._original_priorities.clear()

        if self._admin:
            if self._applied_hog_exes or was_active:
                self._run_ps(
                    f"Remove-NetFirewallRule -DisplayGroup {_ps_quote(_FIREWALL_GROUP)} -ErrorAction SilentlyContinue"
                )
            if self._applied_priority_names or was_active:
                self._run_ps(
                    f"Get-NetQosPolicy -ErrorAction SilentlyContinue | "
                    f"Where-Object {{ $_.Name -like '{_QOS_PREFIX}*' }} | "
                    f"Remove-NetQosPolicy -Confirm:$false -ErrorAction SilentlyContinue"
                )

            if self.status.wifi_scan_disabled:
                self._run_cmd(
                    ["netsh", "wlan", "set", "autoconfig", "enabled=yes", f"interface={self._wifi_interface}"]
                )

            if self.status.wifi_max_perf:
                self._run_cmd(
                    ["powercfg", "/SETACVALUEINDEX", "SCHEME_CURRENT", _SUB_WLAN, _SET_WLAN_POWER, "2"]
                )
                self._run_cmd(
                    ["powercfg", "/SETDCVALUEINDEX", "SCHEME_CURRENT", _SUB_WLAN, _SET_WLAN_POWER, "2"]
                )
                self._run_cmd(["powercfg", "/SETACTIVE", "SCHEME_CURRENT"])

            if self.status.multimedia_unthrottled and self._orig_mm_vals is not None:
                idx, resp = self._orig_mm_vals
                self._run_ps(
                    f"Set-ItemProperty -Path {_ps_quote(_MM_REG_PATH)} -Name NetworkThrottlingIndex -Value {idx} -Type DWord; "
                    f"Set-ItemProperty -Path {_ps_quote(_MM_REG_PATH)} -Name SystemResponsiveness -Value {resp} -Type DWord"
                )
                self._orig_mm_vals = None

            if self.status.tcp_tuned:
                if self._orig_tcp_rsc:
                    self._run_cmd(["netsh", "int", "tcp", "set", "global", f"rsc={self._orig_tcp_rsc}"])
                if self._orig_tcp_autotune:
                    self._run_cmd(
                        ["netsh", "int", "tcp", "set", "global", f"autotuninglevel={self._orig_tcp_autotune}"]
                    )
                self._orig_tcp_rsc = None
                self._orig_tcp_autotune = None

            if self.status.dns_overridden:
                self.restore_dns()

            if self.status.paused_services:
                svc_list = ",".join(_ps_quote(s) for s in self.status.paused_services)
                self._run_ps(
                    f"foreach ($s in @({svc_list})) {{ Start-Service -Name $s -ErrorAction SilentlyContinue }}"
                )

        self._applied_hog_exes.clear()
        self._applied_priority_names.clear()
        self.status.active = False
        self.status.profile = "none"
        self.status.blocked_apps = []
        self.status.prioritized_apps = []
        self.status.paused_services = []
        self.status.wifi_scan_disabled = False
        self.status.wifi_max_perf = False
        self.status.multimedia_unthrottled = False
        self.status.tcp_tuned = False
        self.status.qos_policies_count = 0

        if was_active:
            self._log("Normal mode restored — all system tweaks & blocks cleared")
        return self.status
