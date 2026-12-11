# Wi-Fi Boost Guard — Pro Command Center

Adaptive Windows 11 network monitor, diagnostics suite, and traffic prioritizer for low or unstable internet connections.

## Pro Capabilities
- **Dual-Hop Diagnostics**: Probes both your **Wi-Fi Router Gateway** and **Internet targets (`1.1.1.1`, `8.8.8.8`)** simultaneously to pinpoint whether lag is **Wi-Fi / Router Congestion** or **ISP / Upstream Lag**.
- **Speed + Bufferbloat Test**: Measures download speed alongside idle vs loaded ping and grades bufferbloat from **A+ to F**.
- **3 Aggressiveness Levels**:
  - `Gentle`: QoS DSCP, CPU priorities, background service pausing, Wi-Fi & TCP/multimedia tuning (no firewall blocking).
  - `Balanced`: Gentle + blocks configured & manually blocked background hogs via Windows Firewall.
  - `Strict Lockdown`: Blocks *all* non-whitelisted third-party background networked apps while keeping active games, video apps, browsers, and core Windows services untouched.
- **Advanced Windows Stack Controls** (all snapshotted and cleanly reversed on recovery/exit):
  - Windows Firewall outbound blocks (`WiFiBoostGuard` rule group).
  - QoS DSCP priority (`46` Gaming / `34` Video) + CPU priority adjustments.
  - Pauses background Windows Update / `BITS` / `DoSvc`.
  - Disables Wi-Fi periodic roaming scans (`netsh wlan set autoconfig enabled=no`) and locks Wi-Fi adapter power plan to Maximum Performance.
  - Unlocks Windows Multimedia `NetworkThrottlingIndex` and disables global TCP RSC micro-batching (plus optional anti-bufferbloat TCP auto-tuning cap).
  - Smart DNS switcher & live UDP DNS benchmark (`Cloudflare`, `Google`, `Quad9`, `OpenDNS`, or custom).
- **Live Socket Inspector & CSV Telemetry Export**: Inspect active TCP/UDP sockets per app with one-click `Game` / `Video` / `Safe` / `Block` buttons, plus CSV latency export.

## How to Run
- Double-click **`Start-WiFiBoost.bat`** in `Downloads\wifi-boost-guard` (requests Administrator elevation for full Firewall, QoS, TCP, DNS, and Wi-Fi controls, opens the tray icon and dashboard at `http://127.0.0.1:8765`).
