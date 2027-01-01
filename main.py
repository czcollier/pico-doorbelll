from machine import Pin
import network
import socket
import time
from secrets import SSID, PASSWORD

striker = True  # True = Striker node (on door), False = Sensor node (at transformer)

# Network & pin configuration
STRIKER_IP = '192.168.86.175'  # Static DHCP IP of Striker Pico
STRIKER_STRIKE_DELAY_S = 0.05
STRIKER_STRIKE_DEC_S = 0.002
STRIKER_STRIKE_CNT = 10
SENSOR_PIN = 15
SOLENOID_PIN = 16
PORT = 5005

# Reliability tuning
UDP_RETRIES = 6          # Max UDP attempts per doorbell press
UDP_ACK_TIMEOUT = 0.08   # 80ms per attempt (~480ms worst-case latency)
RING_RESET_MS = 500      # Pin must stay HIGH this long to reset (bridges 8.3ms AC zero-crossings)
WIFI_CHECK_MS = 10000    # Check Wi-Fi health every 10s when idle

# Ensure solenoid stays off during boot delay
if striker:
    solenoid = Pin(SOLENOID_PIN, Pin.OUT, value=0)

time.sleep(5)

led = Pin("LED", Pin.OUT)

for _ in range(10):
    time.sleep(0.1)
    led.toggle()
    time.sleep(0.2)
led.off()

wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.config(pm=0xa11140)  # Disable Wi-Fi power-save for low UDP latency


def connect_wifi(max_wait=15):
    if wlan.isconnected():
        return True
    print("Connecting to Wi-Fi...")
    try:
        wlan.disconnect()
    except OSError:
        pass
    wlan.connect(SSID, PASSWORD)

    wait = max_wait
    while wait > 0:
        status = wlan.status()
        if status < 0 or status >= 3:
            break
        wait -= 1
        print("waiting for connection...")
        time.sleep(1)

    if wlan.status() != 3:
        print("connection failed, status =", wlan.status())
        return False

    print("connected, ip =", wlan.ifconfig()[0])
    return True


while not connect_wifi():
    time.sleep(3)


if striker:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(('0.0.0.0', PORT))
    sock.settimeout(2.0)

    print("Striker node listening on port", PORT)

    def ring_chime(n):
        strike_delay = STRIKER_STRIKE_DELAY_S
        print("Ringing chime...")
        try:
            for _ in range(n):
                solenoid.value(1)
                led.toggle()
                time.sleep(strike_delay)
                solenoid.value(0)
                time.sleep(strike_delay)
                strike_delay -= STRIKER_STRIKE_DEC_S
        finally:
            solenoid.value(0)
            led.off()
        print("Finished.")

    last_ring_id = None
    last_wifi_check = time.ticks_ms()

    while True:
        try:
            data, addr = sock.recvfrom(1024)
        except OSError:
            # Timeout: periodically verify Wi-Fi connection
            now = time.ticks_ms()
            if time.ticks_diff(now, last_wifi_check) >= WIFI_CHECK_MS:
                last_wifi_check = now
                if not wlan.isconnected():
                    connect_wifi()
            continue

        msg = data.strip().upper()
        print("Received:", msg, "from", addr)

        if msg == b"RING" or msg.startswith(b"RING:"):
            ring_id = msg[5:] if msg.startswith(b"RING:") else None
            ack_payload = b"ACK:" + ring_id if ring_id is not None else b"ACK"

            # Send ACK immediately before ringing so sensor stops retrying
            try:
                sock.sendto(ack_payload, addr)
            except OSError as e:
                print("ACK send error:", e)

            # Skip duplicate retries for an already-handled ring_id
            if ring_id is not None and ring_id == last_ring_id:
                print("Duplicate ring ignored:", ring_id)
                continue

            if ring_id is not None:
                last_ring_id = ring_id

            ring_chime(STRIKER_STRIKE_CNT)
            time.sleep(0.5)
            ring_chime(STRIKER_STRIKE_CNT)
            time.sleep(0.5)

else:
    sensor_pin = Pin(SENSOR_PIN, Pin.IN, Pin.PULL_UP)
    ring_counter = 0

    def send_ring_signal():
        global ring_counter
        if not wlan.isconnected():
            connect_wifi(max_wait=5)

        ring_counter += 1
        ring_id = str(ring_counter).encode()
        payload = b"RING:" + ring_id
        expected_ack = b"ACK:" + ring_id

        sensor_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sensor_sock.settimeout(UDP_ACK_TIMEOUT)

        acked = False
        try:
            for attempt in range(1, UDP_RETRIES + 1):
                try:
                    print("sending", payload, "attempt", attempt)
                    sensor_sock.sendto(payload, (STRIKER_IP, PORT))
                    resp, _ = sensor_sock.recvfrom(64)
                    if resp.strip().upper() == expected_ack:
                        print("ACK received!")
                        acked = True
                        break
                except OSError:
                    # Timeout or transient send error; retry
                    pass
        finally:
            sensor_sock.close()

        if not acked:
            print("Warning: no ACK after", UDP_RETRIES, "attempts")

    # Startup test ring
    send_ring_signal()

    is_ringing = False
    last_low_ms = 0
    last_wifi_check = time.ticks_ms()

    while True:
        now = time.ticks_ms()

        if sensor_pin.value() == 0:
            last_low_ms = now
            if not is_ringing:
                print("Ring Detected!")
                is_ringing = True
                send_ring_signal()
        elif is_ringing and time.ticks_diff(now, last_low_ms) > RING_RESET_MS:
            is_ringing = False

        if not is_ringing and time.ticks_diff(now, last_wifi_check) >= WIFI_CHECK_MS:
            last_wifi_check = now
            if not wlan.isconnected():
                connect_wifi()

        time.sleep_ms(5)
