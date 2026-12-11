<p align="left">
  <img src="assets/images/app-icon.webp" alt="Wi-Fi Boost Guard Icon" width="76" />
</p>

# Wi-Fi Boost Guard

> **Adaptive Windows 11 network monitor, dual-hop diagnostics suite, and reversible traffic prioritizer for unstable or congested Wi-Fi connections.**

**Live Preview:** https://wifi-booster.vercel.app

[![Live Site](https://img.shields.io/badge/Live%20Preview-wifi--booster.vercel.app-000000?style=flat-square)](https://wifi-booster.vercel.app)
![Platform](https://img.shields.io/badge/Platform-Windows%2011%20%2F%2010-000000?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.13-000000?style=flat-square)
![Reversible](https://img.shields.io/badge/System%20Changes-100%25%20Reversible-000000?style=flat-square)
![Tests](https://img.shields.io/badge/Tests-10%20Passing-000000?style=flat-square)

When your Wi-Fi connection drops in quality—high ping, jitter spikes, packet loss, or weak signal—background Windows services, cloud syncs, and updaters quietly compete for your remaining bandwidth. **Wi-Fi Boost Guard** monitors your connection continuously, pinpoints whether latency originates at your local router or upstream ISP, and automatically funnels system and network priority to your active game, video call, or stream.

Every single OS tweak is **snapshotted before modification and cleanly restored** when your connection stabilizes, when switching to Normal mode, or on exit.

---

## Core Capabilities

### 1. Dual-Hop Bottleneck Diagnostics
Instead of guessing why a match or call lags, the monitor probes **both hops in parallel** on every cycle:
- **Router Hop (`gateway_ping_ms`)**: Auto-discovers your Wi-Fi default gateway and measures local wireless/router latency.
- **Internet Hop (`ping_ms`, `jitter_ms`, `packet_loss_pct`)**: Probes external targets (`1.1.1.1`, `8.8.8.8`) alongside live `netsh wlan` signal/link rate and `psutil` adapter throughput.
- **Instant Diagnosis**: Separates **Wi-Fi / Router Congestion** from **ISP / Upstream Lag**.

### 2. Streak Hysteresis (No Rapid Flapping)
Borderline Wi-Fi fluctuates constantly. `HealthEvaluator` requires consecutive poor checks (`bad_streak_to_boost: 2`) before engaging Boost Mode, and consecutive healthy checks (`good_streak_to_restore: 4`) before restoring normal state.

### 3. Automatic App & Socket Classification
- **Gaming**: Detects running games (`cs2.exe`, `VALORANT-Win64-Shipping.exe`, `GTA5.exe`, `r5apex.exe`, `Minecraft.exe`, etc.) and tags traffic with **DSCP 46 (Expedited Forwarding)**.
- **Video & Calls**: Prioritizes `zoom.exe`, `Teams.exe`, `Discord.exe`, `obs64.exe`, media players, and active foreground browsers with **DSCP 34 (Assured Forwarding)**.
- **Live Socket Inspector**: Tracks active **TCP / UDP socket counts** per running process and provides one-click `Game`, `Video`, `Safe` (Whitelist), and `Block` / `Unblock` controls.
- **Anti-Lockout Safeguards**: Keeps game launchers, anti-cheat (`steam.exe`, `RiotClientServices.exe`, `vgc.exe`), active foreground apps, and Windows system binaries protected.

### 4. Three Aggressiveness Modes
| Mode | Behavior |
| :--- | :--- |
| **Gentle** | Applies QoS DSCP, CPU priorities, pauses background OS services, locks Wi-Fi roaming scans, and tunes TCP/Multimedia settings. No firewall blocking. |
| **Balanced** | Everything in Gentle **plus** outbound Windows Firewall blocks (`WiFiBoostGuard` rule group) for detected & manually blocked background hogs. |
| **Strict Lockdown** | Blocks **all** non-whitelisted third-party background networked apps while protecting active games, video apps, browsers, and core Windows processes. |

---

## Ten Reversible Windows Subsystems

| Subsystem | Action During Boost | Restoration on Recovery / Exit |
| :--- | :--- | :--- |
| **Firewall Hog Blocking** | Creates outbound block rules in group `WiFiBoostGuard` | Removes entire `WiFiBoostGuard` rule group |
| **QoS DSCP Tagging** | Creates `WiFiBoostGuard_*` policies (DSCP `46` / `34`) | Removes all `WiFiBoostGuard_*` policies |
| **Background OS Services** | Stops running `BITS`, `wuauserv`, `DoSvc` | Restarts only services that were running before Boost |
| **Wi-Fi Roaming Scan Lock** | `netsh wlan set autoconfig enabled=no` | Restores `enabled=yes` (also checked on startup) |
| **Wi-Fi Power Plan** | Sets Wireless Adapter power index to `0` (Max Performance) | Restores Medium Power Saving (`2`) |
| **Process CPU Priority** | Elevates foreground app (`ABOVE_NORMAL`), lowers hogs (`IDLE`) | Restores exact original `nice()` priority per PID |
| **Multimedia Throttling** | Sets `NetworkThrottlingIndex = 0xffffffff` & `SystemResponsiveness = 10` | Restores exact snapshotted registry DWORD values |
| **TCP Low-Latency Stack** | Disables Receive Segment Coalescing (`rsc=disabled`) | Restores snapshotted `rsc` state |
| **TCP Anti-Bufferbloat** | Optional `autotuninglevel=highlyrestricted` on congested links | Restores original `autotuninglevel` |
| **Smart Fast DNS** | Switches IPv4 DNS to chosen preset + flushes DNS cache | Restores original static or DHCP DNS configuration |

---

## Architecture

```text
+-----------------------+     +------------------------+
|   ConnectionMonitor   |     |    TrafficDetector     |
|  Gateway + Net Ping   |     |  Foreground Window     |
|  netsh wlan + psutil  |     |  TCP/UDP Socket Counts |
+-----------+-----------+     +-----------+------------+
            |                             |
            +--------------+--------------+
                           v
               +-----------------------+
               | BoostGuardController  |
               |  Hysteresis + Modes   |
               +-----------+-----------+
                           |
        +------------------+------------------+
        v                  v                  v
+---------------+  +---------------+  +---------------+
|  BoostEngine  |  |   Tray App    |  | Web Dashboard |
| Firewall/QoS  |  |   (pystray)   |  |   (aiohttp)   |
| TCP/DNS/Wi-Fi |  | Quick Switch  |  | 127.0.0.1:8765|
+---------------+  +---------------+  +---------------+
```

---

## Quick Start

### 1. Double-Click Launcher (Recommended)
Open the project folder and double-click **`Start-WiFiBoost.bat`**:
- Requests Administrator privileges via UAC (required for Firewall, QoS, services, TCP, DNS, and Wi-Fi scan controls).
- Automatically closes any stale instance listening on port `8765`.
- Launches the system tray icon and opens the local web interface at **`http://127.0.0.1:8765`**.

### 2. Run From Terminal
```powershell
python -m venv --system-site-packages .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m wifi_boost.app --open-dashboard
```

### CLI Options
```text
--no-tray           Run headless without the Windows system tray icon
--open-dashboard    Open http://127.0.0.1:8765 in the default browser on startup
--port <int>        Override the dashboard HTTP port (default: 8765)
--dry-run           Simulate all system boost actions without modifying Windows
```

---

## Diagnostics & HTTP API

All controls are exposed over local HTTP on `127.0.0.1:8765`:

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/api/state` | `GET` | Live sample, history, latency percentiles (`min`/`avg`/`p95`/`max`), detected sockets, boost status |
| `/api/mode` | `POST` | Switch mode (`auto`, `gaming`, `video`, `normal`) |
| `/api/aggressiveness` | `POST` | Switch level (`gentle`, `balanced`, `strict`) |
| `/api/boost_options` | `POST` | Toggle any of the 10 Windows subsystems live |
| `/api/thresholds` | `POST` | Update ping/jitter/loss/signal thresholds and streak counts |
| `/api/apps/quick` | `POST` | Reassign any detected process (`gaming`, `video`, `whitelist`, `block`, `unblock`) |
| `/api/speedcheck` | `POST` | Run download throughput + idle-vs-loaded **Bufferbloat Grade (`A+`–`F`)** |
| `/api/dns/benchmark` | `POST` | Measure raw UDP port 53 latency across Cloudflare, Google, Quad9, and OpenDNS |
| `/api/dns/config` | `POST` | Save or apply DNS preset / custom servers |
| `/api/dns/flush` | `POST` | Flush Windows DNS resolver cache |
| `/api/export.csv` | `GET` | Download recorded dual-hop telemetry as CSV |
| `/api/restore` | `POST` | Emergency restore all Windows settings and switch to `normal` |

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
Tests run `BoostEngine` with `dry_run=True` so local host Firewall, QoS, and TCP settings are never modified during test execution.

---

## Project Layout

```text
wifi-boost-guard/
├── assets/                 # Editorial scroll-story web UI & compressed WebP media
├── tests/                  # Unit & local HTTP API integration tests
├── wifi_boost/             # Monitor, detector, Windows boost engine, tray, server
├── config.json             # Thresholds, app lists, DNS presets, subsystem toggles
├── requirements.txt        # psutil, pystray, pillow, aiohttp
└── Start-WiFiBoost.bat     # Elevated Windows launcher with stale-instance cleanup
```

> **Scope Note:** Wi-Fi Boost Guard optimizes traffic prioritization, system scheduling, and background bandwidth usage **on your Windows laptop**. It does not throttle external phones or devices sharing your router (that requires router-level QoS).
