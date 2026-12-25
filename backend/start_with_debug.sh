#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/env.sh"

cd "$ROOT/backend"
PYTHONPATH=. exec "$ROOT/backend/venv/bin/python" -m flask --app run run --debug --host localhost --port 4231
