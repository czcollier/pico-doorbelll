# Task runner for pico-doorbell (mirrors pico-anemometer: uv + just + mpremote)
# Stages compiled `pico_wifi_ota` .mpy files into lib/ while preserving pico-doorbell's
# multi-file OTA rollback `boot.py`.

root_dir := justfile_directory()

default:
    @just --list

# Compile pico-wifi-ota (.py -> .mpy) into lib/pico_wifi_ota/ without overwriting multi-file boot.py
build:
    #!/usr/bin/env bash
    set -euo pipefail
    tmp_stage="$(mktemp -d)"
    trap 'rm -rf "$tmp_stage"' EXIT
    uv run pico-wifi-ota stage "$tmp_stage"
    mkdir -p "{{root_dir}}/lib/pico_wifi_ota"
    rm -f "{{root_dir}}/lib/pico_wifi_ota/"*.mpy "{{root_dir}}/lib/pico_wifi_ota/"*.py
    cp "$tmp_stage/lib/pico_wifi_ota/"*.mpy "{{root_dir}}/lib/pico_wifi_ota/"
    echo "Staged compiled pico_wifi_ota (.mpy) into lib/pico_wifi_ota/ (kept multi-file boot.py)"

# Build & deploy Pico runtime files, lib/, boot.py (and wifi.json / settings.json if present)
deploy: build
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{root_dir}}"
    files=(
        boot.py
        main.py
        ota_multi.py
        cloud_sync.py
        striker_node.py
        sensor_node.py
    )
    existing=()
    for f in "${files[@]}"; do
        [[ -f "$f" ]] && existing+=("$f")
    done
    [[ -f wifi.json ]] && existing+=(wifi.json)
    [[ -f settings.json ]] && existing+=(settings.json)
    uv run mpremote fs cp "${existing[@]}" :
    uv run mpremote fs cp -r lib :
    uv run mpremote reset

# Open a live serial REPL on the connected Pico W (Ctrl+] to exit)
repl:
    uv run mpremote repl

# Run desktop unit tests for firmware logic (rotary chime, quiet hours, multi-file OTA, cloud sync)
test:
    python3 -m unittest discover -s tests -v

# Remove staged build artifacts
clean:
    rm -rf "{{root_dir}}/lib"
