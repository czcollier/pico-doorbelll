# Lightweight Firestore REST + NTP sync client for Pico Doorbell nodes.
#
# Uses capability-token Firestore REST endpoints (same security model as `pico-wifi-ota`)
# so Pico W runs on standard MicroPython without RSA/JWT custom firmware.

import gc
import json
import time

try:
    import urequests as requests
except ImportError:
    requests = None

try:
    import ntptime
except ImportError:
    ntptime = None

_RUNTIME_CONFIG_FILE = "runtime_config.json"
_CMD_STATE_FILE = "cmd_state.json"

# MicroPython RP2040 uses 1970 epoch on recent builds, 2000-01-01 on older builds.
_EPOCH_OFFSET = 946684800 if time.gmtime(0)[0] == 2000 else 0
_NTP_SYNC_INTERVAL_MS = 6 * 3600 * 1000  # 6 hours


DEFAULT_RUNTIME_CONFIG = {
    # Striker rotary ringer chime parameters (defaults synced with bf4aa7e real-world tuning)
    "pulseOnMs": 50,
    "strikeDelayMs": 50,
    "strikeDecMs": 2,
    "minStrikeDelayMs": 20,
    "strikesPerBurst": 10,
    "burstCount": 2,
    "burstPauseMs": 500,
    "spinDownStrikes": 0,
    "spinDownIncMs": 20,
    "muted": False,
    # Quiet hours (local time computed via utcOffsetMin)
    "quietHoursEnabled": False,
    "quietStartHour": 22,
    "quietStartMinute": 0,
    "quietEndHour": 7,
    "quietEndMinute": 0,
    "utcOffsetMin": -480,  # Default US Pacific Standard Time (-8h)
    # Sensor & LAN UDP parameters
    "strikerIp": "192.168.86.175",
    "udpPort": 5005,
    "udpRetries": 6,
    "udpAckTimeoutMs": 80,
    "ringResetMs": 500,
    "startupTestRing": False,
    # Cloud sync intervals
    "configPollIntervalMs": 15000,
    "heartbeatIntervalMs": 60000,
}


def now_unix_sec():
    return int(time.time()) + _EPOCH_OFFSET


def now_unix_ms():
    return now_unix_sec() * 1000


def to_fs_value(val):
    """Convert a Python value into a Firestore REST Value object."""
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, str):
        return {"stringValue": val}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {str(k): to_fs_value(v) for k, v in val.items()}}}
    if isinstance(val, (list, tuple)):
        return {"arrayValue": {"values": [to_fs_value(v) for v in val]}}
    return {"stringValue": str(val)}


def from_fs_value(entry):
    """Convert a Firestore REST Value object into a native Python value."""
    if not isinstance(entry, dict):
        return None
    if "nullValue" in entry:
        return None
    if "booleanValue" in entry:
        return bool(entry["booleanValue"])
    if "integerValue" in entry:
        try:
            return int(entry["integerValue"])
        except ValueError:
            return 0
    if "doubleValue" in entry:
        try:
            return float(entry["doubleValue"])
        except ValueError:
            return 0.0
    if "stringValue" in entry:
        return str(entry["stringValue"])
    if "mapValue" in entry:
        raw = entry["mapValue"].get("fields") or {}
        return {k: from_fs_value(v) for k, v in raw.items()}
    if "arrayValue" in entry:
        raw = entry["arrayValue"].get("values") or []
        return [from_fs_value(v) for v in raw]
    return None


def decode_fs_document(doc_json):
    if not isinstance(doc_json, dict):
        return None
    fields = doc_json.get("fields")
    if not isinstance(fields, dict):
        return None
    return {k: from_fs_value(v) for k, v in fields.items()}


def encode_fs_document(data):
    return {"fields": {str(k): to_fs_value(v) for k, v in data.items()}}


def _clamp_int(val, lo, hi, default):
    try:
        iv = int(val)
    except Exception:
        return default
    if iv < lo:
        return lo
    if iv > hi:
        return hi
    return iv


def sanitize_runtime_config(raw):
    """Merge untrusted dict with defaults and hardware-safe bounds."""
    cfg = dict(DEFAULT_RUNTIME_CONFIG)
    if not isinstance(raw, dict):
        return cfg

    # Solenoid pulse bounds protect the coil & MOSFET from accidental overheat
    cfg["pulseOnMs"] = _clamp_int(raw.get("pulseOnMs", cfg["pulseOnMs"]), 10, 120, 50)
    cfg["strikeDelayMs"] = _clamp_int(raw.get("strikeDelayMs", cfg["strikeDelayMs"]), 15, 500, 50)
    cfg["strikeDecMs"] = _clamp_int(raw.get("strikeDecMs", cfg["strikeDecMs"]), 0, 100, 2)
    cfg["minStrikeDelayMs"] = _clamp_int(raw.get("minStrikeDelayMs", cfg["minStrikeDelayMs"]), 15, 300, 20)
    cfg["strikesPerBurst"] = _clamp_int(raw.get("strikesPerBurst", cfg["strikesPerBurst"]), 1, 15, 10)
    cfg["burstCount"] = _clamp_int(raw.get("burstCount", cfg["burstCount"]), 1, 5, 2)
    cfg["burstPauseMs"] = _clamp_int(raw.get("burstPauseMs", cfg["burstPauseMs"]), 100, 3000, 500)
    cfg["spinDownStrikes"] = _clamp_int(raw.get("spinDownStrikes", cfg["spinDownStrikes"]), 0, 5, 0)
    cfg["spinDownIncMs"] = _clamp_int(raw.get("spinDownIncMs", cfg["spinDownIncMs"]), 0, 150, 20)
    cfg["muted"] = bool(raw.get("muted", cfg["muted"]))

    cfg["quietHoursEnabled"] = bool(raw.get("quietHoursEnabled", cfg["quietHoursEnabled"]))
    cfg["quietStartHour"] = _clamp_int(raw.get("quietStartHour", cfg["quietStartHour"]), 0, 23, 22)
    cfg["quietStartMinute"] = _clamp_int(raw.get("quietStartMinute", cfg["quietStartMinute"]), 0, 59, 0)
    cfg["quietEndHour"] = _clamp_int(raw.get("quietEndHour", cfg["quietEndHour"]), 0, 23, 7)
    cfg["quietEndMinute"] = _clamp_int(raw.get("quietEndMinute", cfg["quietEndMinute"]), 0, 59, 0)
    cfg["utcOffsetMin"] = _clamp_int(raw.get("utcOffsetMin", cfg["utcOffsetMin"]), -720, 840, -480)

    ip = str(raw.get("strikerIp", cfg["strikerIp"]) or "").strip()
    if ip and len(ip) <= 45:
        cfg["strikerIp"] = ip
    cfg["udpPort"] = _clamp_int(raw.get("udpPort", cfg["udpPort"]), 1024, 65535, 5005)
    cfg["udpRetries"] = _clamp_int(raw.get("udpRetries", cfg["udpRetries"]), 1, 15, 6)
    cfg["udpAckTimeoutMs"] = _clamp_int(raw.get("udpAckTimeoutMs", cfg["udpAckTimeoutMs"]), 20, 500, 80)
    cfg["ringResetMs"] = _clamp_int(raw.get("ringResetMs", cfg["ringResetMs"]), 100, 5000, 500)
    cfg["startupTestRing"] = bool(raw.get("startupTestRing", cfg["startupTestRing"]))

    cfg["configPollIntervalMs"] = _clamp_int(
        raw.get("configPollIntervalMs", cfg["configPollIntervalMs"]), 5000, 300000, 15000
    )
    cfg["heartbeatIntervalMs"] = _clamp_int(
        raw.get("heartbeatIntervalMs", cfg["heartbeatIntervalMs"]), 15000, 600000, 60000
    )
    return cfg


def load_cached_runtime_config():
    try:
        with open(_RUNTIME_CONFIG_FILE, "r") as f:
            return sanitize_runtime_config(json.load(f))
    except Exception:
        return dict(DEFAULT_RUNTIME_CONFIG)


def save_cached_runtime_config(cfg):
    try:
        with open(_RUNTIME_CONFIG_FILE, "w") as f:
            json.dump(cfg, f)
    except Exception as exc:
        print("Cloud: failed caching config:", exc)


def _load_last_command_id():
    try:
        with open(_CMD_STATE_FILE, "r") as f:
            data = json.load(f)
            return int(data.get("lastCommandId", 0))
    except Exception:
        return 0


def _save_last_command_id(cmd_id):
    try:
        with open(_CMD_STATE_FILE, "w") as f:
            json.dump({"lastCommandId": int(cmd_id)}, f)
    except Exception:
        pass


class CloudSync:
    """Manages Firestore config/command polling, node status heartbeats, ring history, and NTP."""

    def __init__(
        self,
        project_id,
        device_token,
        role,
        database_id="(default)",
        config_poll_ms=15000,
        command_poll_ms=5000,
        heartbeat_ms=60000,
    ):
        self.project_id = project_id or ""
        self.device_token = device_token or ""
        self.role = role
        self.database_id = database_id or "(default)"
        self.enabled = bool(
            requests is not None
            and self.project_id
            and self.device_token
            and "PASTE_" not in self.device_token
        )

        self.base_url = (
            "https://firestore.googleapis.com/v1/projects/"
            + self.project_id
            + "/databases/"
            + self.database_id
            + "/documents"
        )

        self.config = load_cached_runtime_config()
        self.config_poll_ms = int(config_poll_ms or self.config["configPollIntervalMs"])
        self.command_poll_ms = int(command_poll_ms)
        self.heartbeat_ms = int(heartbeat_ms or self.config["heartbeatIntervalMs"])

        self.last_config_poll_ms = 0
        self.last_cmd_poll_ms = 0
        self.last_heartbeat_ms = 0
        self.last_ntp_sync_ms = 0
        self.ntp_synced = False
        self.cloud_error = False
        self.last_command_id = _load_last_command_id()
        self.boot_ms = time.ticks_ms()

        if self.enabled:
            print("CloudSync enabled for", role, "on project", self.project_id)

    @classmethod
    def from_wifi_config(cls, wifi_cfg, role):
        if not wifi_cfg:
            return cls("", "", role)
        return cls(
            project_id=wifi_cfg.get("firebase_project_id", ""),
            device_token=wifi_cfg.get("device_token", ""),
            role=role,
            database_id=wifi_cfg.get("firestore_database_id", "(default)"),
            config_poll_ms=wifi_cfg.get("config_poll_interval_ms", 15000),
            command_poll_ms=wifi_cfg.get("command_poll_interval_ms", 5000),
            heartbeat_ms=wifi_cfg.get("heartbeat_interval_ms", 60000),
        )

    def sync_ntp(self, now, wlan, force=False):
        if ntptime is None or wlan is None or not wlan.isconnected():
            return False
        if not force and self.ntp_synced and time.ticks_diff(now, self.last_ntp_sync_ms) < _NTP_SYNC_INTERVAL_MS:
            return False
        if not force and not self.ntp_synced and self.last_ntp_sync_ms != 0 and time.ticks_diff(now, self.last_ntp_sync_ms) < 60000:
            return False

        self.last_ntp_sync_ms = now
        try:
            ntptime.settime()
            self.ntp_synced = True
            print("NTP synced, unix =", now_unix_sec())
            return True
        except Exception as exc:
            print("NTP sync failed:", exc)
            return False

    def _http_get_doc(self, collection, doc_id):
        url = self.base_url + "/" + collection + "/" + doc_id
        gc.collect()
        resp = None
        try:
            resp = requests.get(url, timeout=4)
            if resp.status_code == 404:
                self.cloud_error = False
                return None
            if resp.status_code != 200:
                print("Cloud GET", collection, "HTTP", resp.status_code)
                self.cloud_error = True
                return False
            data = decode_fs_document(resp.json())
            self.cloud_error = False
            return data
        except Exception as exc:
            print("Cloud GET error:", collection, exc)
            self.cloud_error = True
            return False
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass
            gc.collect()

    def _http_patch_doc(self, collection, doc_id, data):
        url = self.base_url + "/" + collection + "/" + doc_id
        body = json.dumps(encode_fs_document(data))
        gc.collect()
        resp = None
        try:
            resp = requests.patch(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                timeout=4,
            )
            ok = 200 <= resp.status_code < 300
            if not ok:
                print("Cloud PATCH", collection, "HTTP", resp.status_code)
            self.cloud_error = not ok
            return ok
        except Exception as exc:
            print("Cloud PATCH error:", collection, exc)
            self.cloud_error = True
            return False
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass
            gc.collect()

    def _http_create_doc(self, collection, data):
        url = self.base_url + "/" + collection
        body = json.dumps(encode_fs_document(data))
        gc.collect()
        resp = None
        try:
            resp = requests.post(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                timeout=4,
            )
            ok = 200 <= resp.status_code < 300
            if not ok:
                print("Cloud POST", collection, "HTTP", resp.status_code)
            self.cloud_error = not ok
            return ok
        except Exception as exc:
            print("Cloud POST error:", collection, exc)
            self.cloud_error = True
            return False
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass
            gc.collect()

    def poll_config(self, now, wlan, force=False):
        if not self.enabled or wlan is None or not wlan.isconnected():
            return False
        if not force and self.last_config_poll_ms != 0 and time.ticks_diff(now, self.last_config_poll_ms) < self.config_poll_ms:
            return False

        self.last_config_poll_ms = now
        remote = self._http_get_doc("doorbellConfig", self.device_token)
        if not isinstance(remote, dict):
            return False

        merged = sanitize_runtime_config(remote)
        if merged != self.config:
            self.config = merged
            self.config_poll_ms = merged["configPollIntervalMs"]
            self.heartbeat_ms = merged["heartbeatIntervalMs"]
            save_cached_runtime_config(merged)
            print("Cloud: applied updated config")
            return True
        return False

    def poll_commands(self, now, wlan, force=False):
        """Return pending action string ('test_ring' | 'reboot' | 'start_portal') or None."""
        if not self.enabled or wlan is None or not wlan.isconnected():
            return None
        if not force and self.last_cmd_poll_ms != 0 and time.ticks_diff(now, self.last_cmd_poll_ms) < self.command_poll_ms:
            return None

        self.last_cmd_poll_ms = now
        cmd = self._http_get_doc("doorbellCommands", self.device_token)
        if not isinstance(cmd, dict):
            return None

        cmd_id = _clamp_int(cmd.get("commandId", 0), 0, 2147483647, 0)
        action = str(cmd.get("action", "") or "").strip().lower()
        if cmd_id > self.last_command_id and action in ("test_ring", "reboot", "start_portal"):
            self.last_command_id = cmd_id
            _save_last_command_id(cmd_id)
            print("Cloud: received command", cmd_id, action)
            return action
        return None

    def publish_status(
        self,
        now,
        wlan,
        firmware_version=0,
        ring_count=0,
        last_ring_at=0,
        last_ack_ok=True,
        last_ack_latency_ms=0,
        quiet_active=False,
        force=False,
    ):
        if not self.enabled or wlan is None or not wlan.isconnected():
            return False
        if not force and self.last_heartbeat_ms != 0 and time.ticks_diff(now, self.last_heartbeat_ms) < self.heartbeat_ms:
            return False

        self.last_heartbeat_ms = now
        ip = ""
        ssid = ""
        rssi = 0
        try:
            ip = str(wlan.ifconfig()[0])
        except Exception:
            pass
        try:
            ssid = str(wlan.config("essid"))
        except Exception:
            pass
        try:
            rssi = int(wlan.status("rssi"))
        except Exception:
            pass

        uptime_sec = max(0, time.ticks_diff(now, self.boot_ms) // 1000)
        payload = {
            "role": self.role,
            "ip": ip[:45],
            "ssid": ssid[:64],
            "rssi": rssi,
            "uptimeSec": uptime_sec,
            "firmwareVersion": int(firmware_version),
            "ringCount": int(ring_count),
            "lastRingAt": int(last_ring_at),
            "lastAckOk": bool(last_ack_ok),
            "lastAckLatencyMs": int(last_ack_latency_ms),
            "lastCommandId": int(self.last_command_id),
            "muted": bool(self.config.get("muted", False)),
            "quietActive": bool(quiet_active),
            "ntpSynced": bool(self.ntp_synced),
            "updatedAt": now_unix_ms() if self.ntp_synced else 0,
        }
        return self._http_patch_doc("doorbellStatus", self.device_token, payload)

    def log_ring_event(self, wlan, source, acked=True, attempts=1, latency_ms=0, suppressed_reason=""):
        if not self.enabled or wlan is None or not wlan.isconnected():
            return False
        payload = {
            "deviceToken": self.device_token,
            "role": self.role,
            "source": str(source)[:32],
            "acked": bool(acked),
            "attempts": _clamp_int(attempts, 0, 20, 1),
            "latencyMs": _clamp_int(latency_ms, 0, 60000, 0),
            "suppressedReason": str(suppressed_reason)[:32],
            "timestamp": now_unix_ms() if self.ntp_synced else 0,
        }
        return self._http_create_doc("ringEvents", payload)
