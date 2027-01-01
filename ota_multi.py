# Multi-File Firestore OTA Updater for MicroPython (Pico W / Pico 2 W).
#
# Extends the `pico-wifi-ota` capability-token Firestore OTA pattern so a single
# `deviceFirmware/{deviceToken}` document can atomically update multiple `.py`
# modules (e.g. `main.py`, `striker_node.py`, `sensor_node.py`, `cloud_sync.py`,
# `ota_multi.py`) with per-file SHA-256 verification, compile-time syntax checks,
# and full multi-file rollback coordinated with `boot.py`.
#
# Supported Firestore document formats at `deviceFirmware/{deviceToken}`:
#   1. Multi-file bundle (preferred):
#      {
#        ownerUid: string,
#        version: int,
#        bundleSha256: string (64-char hex, optional),
#        files: {
#          "main.py": { code: string, sha256: string },
#          "striker_node.py": { code: string, sha256: string }
#        },
#        updatedAt: int
#      }
#   2. Legacy single-file format (pico-wifi-ota compatible):
#      { ownerUid, version, sha256, filename, code, updatedAt }

import binascii
import gc
import hashlib
import json
import os
import time

try:
    import machine
except ImportError:
    machine = None

try:
    import urequests as requests
except ImportError:
    requests = None

_PENDING_FLAG = "ota_pending"
_TRIED_FLAG = "ota_tried"
_MANIFEST_FILE = "ota_manifest.json"
_STATE_FILE = "ota_state.json"
_PROTECTED_FILES = ("boot.py", "wifi.json", "settings.json", "secrets.py")


def _remove_silent(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _sha256_hex(data_bytes):
    digest = hashlib.sha256(data_bytes).digest()
    return binascii.hexlify(digest).decode("ascii").lower()


def is_safe_firmware_filename(name):
    """Allow only clean top-level `.py` module names (never protected files or paths)."""
    if not isinstance(name, str):
        return False
    if len(name) < 4 or len(name) > 64:
        return False
    if not name.endswith(".py"):
        return False
    if "/" in name or "\\" in name or ".." in name or name.startswith("."):
        return False
    if name in _PROTECTED_FILES:
        return False
    for ch in name:
        if not (ch.isalnum() or ch in ("_", "-", ".")):
            return False
    return True


def confirm_boot():
    """Clear multi-file OTA rollback markers and backup files once firmware boots cleanly."""
    was_pending = _exists(_PENDING_FLAG) or _exists(_TRIED_FLAG)
    if _exists(_MANIFEST_FILE):
        try:
            with open(_MANIFEST_FILE, "r") as f:
                manifest = json.load(f)
            if isinstance(manifest, dict):
                backups = manifest.get("backups") or {}
                for bak_name in backups.values():
                    if isinstance(bak_name, str):
                        _remove_silent(bak_name)
        except Exception:
            pass
        _remove_silent(_MANIFEST_FILE)

    _remove_silent("main.bak.py")
    _remove_silent(_PENDING_FLAG)
    _remove_silent(_TRIED_FLAG)
    if was_pending:
        print("OTA: new firmware boot confirmed!")


def _load_state():
    try:
        with open(_STATE_FILE, "r") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"version": 0, "sha256": "", "files": []}


def _save_state(version, sha256_str, file_names):
    try:
        with open(_STATE_FILE, "w") as f:
            json.dump(
                {
                    "version": int(version),
                    "sha256": str(sha256_str),
                    "files": list(file_names),
                },
                f,
            )
    except Exception as exc:
        print("OTA: failed saving state:", exc)


def _fs_str(field_map, key, default=""):
    entry = field_map.get(key)
    if isinstance(entry, dict) and "stringValue" in entry:
        return str(entry["stringValue"])
    return default


def _fs_int(field_map, key, default=0):
    entry = field_map.get(key)
    if isinstance(entry, dict):
        if "integerValue" in entry:
            try:
                return int(entry["integerValue"])
            except ValueError:
                return default
        if "doubleValue" in entry:
            try:
                return int(entry["doubleValue"])
            except ValueError:
                return default
    return default


def parse_firmware_document(doc_json):
    """Parse a Firestore REST document JSON into (version, bundle_sha, files_dict).

    Returns `(version, bundle_sha, {filename: {"code": str, "sha256": str}})` or `None`.
    """
    if not isinstance(doc_json, dict):
        return None
    fields = doc_json.get("fields")
    if not isinstance(fields, dict):
        return None

    version = _fs_int(fields, "version", 0)
    if version < 1:
        return None

    bundle_sha = _fs_str(fields, "bundleSha256", "").lower()
    files_out = {}

    files_field = fields.get("files")
    if isinstance(files_field, dict) and isinstance(files_field.get("mapValue"), dict):
        raw_map = files_field["mapValue"].get("fields") or {}
        if isinstance(raw_map, dict):
            for fname, fval in raw_map.items():
                if not is_safe_firmware_filename(fname):
                    print("OTA: rejecting unsafe filename:", fname)
                    return None
                if not isinstance(fval, dict):
                    return None
                # Support either {code, sha256} map or plain stringValue
                if "mapValue" in fval and isinstance(fval["mapValue"], dict):
                    sub = fval["mapValue"].get("fields") or {}
                    code = _fs_str(sub, "code", "")
                    sha = _fs_str(sub, "sha256", "").lower()
                elif "stringValue" in fval:
                    code = str(fval["stringValue"])
                    sha = ""
                else:
                    return None
                if not code:
                    return None
                files_out[fname] = {"code": code, "sha256": sha}

    # Backward-compatible legacy single-file schema
    if not files_out and "code" in fields:
        fname = _fs_str(fields, "filename", "main.py") or "main.py"
        code = _fs_str(fields, "code", "")
        sha = _fs_str(fields, "sha256", "").lower()
        if not is_safe_firmware_filename(fname) or not code:
            return None
        files_out[fname] = {"code": code, "sha256": sha}
        if not bundle_sha:
            bundle_sha = sha

    if not files_out:
        return None

    return (version, bundle_sha, files_out)


def verify_firmware_bundle(files_dict, bundle_sha=""):
    """Verify per-file SHA-256 hashes, optional bundle SHA-256, and Python syntax.

    Returns `(True, computed_bundle_sha)` or `(False, reason_str)`.
    """
    if not files_dict:
        return (False, "empty bundle")

    names = sorted(files_dict.keys())
    manifest_lines = []

    for fname in names:
        if not is_safe_firmware_filename(fname):
            return (False, "unsafe filename: " + str(fname))
        entry = files_dict[fname]
        code = entry.get("code", "")
        expected_sha = str(entry.get("sha256", "")).lower()
        if not code:
            return (False, "empty file: " + fname)

        raw_bytes = code.encode("utf-8")
        actual_sha = _sha256_hex(raw_bytes)
        if expected_sha and actual_sha != expected_sha:
            return (False, "sha256 mismatch for " + fname)

        try:
            compile(code, fname, "exec")
        except Exception as exc:
            return (False, "syntax error in " + fname + ": " + str(exc))

        manifest_lines.append(fname + ":" + actual_sha)
        del raw_bytes
        gc.collect()

    computed_bundle = _sha256_hex(("\n".join(manifest_lines)).encode("utf-8"))
    if bundle_sha and len(names) > 1 and bundle_sha != computed_bundle:
        return (False, "bundleSha256 mismatch")

    return (True, bundle_sha or computed_bundle)


def apply_firmware_bundle(version, bundle_sha, files_dict):
    """Stage, back up, swap, and arm boot.py rollback for all files in `files_dict`."""
    ok, final_sha = verify_firmware_bundle(files_dict, bundle_sha)
    if not ok:
        print("OTA: verification failed:", final_sha)
        return False

    names = sorted(files_dict.keys())
    staged = []

    # Phase 1: Write all `.new` files before touching any live file
    try:
        for fname in names:
            tmp_name = fname + ".new"
            with open(tmp_name, "w") as f:
                f.write(files_dict[fname]["code"])
            staged.append((fname, tmp_name))
            gc.collect()
    except Exception as exc:
        print("OTA: failed staging files:", exc)
        for _, tmp_name in staged:
            _remove_silent(tmp_name)
        return False

    # Phase 2: Build rollback manifest before swapping live files
    backups = {}
    created = []
    for fname in names:
        if _exists(fname):
            backups[fname] = fname + ".bak"
        else:
            created.append(fname)

    try:
        with open(_MANIFEST_FILE, "w") as f:
            json.dump({"version": int(version), "backups": backups, "created": created}, f)
    except Exception as exc:
        print("OTA: failed writing manifest:", exc)
        for _, tmp_name in staged:
            _remove_silent(tmp_name)
        return False

    # Phase 3: Swap live files -> `.bak`, `.new` -> live
    try:
        for fname, tmp_name in staged:
            if fname in backups:
                bak_name = backups[fname]
                _remove_silent(bak_name)
                os.rename(fname, bak_name)
            os.rename(tmp_name, fname)
    except Exception as exc:
        print("OTA: swap error, attempting immediate restore:", exc)
        for fname, bak_name in backups.items():
            if _exists(bak_name):
                _remove_silent(fname)
                try:
                    os.rename(bak_name, fname)
                except OSError:
                    pass
        for fname in created:
            _remove_silent(fname)
        for _, tmp_name in staged:
            _remove_silent(tmp_name)
        _remove_silent(_MANIFEST_FILE)
        return False

    # Phase 4: Arm boot.py rollback guard & record state
    _remove_silent(_TRIED_FLAG)
    with open(_PENDING_FLAG, "w") as f:
        f.write(str(version))
    _save_state(version, final_sha, names)
    print("OTA: staged v" + str(version) + " (" + ", ".join(names) + ")")
    return True


class FirestoreOTA:
    """Polls Firestore `deviceFirmware/{device_token}` and applies safe multi-file OTA updates."""

    def __init__(
        self,
        project_id,
        device_token,
        collection="deviceFirmware",
        database_id="(default)",
        poll_interval_ms=30000,
    ):
        self.enabled = False
        self.url = None
        self.poll_ms = int(poll_interval_ms)
        self.last_poll_ms = 0

        state = _load_state()
        self.current_version = int(state.get("version", 0))
        self.current_sha256 = str(state.get("sha256", "")).lower()

        if requests is None or not project_id or not device_token or "PASTE_" in device_token:
            return

        db_id = database_id or "(default)"
        self.url = (
            "https://firestore.googleapis.com/v1/projects/"
            + project_id
            + "/databases/"
            + db_id
            + "/documents/"
            + collection
            + "/"
            + device_token
        )
        self.enabled = True
        print("OTA: multi-file updater enabled (v" + str(self.current_version) + ")")

    @classmethod
    def from_wifi_config(cls, wifi_cfg, collection="deviceFirmware"):
        if not wifi_cfg:
            return cls("", "", collection=collection)
        return cls(
            project_id=wifi_cfg.get("firebase_project_id", ""),
            device_token=wifi_cfg.get("device_token", ""),
            collection=collection,
            database_id=wifi_cfg.get("firestore_database_id", "(default)"),
            poll_interval_ms=wifi_cfg.get("ota_poll_interval_ms", 30000),
        )

    def poll(self, now, wlan, on_update=None):
        if not self.enabled or wlan is None or not wlan.isconnected():
            return False
        if self.last_poll_ms != 0 and time.ticks_diff(now, self.last_poll_ms) < self.poll_ms:
            return False

        self.last_poll_ms = now
        gc.collect()
        resp = None
        try:
            resp = requests.get(self.url, timeout=6)
            status = resp.status_code
            if status == 404:
                return False
            if status != 200:
                print("OTA: HTTP", status)
                return False
            doc_json = resp.json()
        except Exception as exc:
            print("OTA: poll error:", exc)
            return False
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass
            gc.collect()

        parsed = parse_firmware_document(doc_json)
        del doc_json
        gc.collect()

        if parsed is None:
            return False

        remote_ver, bundle_sha, files_dict = parsed
        if remote_ver <= self.current_version:
            return False
        if bundle_sha and bundle_sha == self.current_sha256:
            self.current_version = remote_ver
            _save_state(remote_ver, bundle_sha, sorted(files_dict.keys()))
            return False

        print("OTA: downloading v" + str(remote_ver) + " (" + str(len(files_dict)) + " files)...")
        if on_update is not None:
            try:
                on_update(True)
            except Exception:
                pass

        applied = apply_firmware_bundle(remote_ver, bundle_sha, files_dict)
        del files_dict
        gc.collect()

        if applied:
            time.sleep_ms(200)
            if machine is not None:
                machine.reset()
            return True

        if on_update is not None:
            try:
                on_update(False)
            except Exception:
                pass
        return False
