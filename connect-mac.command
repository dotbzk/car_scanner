#!/bin/sh
set -eu
cd "$(dirname "$0")"
origin=https://github.com/dotbzk/car_scanner.git
if [ ! -e .git ]; then
  test -f car_scanner.bundle
  git init -b main
fi
test "$(git rev-parse --show-toplevel)" = "$(pwd -P)"
if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  test -z "$(git ls-files)"
  git fetch ./car_scanner.bundle refs/heads/main
  git reset --mixed FETCH_HEAD
fi
test "$(git branch --show-current)" = main
if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "$origin"
fi
test "$(git remote get-url --push origin)" = "$origin"
git push -u origin main
if ! git ls-remote --exit-code origin refs/tags/v0.1.0; then
  if ! git rev-parse --verify refs/tags/v0.1.0 >/dev/null 2>&1; then
    test "$(git show HEAD:VERSION)" = 0.1.0
    git tag v0.1.0
  fi
  git push origin refs/tags/v0.1.0
fi
