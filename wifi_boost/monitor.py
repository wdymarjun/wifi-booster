"""Internet connection quality monitor, gateway diagnostics, bufferbloat & DNS benchmark."""

from __future__ import annotations

import concurrent.futures
import math
import re
import socket
import struct
import subprocess
import time
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any

import psutil

from .config import Thresholds

_PING_TIME_RE = re.compile(r"time([=<])\s*(\d+(?:\.\d+)?)\s*ms", re.IGNORECASE)
_PING_LOST_RE = re.compile(r"Lost\s*=\s*(\d+).*?\((\d+)%\s*loss\)", re.IGNORECASE)
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class WifiStats:
    interface: str = "Wi-Fi"
    connected: bool = False
    ssid: str = ""
    band: str = ""
    channel: str = ""
    signal_pct: int | None = None
    rssi_dbm: int | None = None
    rx_link_mbps: float | None = None
    tx_link_mbps: float | None = None


@dataclass
class NetworkSample:
    timestamp: float
    ping_ms: float | None
    gateway_ip: str
    gateway_ping_ms: float | None
    jitter_ms: float
    packet_loss_pct: float
    rx_mbps: float
    tx_mbps: float
    wifi: WifiStats
    quality: str  # "good" | "fair" | "poor"
    bottleneck: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_ping_output(output: str, sent_count: int = 3) -> tuple[float | None, float, float]:
    """Parse Windows ping.exe output into (avg_ms, jitter_ms, loss_pct)."""
    rtts: list[float] = []
    for match in _PING_TIME_RE.finditer(output):
        op, val_str = match.group(1), match.group(2)
        val = float(val_str)
        if op == "<" and val <= 1.0:
            val = 0.5
        rtts.append(val)

    loss_pct: float | None = None
    lost_match = _PING_LOST_RE.search(output)
    if lost_match:
        loss_pct = float(lost_match.group(2))
    elif sent_count > 0:
        received = min(len(rtts), sent_count)
        loss_pct = round(((sent_count - received) / sent_count) * 100.0, 1)
    else:
        loss_pct = 100.0

    if not rtts:
        return None, 0.0, loss_pct

    avg_ms = round(sum(rtts) / len(rtts), 1)
    if len(rtts) >= 2:
        diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
        jitter_ms = round(sum(diffs) / len(diffs), 1)
    else:
        jitter_ms = 0.0

    return avg_ms, jitter_ms, loss_pct


def parse_netsh_wlan(output: str, target_interface: str = "Wi-Fi") -> WifiStats:
    """Parse `netsh wlan show interfaces` output for the target Wi-Fi interface."""
    stats = WifiStats(interface=target_interface)
    blocks = re.split(r"\r?\n\s*\r?\n", output.strip())
    chosen_block = ""

    for block in blocks:
        if "Name" in block and target_interface.lower() in block.lower():
            chosen_block = block
            break
    if not chosen_block and blocks:
        for block in blocks:
            if "State" in block and "Signal" in block:
                chosen_block = block
                break

    if not chosen_block:
        return stats

    for line in chosen_block.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip().lower()
        v = val.strip()
        if k == "name":
            stats.interface = v
        elif k == "state":
            stats.connected = v.lower() == "connected"
        elif k == "ssid":
            stats.ssid = v
        elif k == "band":
            stats.band = v
        elif k == "channel":
            stats.channel = v
        elif k == "signal":
            m = re.search(r"(\d+)", v)
            if m:
                stats.signal_pct = int(m.group(1))
        elif k == "rssi":
            m = re.search(r"(-?\d+)", v)
            if m:
                stats.rssi_dbm = int(m.group(1))
        elif k == "receive rate (mbps)":
            try:
                stats.rx_link_mbps = float(v)
            except ValueError:
                pass
        elif k == "transmit rate (mbps)":
            try:
                stats.tx_link_mbps = float(v)
            except ValueError:
                pass

    return stats


def diagnose_bottleneck(
    ping_ms: float | None,
    gateway_ping_ms: float | None,
    wifi_signal_pct: int | None,
    quality: str,
    thresholds: Thresholds,
) -> str:
    """Identify whether lag originates on the local Wi-Fi/router hop or upstream ISP."""
    if ping_ms is None and gateway_ping_ms is None:
        return "Local Wi-Fi / Router Offline"
    if ping_ms is None:
        return "ISP / Internet Unreachable"
    if quality == "good":
        return "Healthy (Low Hop Latency)"
    if (wifi_signal_pct is not None and wifi_signal_pct <= thresholds.wifi_signal_bad_pct) or (
        gateway_ping_ms is not None and gateway_ping_ms >= 25.0
    ):
        return "Wi-Fi / Router Congestion"
    if gateway_ping_ms is not None and gateway_ping_ms < 15.0 and ping_ms >= thresholds.ping_bad_ms:
        return "ISP / Upstream Lag"
    return "Moderate Link Load"


def classify_quality(
    ping_ms: float | None,
    jitter_ms: float,
    packet_loss_pct: float,
    wifi_signal_pct: int | None,
    thresholds: Thresholds,
) -> tuple[str, str]:
    """Return (quality, reason) where quality is 'good', 'fair', or 'poor'."""
    reasons: list[str] = []

    if ping_ms is None:
        reasons.append("No ping reply (offline or 100% loss)")
    else:
        if ping_ms >= thresholds.ping_bad_ms:
            reasons.append(f"High ping ({ping_ms:.0f} ms)")
        if jitter_ms >= thresholds.jitter_bad_ms:
            reasons.append(f"High jitter ({jitter_ms:.0f} ms)")

    if packet_loss_pct >= thresholds.packet_loss_bad_pct:
        reasons.append(f"Packet loss ({packet_loss_pct:.0f}%)")

    if wifi_signal_pct is not None and wifi_signal_pct <= thresholds.wifi_signal_bad_pct:
        reasons.append(f"Weak Wi-Fi signal ({wifi_signal_pct}%)")

    if reasons:
        return "poor", "; ".join(reasons)

    is_good = (
        ping_ms is not None
        and ping_ms <= thresholds.ping_good_ms
        and jitter_ms < thresholds.jitter_bad_ms * 0.6
        and packet_loss_pct == 0.0
        and (wifi_signal_pct is None or wifi_signal_pct > thresholds.wifi_signal_bad_pct + 10)
    )
    if is_good:
        return "good", "Stable low-latency connection"

    return "fair", "Moderate latency or signal"


def grade_bufferbloat(delta_ms: float) -> str:
    """Assign a bufferbloat grade (A+ to F) from loaded latency increase."""
    if delta_ms < 5:
        return "A+"
    if delta_ms < 15:
        return "A"
    if delta_ms < 35:
        return "B"
    if delta_ms < 75:
        return "C"
    if delta_ms < 150:
        return "D"
    return "F"


class HealthEvaluator:
    """Applies streak hysteresis so Auto Boost does not flap rapidly."""

    def __init__(self) -> None:
        self.bad_streak = 0
        self.good_streak = 0
        self.auto_boost_active = False

    def update(self, quality: str, thresholds: Thresholds) -> bool:
        if quality == "poor":
            self.bad_streak += 1
            self.good_streak = 0
            if not self.auto_boost_active and self.bad_streak >= thresholds.bad_streak_to_boost:
                self.auto_boost_active = True
        elif quality == "good":
            self.good_streak += 1
            self.bad_streak = 0
            if self.auto_boost_active and self.good_streak >= thresholds.good_streak_to_restore:
                self.auto_boost_active = False
        else:
            self.bad_streak = max(0, self.bad_streak - 1)
            self.good_streak = 0

        return self.auto_boost_active

    def reset(self) -> None:
        self.bad_streak = 0
        self.good_streak = 0
        self.auto_boost_active = False


class ConnectionMonitor:
    """Collects internet + gateway ping, jitter, loss, Wi-Fi radio metrics, and throughput."""

    def __init__(self, wifi_interface: str = "Wi-Fi", targets: list[str] | None = None) -> None:
        self.wifi_interface = wifi_interface
        self.targets = targets or ["1.1.1.1", "8.8.8.8"]
        self._last_counters: tuple[float, int, int] | None = None
        self._cached_gateway: tuple[float, str] = (0.0, "")

    def _run_ping(self, target: str, count: int = 3, timeout_ms: int = 900) -> tuple[float | None, float, float]:
        try:
            proc = subprocess.run(
                ["ping", "-n", str(count), "-w", str(timeout_ms), target],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=_CREATE_NO_WINDOW,
            )
            return parse_ping_output(proc.stdout, sent_count=count)
        except (subprocess.SubprocessError, OSError):
            return None, 0.0, 100.0

    def _get_gateway_ip(self) -> str:
        now = time.monotonic()
        if self._cached_gateway[1] and (now - self._cached_gateway[0]) < 30.0:
            return self._cached_gateway[1]
        try:
            ps = (
                f"(Get-NetRoute -DestinationPrefix '0.0.0.0/0' -InterfaceAlias '{self.wifi_interface}' "
                f"-ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1).NextHop"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=_CREATE_NO_WINDOW,
            )
            gw = proc.stdout.strip()
            if gw and re.match(r"^\d+\.\d+\.\d+\.\d+$", gw):
                self._cached_gateway = (now, gw)
                return gw
        except (subprocess.SubprocessError, OSError):
            pass
        return self._cached_gateway[1]

    def _read_wifi_stats(self) -> WifiStats:
        try:
            proc = subprocess.run(
                ["netsh", "wlan", "show", "interfaces"],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=_CREATE_NO_WINDOW,
            )
            return parse_netsh_wlan(proc.stdout, self.wifi_interface)
        except (subprocess.SubprocessError, OSError):
            return WifiStats(interface=self.wifi_interface)

    def _read_throughput_mbps(self) -> tuple[float, float]:
        now = time.monotonic()
        counters = psutil.net_io_counters(pernic=True)
        nic = counters.get(self.wifi_interface)
        if nic is None:
            nic = psutil.net_io_counters()

        if self._last_counters is None:
            self._last_counters = (now, nic.bytes_recv, nic.bytes_sent)
            return 0.0, 0.0

        prev_t, prev_rx, prev_tx = self._last_counters
        dt = max(0.1, now - prev_t)
        rx_mbps = round(max(0, nic.bytes_recv - prev_rx) * 8 / (dt * 1_000_000), 2)
        tx_mbps = round(max(0, nic.bytes_sent - prev_tx) * 8 / (dt * 1_000_000), 2)
        self._last_counters = (now, nic.bytes_recv, nic.bytes_sent)
        return rx_mbps, tx_mbps

    def sample(self, thresholds: Thresholds) -> NetworkSample:
        gateway_ip = self._get_gateway_ip()

        def _probe_internet() -> tuple[float | None, float, float]:
            for target in self.targets:
                p, j, l = self._run_ping(target, count=3, timeout_ms=850)
                if p is not None:
                    return p, j, l
            return None, 0.0, 100.0

        def _probe_gateway() -> float | None:
            if not gateway_ip:
                return None
            p, _, _ = self._run_ping(gateway_ip, count=2, timeout_ms=500)
            return p

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_net = pool.submit(_probe_internet)
            f_gw = pool.submit(_probe_gateway)
            best_ping, best_jitter, best_loss = f_net.result()
            gw_ping = f_gw.result()

        wifi = self._read_wifi_stats()
        rx_mbps, tx_mbps = self._read_throughput_mbps()
        sig = wifi.signal_pct if wifi.connected else 0

        quality, reason = classify_quality(best_ping, best_jitter, best_loss, sig, thresholds)
        bottleneck = diagnose_bottleneck(best_ping, gw_ping, sig, quality, thresholds)

        return NetworkSample(
            timestamp=time.time(),
            ping_ms=best_ping,
            gateway_ip=gateway_ip,
            gateway_ping_ms=gw_ping,
            jitter_ms=best_jitter,
            packet_loss_pct=best_loss,
            rx_mbps=rx_mbps,
            tx_mbps=tx_mbps,
            wifi=wifi,
            quality=quality,
            bottleneck=bottleneck,
            reason=reason,
        )

    def run_speed_check(self, download_bytes: int = 6_000_000) -> dict[str, Any]:
        """Measure download throughput + idle vs loaded ping (bufferbloat grade)."""
        target = self.targets[0] if self.targets else "1.1.1.1"
        idle_ping, _, _ = self._run_ping(target, count=3, timeout_ms=900)

        url = f"https://speed.cloudflare.com/__down?bytes={download_bytes}"
        loaded_pings: list[float] = []
        stop_ping = False

        def _loaded_probe() -> None:
            while not stop_ping:
                p, _, _ = self._run_ping(target, count=1, timeout_ms=900)
                if p is not None:
                    loaded_pings.append(p)
                time.sleep(0.25)

        start = time.perf_counter()
        total = 0
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(_loaded_probe)
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "WiFiBoostGuard/2.0"})
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        while True:
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            total += len(chunk)
                finally:
                    stop_ping = True
                    fut.result(timeout=3)

            elapsed = max(0.01, time.perf_counter() - start)
            mbps = round((total * 8) / (elapsed * 1_000_000), 2)
            if math.isnan(mbps):
                mbps = 0.0

            loaded_avg = round(sum(loaded_pings) / len(loaded_pings), 1) if loaded_pings else idle_ping
            delta = (
                round(max(0.0, loaded_avg - idle_ping), 1)
                if (idle_ping is not None and loaded_avg is not None)
                else 0.0
            )
            return {
                "ok": True,
                "download_mbps": mbps,
                "bytes": total,
                "elapsed_sec": round(elapsed, 2),
                "idle_ping_ms": idle_ping,
                "loaded_ping_ms": loaded_avg,
                "bloat_delta_ms": delta,
                "bufferbloat_grade": grade_bufferbloat(delta),
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "download_mbps": 0.0}

    @staticmethod
    def benchmark_dns() -> list[dict[str, Any]]:
        """Measure actual UDP DNS query latency across major resolvers."""
        resolvers = [
            ("cloudflare", "Cloudflare", "1.1.1.1"),
            ("google", "Google", "8.8.8.8"),
            ("quad9", "Quad9", "9.9.9.9"),
            ("opendns", "OpenDNS", "208.67.222.222"),
        ]
        query_id = b"\xab\xcd"
        header = query_id + struct.pack(">HHHHH", 0x0100, 1, 0, 0, 0)
        qname = b"\x0a" + b"cloudflare" + b"\x03" + b"com" + b"\x00"
        packet = header + qname + struct.pack(">HH", 1, 1)

        results: list[dict[str, Any]] = []
        for preset, label, ip in resolvers:
            latencies: list[float] = []
            for _ in range(2):
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.settimeout(1.2)
                t0 = time.perf_counter()
                try:
                    sock.sendto(packet, (ip, 53))
                    sock.recvfrom(512)
                    latencies.append((time.perf_counter() - t0) * 1000.0)
                except OSError:
                    pass
                finally:
                    sock.close()
            avg = round(sum(latencies) / len(latencies), 1) if latencies else None
            results.append({"preset": preset, "label": label, "ip": ip, "latency_ms": avg})

        results.sort(key=lambda r: r["latency_ms"] if r["latency_ms"] is not None else 9999.0)
        return results
