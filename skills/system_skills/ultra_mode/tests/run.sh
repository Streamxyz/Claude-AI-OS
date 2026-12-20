#!/usr/bin/env bash
# Run the ultra_mode regression suite. Exit 0 = every rule still holds.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m unittest discover -s tests -p 'test_*.py' -v
