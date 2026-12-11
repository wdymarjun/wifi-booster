"""Tests for active gaming/video/background-hog/strict-lockdown classification."""

import unittest

from wifi_boost.config import AppConfig
from wifi_boost.detector import classify_processes


class TestDetector(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = AppConfig(
            gaming_apps=["cs2.exe"],
            video_apps=["Discord.exe"],
            browser_apps=["chrome.exe"],
            background_hogs=["OneDrive.exe", "qbittorrent.exe"],
            whitelist_apps=["steam.exe", "svchost.exe"],
        )

    def test_gaming_and_hog_detection(self) -> None:
        procs = [
            {"pid": 100, "name": "cs2.exe", "exe": r"C:\Games\cs2.exe"},
            {"pid": 101, "name": "steam.exe", "exe": r"C:\Steam\steam.exe"},
            {"pid": 102, "name": "OneDrive.exe", "exe": r"C:\OneDrive.exe"},
            {"pid": 103, "name": "chrome.exe", "exe": r"C:\Chrome\chrome.exe"},
        ]
        snap = classify_processes(procs, {100: (2, 2), 102: (3, 0), 103: (1, 0)}, foreground_pid=100, cfg=self.cfg)
        self.assertEqual(snap.recommended_profile, "gaming")
        self.assertEqual([a.name for a in snap.gaming_apps], ["cs2.exe"])
        self.assertEqual([a.name for a in snap.background_hogs], ["OneDrive.exe"])
        self.assertEqual(snap.video_apps, [])

    def test_foreground_browser_triggers_video_profile(self) -> None:
        procs = [
            {"pid": 200, "name": "chrome.exe", "exe": r"C:\Chrome\chrome.exe"},
            {"pid": 201, "name": "qbittorrent.exe", "exe": r"C:\qbit.exe"},
        ]
        snap = classify_processes(procs, {200: (1, 0), 201: (8, 4)}, foreground_pid=200, cfg=self.cfg)
        self.assertEqual(snap.recommended_profile, "video")
        self.assertEqual([a.name for a in snap.video_apps], ["chrome.exe"])
        self.assertEqual([a.name for a in snap.background_hogs], ["qbittorrent.exe"])

    def test_strict_lockdown_blocks_non_whitelisted_third_party_apps(self) -> None:
        self.cfg.aggressiveness = "strict"
        procs = [
            {"pid": 300, "name": "cs2.exe", "exe": r"C:\Games\cs2.exe"},
            {"pid": 301, "name": "RandomUpdater.exe", "exe": r"C:\Program Files\App\RandomUpdater.exe"},
            {"pid": 302, "name": "svchost.exe", "exe": r"C:\Windows\System32\svchost.exe"},
            {"pid": 303, "name": "chrome.exe", "exe": r"C:\Chrome\chrome.exe"},
        ]
        snap = classify_processes(procs, {300: (1, 3), 301: (2, 0), 302: (4, 0), 303: (1, 0)}, foreground_pid=300, cfg=self.cfg)
        self.assertEqual([a.name for a in snap.background_hogs], ["RandomUpdater.exe"])


if __name__ == "__main__":
    unittest.main()
