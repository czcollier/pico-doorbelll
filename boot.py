# Multi-File MicroPython OTA Boot Guard for Raspberry Pi Pico W / Pico 2 W.
#
# Rollback protocol:
#   - Before rebooting into a newly downloaded OTA bundle, `ota_multi.py` writes
#     `ota_manifest.json` (listing backed-up and newly created files) and `ota_pending`.
#   - On the first boot after OTA, `boot.py` sees `ota_pending` (without `ota_tried`),
#     creates `ota_tried`, and allows MicroPython to execute `main.py`.
#   - Once `main.py` initializes cleanly, it calls `ota_multi.confirm_boot()`, which
#     deletes `ota_pending`, `ota_tried`, `ota_manifest.json`, and `*.bak` files.
#   - If the new firmware crashes or resets before calling `confirm_boot()`, the next
#     boot sees BOTH `ota_pending` and `ota_tried` and atomically restores every
#     backed-up file (and removes any brand-new files from the failed bundle).
#   - Also remains backward-compatible with legacy single-file `main.bak.py` rollback.
import json
import os

_PENDING = "ota_pending"
_TRIED = "ota_tried"
_MANIFEST = "ota_manifest.json"
_MAIN = "main.py"
_LEGACY_BACKUP = "main.bak.py"


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _rollback_manifest():
    try:
        with open(_MANIFEST, "r") as f:
            manifest = json.load(f)
    except Exception:
        return False

    if not isinstance(manifest, dict):
        return False

    backups = manifest.get("backups") or {}
    created = manifest.get("created") or []

    # Remove files newly introduced by the failed OTA bundle
    for fname in created:
        if isinstance(fname, str) and fname and _exists(fname):
            _remove(fname)
            print("OTA boot guard: removed new file", fname)

    # Restore every overwritten file from its backup
    for fname, bak_name in backups.items():
        if isinstance(fname, str) and isinstance(bak_name, str) and _exists(bak_name):
            _remove(fname)
            try:
                os.rename(bak_name, fname)
                print("OTA boot guard: restored", bak_name, "->", fname)
            except OSError as exc:
                print("OTA boot guard: rollback rename failed:", bak_name, exc)

    _remove(_MANIFEST)
    return True


def run_boot_guard():
    if not _exists(_PENDING):
        return False

    if _exists(_TRIED):
        print("OTA boot guard: new firmware failed to confirm, rolling back...")
        restored = _rollback_manifest()
        if not restored and _exists(_LEGACY_BACKUP):
            _remove(_MAIN)
            try:
                os.rename(_LEGACY_BACKUP, _MAIN)
                print("OTA boot guard: restored", _LEGACY_BACKUP, "->", _MAIN)
            except OSError as exc:
                print("OTA boot guard: legacy rollback rename failed:", exc)
        _remove(_PENDING)
        _remove(_TRIED)
        return True

    # First boot attempt with new firmware: arm rollback guard
    try:
        with open(_TRIED, "w") as f:
            f.write("1")
    except OSError:
        pass
    return False


run_boot_guard()
