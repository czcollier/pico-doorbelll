"""Desktop unit tests for Pico Doorbell firmware modules (rotary chime, quiet hours, multi-file OTA, cloud sync)."""

import hashlib
import os
import tempfile
import time
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Polyfill MicroPython ticks_ms / ticks_diff / sleep_ms on CPython for tests
if not hasattr(time, "ticks_ms"):
    time.ticks_ms = lambda: int(time.monotonic() * 1000)
if not hasattr(time, "ticks_diff"):
    time.ticks_diff = lambda a, b: a - b
if not hasattr(time, "sleep_ms"):
    time.sleep_ms = lambda ms: time.sleep(ms / 1000.0)

import boot  # noqa: E402
import cloud_sync  # noqa: E402
import ota_multi  # noqa: E402
import striker_node  # noqa: E402


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class RotaryChimeAndQuietHoursTest(unittest.TestCase):
    def test_rotary_spin_up_decreases_delay_with_floor(self):
        schedule = striker_node.compute_strike_schedule(
            {
                "pulseOnMs": 45,
                "strikeDelayMs": 90,
                "strikeDecMs": 20,
                "minStrikeDelayMs": 30,
                "strikesPerBurst": 6,
                "spinDownStrikes": 0,
            }
        )
        self.assertEqual(
            schedule,
            [(45, 90), (45, 70), (45, 50), (45, 30), (45, 30), (45, 30)],
        )

    def test_rotary_spin_up_plus_spin_down(self):
        schedule = striker_node.compute_strike_schedule(
            {
                "pulseOnMs": 30,
                "strikeDelayMs": 90,
                "strikeDecMs": 15,
                "minStrikeDelayMs": 30,
                "strikesPerBurst": 4,
                "spinDownStrikes": 2,
                "spinDownIncMs": 20,
            }
        )
        # Spin-up: 90, 75, 60, 45; Spin-down: 65, 85
        self.assertEqual(
            schedule,
            [(30, 90), (30, 75), (30, 60), (30, 45), (30, 65), (30, 85)],
        )

    def test_quiet_hours_overnight_window(self):
        cfg = {
            "quietHoursEnabled": True,
            "quietStartHour": 22,
            "quietStartMinute": 0,
            "quietEndHour": 7,
            "quietEndMinute": 30,
            "utcOffsetMin": 0,
        }
        # Base midnight UTC on 2027-01-01 (1798761600)
        midnight = 1798761600
        self.assertTrue(striker_node.is_quiet_hours_active(midnight + 22 * 3600, cfg, True))
        self.assertTrue(striker_node.is_quiet_hours_active(midnight + 23 * 3600 + 30 * 60, cfg, True))
        self.assertTrue(striker_node.is_quiet_hours_active(midnight + 2 * 3600, cfg, True))
        self.assertTrue(striker_node.is_quiet_hours_active(midnight + 7 * 3600 + 29 * 60, cfg, True))
        self.assertFalse(striker_node.is_quiet_hours_active(midnight + 7 * 3600 + 30 * 60, cfg, True))
        self.assertFalse(striker_node.is_quiet_hours_active(midnight + 14 * 3600, cfg, True))
        # Fail-open if NTP not synced
        self.assertFalse(striker_node.is_quiet_hours_active(midnight + 2 * 3600, cfg, False))

    def test_quiet_hours_same_day_window_with_offset(self):
        cfg = {
            "quietHoursEnabled": True,
            "quietStartHour": 13,
            "quietStartMinute": 0,
            "quietEndHour": 15,
            "quietEndMinute": 0,
            "utcOffsetMin": -480,  # UTC-8
        }
        # 22:00 UTC -> 14:00 local (inside 13:00-15:00)
        midnight = 1798761600
        self.assertTrue(striker_node.is_quiet_hours_active(midnight + 22 * 3600, cfg, True))
        # 20:00 UTC -> 12:00 local (outside)
        self.assertFalse(striker_node.is_quiet_hours_active(midnight + 20 * 3600, cfg, True))


class CloudSyncCodecTest(unittest.TestCase):
    def test_firestore_roundtrip_and_sanitization(self):
        sample = {
            "pulseOnMs": 55,
            "strikeDelayMs": 100,
            "strikeDecMs": 15,
            "muted": True,
            "strikerIp": "192.168.86.175",
            "nested": {"a": 1, "b": ["x", False, None]},
        }
        encoded = cloud_sync.encode_fs_document(sample)
        decoded = cloud_sync.decode_fs_document(encoded)
        self.assertEqual(decoded, sample)

        # Clamping protects solenoid from dangerous pulse durations
        clamped = cloud_sync.sanitize_runtime_config(
            {"pulseOnMs": 9999, "strikesPerBurst": 100, "udpPort": 80}
        )
        self.assertEqual(clamped["pulseOnMs"], 120)
        self.assertEqual(clamped["strikesPerBurst"], 15)
        self.assertEqual(clamped["udpPort"], 1024)


class MultiFileOTATest(unittest.TestCase):
    def test_filename_safety(self):
        self.assertTrue(ota_multi.is_safe_firmware_filename("main.py"))
        self.assertTrue(ota_multi.is_safe_firmware_filename("striker_node.py"))
        self.assertFalse(ota_multi.is_safe_firmware_filename("boot.py"))
        self.assertFalse(ota_multi.is_safe_firmware_filename("wifi.json"))
        self.assertFalse(ota_multi.is_safe_firmware_filename("../evil.py"))
        self.assertFalse(ota_multi.is_safe_firmware_filename("sub/mod.py"))

    def test_parse_multi_file_and_legacy_documents(self):
        main_code = "x = 1\n"
        striker_code = "y = 2\n"
        doc = cloud_sync.encode_fs_document(
            {
                "version": 3,
                "bundleSha256": _sha256(
                    f"main.py:{_sha256(main_code)}\nstriker_node.py:{_sha256(striker_code)}"
                ),
                "files": {
                    "main.py": {"code": main_code, "sha256": _sha256(main_code)},
                    "striker_node.py": {"code": striker_code, "sha256": _sha256(striker_code)},
                },
            }
        )
        parsed = ota_multi.parse_firmware_document(doc)
        self.assertIsNotNone(parsed)
        ver, bsha, files = parsed
        self.assertEqual(ver, 3)
        self.assertEqual(sorted(files.keys()), ["main.py", "striker_node.py"])
        ok, _ = ota_multi.verify_firmware_bundle(files, bsha)
        self.assertTrue(ok)

        # Legacy single-file format
        legacy = cloud_sync.encode_fs_document(
            {"version": 2, "filename": "main.py", "code": main_code, "sha256": _sha256(main_code)}
        )
        parsed_legacy = ota_multi.parse_firmware_document(legacy)
        self.assertIsNotNone(parsed_legacy)
        self.assertEqual(parsed_legacy[0], 2)
        self.assertEqual(list(parsed_legacy[2].keys()), ["main.py"])

    def test_rejects_syntax_error_and_bad_hash(self):
        bad_syntax = {"main.py": {"code": "def broken(:\n", "sha256": _sha256("def broken(:\n")}}
        ok, reason = ota_multi.verify_firmware_bundle(bad_syntax)
        self.assertFalse(ok)
        self.assertIn("syntax error", reason)

        bad_hash = {"main.py": {"code": "x = 1\n", "sha256": "0" * 64}}
        ok, reason = ota_multi.verify_firmware_bundle(bad_hash)
        self.assertFalse(ok)
        self.assertIn("sha256 mismatch", reason)

    def test_multi_file_apply_confirm_and_boot_rollback(self):
        orig_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                Path("main.py").write_text("VER = 'old-main'\n")
                Path("striker_node.py").write_text("VER = 'old-striker'\n")

                new_main = "VER = 'new-main'\n"
                new_striker = "VER = 'new-striker'\n"
                new_helper = "HELPER = True\n"
                files = {
                    "main.py": {"code": new_main, "sha256": _sha256(new_main)},
                    "striker_node.py": {"code": new_striker, "sha256": _sha256(new_striker)},
                    "helper_mod.py": {"code": new_helper, "sha256": _sha256(new_helper)},
                }
                self.assertTrue(ota_multi.apply_firmware_bundle(5, "", files))
                self.assertEqual(Path("main.py").read_text(), new_main)
                self.assertEqual(Path("striker_node.py").read_text(), new_striker)
                self.assertEqual(Path("helper_mod.py").read_text(), new_helper)
                self.assertTrue(Path("ota_pending").exists())
                self.assertFalse(Path("ota_tried").exists())

                # Simulate 1st boot after OTA: boot.py arms `ota_tried`, does not roll back yet
                self.assertFalse(boot.run_boot_guard())
                self.assertTrue(Path("ota_tried").exists())

                # Simulate crash before confirm_boot() -> 2nd boot rolls back ALL files!
                self.assertTrue(boot.run_boot_guard())
                self.assertEqual(Path("main.py").read_text(), "VER = 'old-main'\n")
                self.assertEqual(Path("striker_node.py").read_text(), "VER = 'old-striker'\n")
                self.assertFalse(Path("helper_mod.py").exists())
                self.assertFalse(Path("ota_pending").exists())
                self.assertFalse(Path("ota_tried").exists())
                self.assertFalse(Path("ota_manifest.json").exists())

                # Now apply again and confirm clean boot -> backups removed, new files kept
                self.assertTrue(ota_multi.apply_firmware_bundle(6, "", files))
                self.assertFalse(boot.run_boot_guard())
                ota_multi.confirm_boot()
                self.assertEqual(Path("main.py").read_text(), new_main)
                self.assertEqual(Path("helper_mod.py").read_text(), new_helper)
                self.assertFalse(Path("main.py.bak").exists())
                self.assertFalse(Path("ota_pending").exists())
                self.assertFalse(Path("ota_manifest.json").exists())
            finally:
                os.chdir(orig_cwd)


if __name__ == "__main__":
    unittest.main()
