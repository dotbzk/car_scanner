#!/bin/sh
# One-time publication of the desktop migration, with an explicit file list.
set -eu
cd "$(dirname "$0")"
test "$(git branch --show-current)" = main || { echo "Switch to main first"; exit 1; }
test "$(git remote get-url --push origin)" = https://github.com/dotbzk/car_scanner.git
test "$(cat VERSION)" = 0.2.0
git fetch origin main
git merge-base --is-ancestor FETCH_HEAD HEAD || { echo "Synchronize with origin/main first"; exit 1; }
python3.12 -m unittest discover -s tests
if ! git rev-parse --verify --quiet refs/tags/v0.2.0 >/dev/null; then
    set -- .gitattributes .github/workflows/release.yml ARCHITECTURE.md README.md VERSION desktop.py \
        run.py tests/test_update.py updater.py web/app.js publish-desktop.command \
        packaging_win/Insignia.ico packaging_win/Insignia.iss packaging_win/build.ps1 packaging_win/smoke.ps1
    git add -- "$@"
    if ! git diff --cached --quiet -- "$@"; then
        git commit --only -m "Build native Windows desktop app and per-user installer" -- "$@"
    fi
    git tag v0.2.0
fi
test "$(git rev-parse 'v0.2.0^{commit}')" = "$(git rev-parse HEAD)"
git push --atomic origin main refs/tags/v0.2.0
echo "https://github.com/dotbzk/car_scanner/actions"
