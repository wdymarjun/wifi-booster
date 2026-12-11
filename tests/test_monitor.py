"""Tests for connection monitoring, parsing, bottleneck diagnosis, and bufferbloat grading."""

import unittest

from wifi_boost.config import Thresholds
from wifi_boost.monitor import (
    HealthEvaluator,
    classify_quality,
    diagnose_bottleneck,
    grade_bufferbloat,
    parse_netsh_wlan,
    parse_ping_output,
)


class TestMonitor(unittest.TestCase):
    def test_parse_ping_output_healthy(self) -> None:
        sample = """
Pinging 1.1.1.1 with 32 bytes of data:
Reply from 1.1.1.1: bytes=32 time=18ms TTL=56
Reply from 1.1.1.1: bytes=32 time=22ms TTL=56
Reply from 1.1.1.1: bytes=32 time=20ms TTL=56

Ping statistics for 1.1.1.1:
    Packets: Sent = 3, Received = 3, Lost = 0 (0% loss),
"""
        avg_ms, jitter_ms, loss_pct = parse_ping_output(sample, sent_count=3)
        self.assertEqual(avg_ms, 20.0)
        self.assertEqual(jitter_ms, 3.0)
        self.assertEqual(loss_pct, 0.0)

    def test_parse_ping_output_timeout(self) -> None:
        sample = """
Request timed out.
Request timed out.
Request timed out.
Ping statistics for 1.1.1.1:
    Packets: Sent = 3, Received = 0, Lost = 3 (100% loss),
"""
        avg_ms, jitter_ms, loss_pct = parse_ping_output(sample, sent_count=3)
        self.assertIsNone(avg_ms)
        self.assertEqual(jitter_ms, 0.0)
        self.assertEqual(loss_pct, 100.0)

    def test_parse_netsh_wlan(self) -> None:
        sample = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    State                  : connected
    SSID                   : HomeNet
    Band                   : 5 GHz
    Channel                : 36
    Receive rate (Mbps)    : 866.7
    Transmit rate (Mbps)   : 780
    Signal                 : 84%
    Rssi                   : -55
"""
        stats = parse_netsh_wlan(sample, "Wi-Fi")
        self.assertTrue(stats.connected)
        self.assertEqual(stats.ssid, "HomeNet")
        self.assertEqual(stats.band, "5 GHz")
        self.assertEqual(stats.channel, "36")
        self.assertEqual(stats.signal_pct, 84)
        self.assertEqual(stats.rssi_dbm, -55)
        self.assertEqual(stats.rx_link_mbps, 866.7)

    def test_classify_quality_and_hysteresis(self) -> None:
        t = Thresholds(ping_bad_ms=85, ping_good_ms=55, bad_streak_to_boost=2, good_streak_to_restore=3)
        q_good, _ = classify_quality(25.0, 4.0, 0.0, 90, t)
        q_poor, _ = classify_quality(120.0, 10.0, 0.0, 80, t)
        self.assertEqual(q_good, "good")
        self.assertEqual(q_poor, "poor")

        ev = HealthEvaluator()
        self.assertFalse(ev.update("poor", t))
        self.assertTrue(ev.update("poor", t))
        self.assertTrue(ev.update("good", t))
        self.assertTrue(ev.update("good", t))
        self.assertFalse(ev.update("good", t))

    def test_bottleneck_and_bufferbloat_grade(self) -> None:
        t = Thresholds(ping_bad_ms=85, wifi_signal_bad_pct=45)
        self.assertEqual(diagnose_bottleneck(110.0, 4.0, 90, "poor", t), "ISP / Upstream Lag")
        self.assertEqual(diagnose_bottleneck(95.0, 42.0, 90, "poor", t), "Wi-Fi / Router Congestion")
        self.assertEqual(grade_bufferbloat(3.0), "A+")
        self.assertEqual(grade_bufferbloat(25.0), "B")
        self.assertEqual(grade_bufferbloat(180.0), "F")


if __name__ == "__main__":
    unittest.main()
