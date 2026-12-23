#!/bin/sh
set -eu
cd "$(dirname "$0")"
version=$(cat VERSION)
python3 -c 'from updater import VERSION, version; version(VERSION)'
test "$(git branch --show-current)" = main || { echo "Switch to main"; exit 1; }
test -z "$(git status --porcelain)" || { echo "Commit changes first"; exit 1; }
git fetch origin main
test "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" || { echo "Synchronize with origin/main first"; exit 1; }
git tag "v$version"
git push origin "refs/tags/v$version"
