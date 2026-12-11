"""Tests for BoostEngine dry-run lifecycle and Pro Command Center API endpoints."""

import json
import tempfile
import unittest
import urllib.request
from pathlib import Path

from wifi_boost.app import BoostGuardController
from wifi_boost.boost_engine import BoostEngine
from wifi_boost.config import AppConfig, save_config
from wifi_boost.detector import DetectedApp, DetectionSnapshot


def _post(url: str, payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        return json.loads(resp.read().decode("utf-8"))


class TestBoostEngineAndApi(unittest.TestCase):
    def test_dry_run_apply_and_restore(self) -> None:
        engine = BoostEngine(dry_run=True)
        cfg = AppConfig()
        snap = DetectionSnapshot(
            recommended_profile="gaming",
            gaming_apps=[DetectedApp(name="cs2.exe", pid=999999, exe="", category="gaming")],
        )
        st = engine.apply_boost("gaming", cfg, snap)
        self.assertTrue(st.active)
        self.assertEqual(st.profile, "gaming")
        self.assertEqual(st.boost_activations, 1)
        st2 = engine.restore()
        self.assertFalse(st2.active)
        self.assertEqual(st2.profile, "none")

    def test_controller_and_pro_dashboard_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            save_config(AppConfig(), cfg_path)
            ctrl = BoostGuardController(config_path=cfg_path, dry_run=True, port_override=18766)
            ctrl.dashboard.start()
            try:
                ctrl.run_cycle()
                with urllib.request.urlopen("http://127.0.0.1:18766/", timeout=4) as resp:
                    html = resp.read().decode("utf-8")
                self.assertIn("Your Wi-Fi. Reclaimed.", html)
                self.assertIn("Windows Engine", html)
                self.assertIn("Auto-Boost Flow", html)
                self.assertIn("Reversible Isolation", html)
                self.assertIn("ARJUN SINGH", html)

                for asset_path in (
                    "/assets/styles.css",
                    "/assets/app.js",
                    "/assets/images/hero-network.webp",
                    "/assets/images/pinned-signal.webp",
                    "/assets/images/card-gaming.webp",
                    "/assets/images/card-video.webp",
                    "/assets/images/card-lockdown.webp",
                    "/assets/images/bg-telemetry.webp",
                    "/assets/images/bg-kernel.webp",
                    "/assets/images/bg-sockets.webp",
                    "/assets/images/bg-dns.webp",
                    "/assets/images/app-icon.webp",
                    "/assets/images/app-icon.png",
                    "/assets/images/favicon.ico",
                ):
                    with urllib.request.urlopen(f"http://127.0.0.1:18766{asset_path}", timeout=4) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertGreater(len(resp.read()), 100)

                with urllib.request.urlopen("http://127.0.0.1:18766/api/state", timeout=4) as resp:
                    state = json.loads(resp.read().decode("utf-8"))
                self.assertIn("stats", state)
                self.assertEqual(state["config"]["mode"], "auto")
                self.assertEqual(state["config"]["aggressiveness"], "balanced")

                res_mode = _post("http://127.0.0.1:18766/api/mode", {"mode": "gaming"})
                self.assertTrue(res_mode["ok"])

                res_aggr = _post("http://127.0.0.1:18766/api/aggressiveness", {"level": "strict"})
                self.assertTrue(res_aggr["ok"])
                self.assertEqual(res_aggr["aggressiveness"], "strict")

                res_opts = _post("http://127.0.0.1:18766/api/boost_options", {"tcp_anti_bufferbloat_autotune": True})
                self.assertTrue(res_opts["ok"])

                res_quick = _post("http://127.0.0.1:18766/api/apps/quick", {"app": "FooApp.exe", "action": "block"})
                self.assertTrue(res_quick["ok"])
                self.assertIn("FooApp.exe", ctrl.cfg.manual_blocked_apps)

                res_dns = _post("http://127.0.0.1:18766/api/dns/config", {"preset": "cloudflare", "apply_now": False})
                self.assertTrue(res_dns["ok"])

                ctrl.run_cycle()
                state_after = ctrl.get_state()
                self.assertTrue(state_after["boost"]["active"])
                self.assertEqual(state_after["boost"]["profile"], "gaming")

                with urllib.request.urlopen("http://127.0.0.1:18766/api/export.csv", timeout=4) as resp:
                    csv_body = resp.read().decode("utf-8")
                self.assertIn("gateway_ping_ms", csv_body)

                res_restore = _post("http://127.0.0.1:18766/api/restore", {})
                self.assertTrue(res_restore["ok"])
                self.assertFalse(ctrl.get_state()["boost"]["active"])
            finally:
                ctrl.shutdown()


if __name__ == "__main__":
    unittest.main()
