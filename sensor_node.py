# Sensor Node runtime for Pico Doorbell.
#
# Monitors GP15 (active-LOW via PC817 optocoupler) every 5 ms with a 500 ms HIGH
# reset window to bridge 8.3 ms 60 Hz AC zero-crossings, and immediately sends a
# low-latency local LAN UDP `RING:<id>` / `ACK:<id>` trigger to the Striker node.

import socket
import time

try:
    import machine
    from machine import Pin
except ImportError:
    machine = None
    Pin = None

import cloud_sync

SENSOR_PIN = 15
MAIN_LOOP_SLEEP_MS = 5
WIFI_PM_NO_SLEEP = 0xA11140


def _disable_wifi_sleep(wlan):
    try:
        wlan.config(pm=WIFI_PM_NO_SLEEP)
    except Exception:
        pass


def send_ring_signal(wlan, cfg, ring_counter):
    """Send UDP `RING:<id>` with fast retries until `ACK:<id>` is received.

    Returns `(acked, attempts, latency_ms)`.
    """
    if wlan is None or not wlan.isconnected():
        print("Sensor: Wi-Fi disconnected, cannot send RING")
        return (False, 0, 0)

    striker_ip = str(cfg.get("strikerIp", "192.168.86.175"))
    port = int(cfg.get("udpPort", 5005))
    retries = max(1, min(15, int(cfg.get("udpRetries", 6))))
    ack_timeout_s = max(0.02, min(0.5, int(cfg.get("udpAckTimeoutMs", 80)) / 1000.0))

    ring_id = str(ring_counter).encode()
    payload = b"RING:" + ring_id
    expected_ack = b"ACK:" + ring_id

    t0 = time.ticks_ms()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(ack_timeout_s)

    acked = False
    attempts = 0
    try:
        for attempt in range(1, retries + 1):
            attempts = attempt
            try:
                print("Sensor: sending", payload, "to", striker_ip, "attempt", attempt)
                sock.sendto(payload, (striker_ip, port))
                resp, _ = sock.recvfrom(64)
                if resp.strip().upper() == expected_ack:
                    acked = True
                    break
            except OSError:
                pass
    finally:
        sock.close()

    latency_ms = max(0, time.ticks_diff(time.ticks_ms(), t0))
    if acked:
        print("Sensor: ACK received in", latency_ms, "ms (attempt", attempts, ")")
    else:
        print("Sensor: WARNING no ACK after", attempts, "attempts")
    return (acked, attempts, latency_ms)


def main_loop(wifi_mgr, ota_updater, cloud, led, setup_btn=None):
    sensor_pin = Pin(SENSOR_PIN, Pin.IN, Pin.PULL_UP)

    ring_counter = 0
    is_ringing = False
    last_low_ms = 0
    last_ring_at = 0
    last_ack_ok = True
    last_ack_latency_ms = 0
    was_connected = False
    startup_test_sent = False

    while True:
        now = time.ticks_ms()

        # Priority 1: Always check doorbell sensor pin first (5 ms polling, zero cloud delay)
        if sensor_pin.value() == 0:
            last_low_ms = now
            if not is_ringing:
                print("Sensor: Ring Detected!")
                is_ringing = True
                ring_counter += 1
                acked, attempts, latency_ms = send_ring_signal(
                    wifi_mgr.wlan, cloud.config, ring_counter
                )
                last_ack_ok = acked
                last_ack_latency_ms = latency_ms
                last_ring_at = cloud_sync.now_unix_ms() if cloud.ntp_synced else 0

                if wifi_mgr.is_connected:
                    # Log only failed/unacked sensor deliveries (Striker logs successful rings)
                    # or log all sensor detections with source='sensor_trigger' when unacked
                    if not acked:
                        cloud.log_ring_event(
                            wifi_mgr.wlan,
                            source="sensor_no_ack",
                            acked=False,
                            attempts=attempts,
                            latency_ms=latency_ms,
                        )
                    cloud.publish_status(
                        time.ticks_ms(),
                        wifi_mgr.wlan,
                        firmware_version=ota_updater.current_version,
                        ring_count=ring_counter,
                        last_ring_at=last_ring_at,
                        last_ack_ok=last_ack_ok,
                        last_ack_latency_ms=last_ack_latency_ms,
                        force=True,
                    )
        else:
            ring_reset_ms = int(cloud.config.get("ringResetMs", 500))
            if is_ringing and time.ticks_diff(now, last_low_ms) > ring_reset_ms:
                is_ringing = False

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

            if not startup_test_sent and cloud.config.get("startupTestRing", False):
                startup_test_sent = True
                ring_counter += 1
                last_ack_ok, _, last_ack_latency_ms = send_ring_signal(
                    wifi_mgr.wlan, cloud.config, ring_counter
                )
                last_ring_at = cloud_sync.now_unix_ms() if cloud.ntp_synced else 0

            cloud.publish_status(
                time.ticks_ms(),
                wifi_mgr.wlan,
                firmware_version=ota_updater.current_version,
                ring_count=ring_counter,
                last_ring_at=last_ring_at,
                last_ack_ok=last_ack_ok,
                last_ack_latency_ms=last_ack_latency_ms,
                force=True,
            )
        elif not connected:
            was_connected = False

        # Background cloud sync & OTA only when idle (never during an active doorbell press)
        if connected and not is_ringing and not wifi_mgr.portal_active:
            cloud.sync_ntp(now, wifi_mgr.wlan)
            cloud.poll_config(now, wifi_mgr.wlan)

            cmd = cloud.poll_commands(now, wifi_mgr.wlan)
            if cmd == "test_ring":
                ring_counter += 1
                acked, attempts, latency_ms = send_ring_signal(
                    wifi_mgr.wlan, cloud.config, ring_counter
                )
                last_ack_ok = acked
                last_ack_latency_ms = latency_ms
                last_ring_at = cloud_sync.now_unix_ms() if cloud.ntp_synced else 0
                if not acked:
                    cloud.log_ring_event(
                        wifi_mgr.wlan,
                        source="sensor_test_no_ack",
                        acked=False,
                        attempts=attempts,
                        latency_ms=latency_ms,
                    )
                cloud.publish_status(
                    time.ticks_ms(),
                    wifi_mgr.wlan,
                    firmware_version=ota_updater.current_version,
                    ring_count=ring_counter,
                    last_ring_at=last_ring_at,
                    last_ack_ok=last_ack_ok,
                    last_ack_latency_ms=last_ack_latency_ms,
                    force=True,
                )
            elif cmd == "start_portal":
                cloud.publish_status(
                    time.ticks_ms(),
                    wifi_mgr.wlan,
                    firmware_version=ota_updater.current_version,
                    ring_count=ring_counter,
                    last_ring_at=last_ring_at,
                    last_ack_ok=last_ack_ok,
                    last_ack_latency_ms=last_ack_latency_ms,
                    force=True,
                )
                wifi_mgr.start_portal()
            elif cmd == "reboot":
                cloud.publish_status(
                    time.ticks_ms(),
                    wifi_mgr.wlan,
                    firmware_version=ota_updater.current_version,
                    ring_count=ring_counter,
                    last_ring_at=last_ring_at,
                    last_ack_ok=last_ack_ok,
                    last_ack_latency_ms=last_ack_latency_ms,
                    force=True,
                )
                time.sleep_ms(200)
                if machine is not None:
                    machine.reset()

            cloud.publish_status(
                now,
                wifi_mgr.wlan,
                firmware_version=ota_updater.current_version,
                ring_count=ring_counter,
                last_ring_at=last_ring_at,
                last_ack_ok=last_ack_ok,
                last_ack_latency_ms=last_ack_latency_ms,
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
