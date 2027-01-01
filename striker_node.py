# Striker Node runtime for Pico Doorbell.
#
# Listens non-blockingly on UDP port 5005 for `RING:<id>` (and bare `RING`),
# immediately replies with `ACK:<id>`, and pulses the solenoid on GP16 using a
# rotary-bell spin-up (and optional spin-down) cadence with Quiet Hours & Mute support.

import socket
import time

try:
    import machine
    from machine import Pin
except ImportError:
    machine = None
    Pin = None

import cloud_sync

SOLENOID_PIN = 16
MAIN_LOOP_SLEEP_MS = 5
WIFI_PM_NO_SLEEP = 0xA11140


def compute_strike_schedule(cfg):
    """Compute a single burst's list of `(on_ms, off_ms)` strike tuples.

    Simulates turning an antique brass rotary doorbell handle:
    - Each strike decreases the inter-strike gap by `strikeDecMs` (spin-up),
      clamped at `minStrikeDelayMs` so extra strikes never go negative.
    - Optional `spinDownStrikes` adds trailing slower strikes (+`spinDownIncMs`
      each) simulating releasing the thumb-turn spring.
    """
    on_ms = max(10, min(120, int(cfg.get("pulseOnMs", 30))))
    start_delay_ms = max(15, min(500, int(cfg.get("strikeDelayMs", 90))))
    dec_ms = max(0, min(100, int(cfg.get("strikeDecMs", 12))))
    min_delay_ms = max(15, min(300, int(cfg.get("minStrikeDelayMs", 25))))
    strikes = max(1, min(15, int(cfg.get("strikesPerBurst", 5))))
    spin_down = max(0, min(5, int(cfg.get("spinDownStrikes", 0))))
    spin_down_inc = max(0, min(150, int(cfg.get("spinDownIncMs", 20))))

    schedule = []
    last_delay = start_delay_ms
    for i in range(strikes):
        delay = max(min_delay_ms, start_delay_ms - i * dec_ms)
        schedule.append((on_ms, delay))
        last_delay = delay

    for j in range(spin_down):
        delay = min(start_delay_ms, last_delay + (j + 1) * spin_down_inc)
        schedule.append((on_ms, delay))

    return schedule


def is_quiet_hours_active(utc_epoch_sec, cfg, ntp_synced=True):
    """Return True if current local time falls inside configured Quiet Hours."""
    if not cfg.get("quietHoursEnabled", False):
        return False
    if not ntp_synced or utc_epoch_sec < 1700000000:
        # Fail open (allow ringing) if wall clock has not synced yet
        return False

    offset_min = int(cfg.get("utcOffsetMin", -480))
    local_sec = int(utc_epoch_sec) + offset_min * 60
    minute_of_day = (local_sec // 60) % 1440

    start_min = int(cfg.get("quietStartHour", 22)) * 60 + int(cfg.get("quietStartMinute", 0))
    end_min = int(cfg.get("quietEndHour", 7)) * 60 + int(cfg.get("quietEndMinute", 0))

    if start_min == end_min:
        return False
    if start_min < end_min:
        return start_min <= minute_of_day < end_min
    # Overnight window (e.g., 22:00 -> 07:00)
    return minute_of_day >= start_min or minute_of_day < end_min


def _open_udp_socket(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", int(port)))
    sock.setblocking(False)
    print("Striker node listening on UDP port", port)
    return sock


def ring_chime(solenoid, cfg):
    """Strike the antique brass bell using rotary-ringer spin-up bursts."""
    schedule = compute_strike_schedule(cfg)
    burst_count = max(1, min(5, int(cfg.get("burstCount", 2))))
    burst_pause_ms = max(100, min(3000, int(cfg.get("burstPauseMs", 500))))

    print("Ringing chime:", burst_count, "bursts x", len(schedule), "strikes")
    try:
        for b in range(burst_count):
            for idx, (on_ms, off_ms) in enumerate(schedule):
                solenoid.value(1)
                time.sleep_ms(on_ms)
                solenoid.value(0)
                if idx < len(schedule) - 1:
                    time.sleep_ms(off_ms)
            if b < burst_count - 1:
                time.sleep_ms(burst_pause_ms)
    finally:
        # Always guarantee solenoid is de-energized even on exception
        solenoid.value(0)
    print("Finished ringing.")


def _disable_wifi_sleep(wlan):
    try:
        wlan.config(pm=WIFI_PM_NO_SLEEP)
    except Exception:
        pass


def main_loop(wifi_mgr, ota_updater, cloud, led, setup_btn=None, solenoid=None):
    if solenoid is None:
        solenoid = Pin(SOLENOID_PIN, Pin.OUT, value=0)
    else:
        solenoid.value(0)

    active_port = int(cloud.config.get("udpPort", 5005))
    sock = _open_udp_socket(active_port)

    last_ring_id = None
    ring_count = 0
    last_ring_at = 0
    was_connected = False

    while True:
        now = time.ticks_ms()

        if setup_btn is not None and setup_btn.poll(now) and not wifi_mgr.portal_active:
            print("Setup button held -> opening captive portal")
            wifi_mgr.start_portal()

        wifi_mgr.poll(now)

        connected = wifi_mgr.is_connected
        if connected and not was_connected:
            was_connected = True
            _disable_wifi_sleep(wifi_mgr.wlan)
            cloud.sync_ntp(now, wifi_mgr.wlan, force=True)
            cloud.poll_config(now, wifi_mgr.wlan, force=True)
            cloud.publish_status(
                now,
                wifi_mgr.wlan,
                firmware_version=ota_updater.current_version,
                ring_count=ring_count,
                last_ring_at=last_ring_at,
                quiet_active=is_quiet_hours_active(
                    cloud_sync.now_unix_sec(), cloud.config, cloud.ntp_synced
                ),
                force=True,
            )
        elif not connected:
            was_connected = False

        # Non-blocking UDP receive (drain any queued packet immediately)
        try:
            data, addr = sock.recvfrom(256)
        except OSError:
            data = None
            addr = None

        if data:
            msg = data.strip().upper()
            print("Received:", msg, "from", addr)
            if msg == b"RING" or msg.startswith(b"RING:"):
                ring_id = msg[5:] if msg.startswith(b"RING:") else None
                ack_payload = b"ACK:" + ring_id if ring_id is not None else b"ACK"

                # Send ACK immediately before ringing so sensor stops retrying
                try:
                    sock.sendto(ack_payload, addr)
                except OSError as exc:
                    print("ACK send error:", exc)

                if ring_id is not None and ring_id == last_ring_id:
                    print("Duplicate ring ignored:", ring_id)
                else:
                    if ring_id is not None:
                        last_ring_id = ring_id

                    quiet = is_quiet_hours_active(
                        cloud_sync.now_unix_sec(), cloud.config, cloud.ntp_synced
                    )
                    muted = bool(cloud.config.get("muted", False))
                    suppressed = "muted" if muted else ("quiet_hours" if quiet else "")

                    ring_count += 1
                    last_ring_at = cloud_sync.now_unix_ms() if cloud.ntp_synced else 0

                    if suppressed:
                        print("Ring suppressed:", suppressed)
                    else:
                        ring_chime(solenoid, cloud.config)

                    if connected:
                        cloud.log_ring_event(
                            wifi_mgr.wlan,
                            source="doorbell",
                            acked=True,
                            attempts=1,
                            latency_ms=0,
                            suppressed_reason=suppressed,
                        )
                        cloud.publish_status(
                            time.ticks_ms(),
                            wifi_mgr.wlan,
                            firmware_version=ota_updater.current_version,
                            ring_count=ring_count,
                            last_ring_at=last_ring_at,
                            quiet_active=quiet,
                            force=True,
                        )

        if connected and not wifi_mgr.portal_active:
            cloud.sync_ntp(now, wifi_mgr.wlan)
            if cloud.poll_config(now, wifi_mgr.wlan):
                new_port = int(cloud.config.get("udpPort", 5005))
                if new_port != active_port:
                    try:
                        sock.close()
                    except OSError:
                        pass
                    active_port = new_port
                    sock = _open_udp_socket(active_port)

            cmd = cloud.poll_commands(now, wifi_mgr.wlan)
            if cmd == "test_ring":
                # Test ring always strikes (bypasses mute & quiet hours so admin can tune live)
                ring_count += 1
                last_ring_at = cloud_sync.now_unix_ms() if cloud.ntp_synced else 0
                ring_chime(solenoid, cloud.config)
                cloud.log_ring_event(wifi_mgr.wlan, source="remote_test", acked=True)
                cloud.publish_status(
                    time.ticks_ms(),
                    wifi_mgr.wlan,
                    firmware_version=ota_updater.current_version,
                    ring_count=ring_count,
                    last_ring_at=last_ring_at,
                    quiet_active=is_quiet_hours_active(
                        cloud_sync.now_unix_sec(), cloud.config, cloud.ntp_synced
                    ),
                    force=True,
                )
            elif cmd == "start_portal":
                cloud.publish_status(
                    time.ticks_ms(),
                    wifi_mgr.wlan,
                    firmware_version=ota_updater.current_version,
                    ring_count=ring_count,
                    last_ring_at=last_ring_at,
                    force=True,
                )
                wifi_mgr.start_portal()
            elif cmd == "reboot":
                cloud.publish_status(
                    time.ticks_ms(),
                    wifi_mgr.wlan,
                    firmware_version=ota_updater.current_version,
                    ring_count=ring_count,
                    last_ring_at=last_ring_at,
                    force=True,
                )
                time.sleep_ms(200)
                if machine is not None:
                    machine.reset()

            cloud.publish_status(
                now,
                wifi_mgr.wlan,
                firmware_version=ota_updater.current_version,
                ring_count=ring_count,
                last_ring_at=last_ring_at,
                quiet_active=is_quiet_hours_active(
                    cloud_sync.now_unix_sec(), cloud.config, cloud.ntp_synced
                ),
            )
            ota_updater.poll(now, wifi_mgr.wlan, on_update=led.set_ota)

        led.update(
            now,
            wifi_connecting=wifi_mgr.is_connecting,
            portal_active=wifi_mgr.portal_active,
            offline=(wifi_mgr.state == "offline"),
            cloud_error=cloud.cloud_error,
        )
        time.sleep_ms(MAIN_LOOP_SLEEP_MS)
