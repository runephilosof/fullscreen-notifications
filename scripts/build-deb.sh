#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v dpkg-buildpackage >/dev/null 2>&1; then
  echo "dpkg-buildpackage not found. Install build tools with:" >&2
  echo "  sudo apt install build-essential devscripts debhelper dh-python python3-all python3-setuptools" >&2
  exit 1
fi

dpkg-buildpackage -us -uc -b
echo "Package built. Look for the .deb in the parent directory: $(dirname "$PWD")"
