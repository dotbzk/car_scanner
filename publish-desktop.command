#!/bin/sh
# Publish vehicle profiles and read-only USB inventory, with an explicit file list.
set -eu
cd "$(dirname "$0")"
test "$(git branch --show-current)" = main || { echo "Switch to main first"; exit 1; }
test "$(git remote get-url --push origin)" = https://github.com/dotbzk/car_scanner.git
test "$(cat VERSION)" = 0.3.0
git fetch origin main
git merge-base --is-ancestor FETCH_HEAD HEAD || { echo "Synchronize with origin/main first"; exit 1; }
python3.12 -m unittest discover -s tests
if ! git rev-parse --verify --quiet refs/tags/v0.3.0 >/dev/null; then
    set -- ARCHITECTURE.md README.md RESEARCH.md VERSION analysis.py assistant_local.py main.py \
        preview.py providers.py service.py tests/pages.cjs web/app.js publish-desktop.command \
        examples/gm.csv examples/obd.csv obd.py tests/test_profiles.py usb_devices.py vehicles.py
    git add -- "$@"
    if ! git diff --cached --quiet -- "$@"; then
        git commit --only -m "Add read-only OP-COM detection, garage profiles and OBD-II log decoding" -- "$@"
    fi
    git tag v0.3.0
fi
test "$(git rev-parse 'v0.3.0^{commit}')" = "$(git rev-parse HEAD)"
git push --atomic origin main refs/tags/v0.3.0
echo "https://github.com/dotbzk/car_scanner/actions"
