#!/usr/bin/env bash
# Redirect toolchain caches and temporary files into the project's .cache/.
# Usage: source scripts/env.sh

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
CACHE="${SMARTTODO_CACHE_DIR:-$ROOT/.cache}"

if [[ "$CACHE" != /* ]]; then
  CACHE="$ROOT/$CACHE"
fi

mkdir -p "$CACHE"
CACHE="$(cd "$CACHE" && pwd -P)"
export SMARTTODO_CACHE_DIR="$CACHE"

export PIP_CACHE_DIR="$CACHE/pip"
export PYTHONPYCACHEPREFIX="$CACHE/pycache"
export npm_config_cache="$CACHE/npm"
export XDG_CACHE_HOME="$CACHE/xdg"
export TMPDIR="$CACHE/tmp"
export npm_config_fund=false
export npm_config_update_notifier=false

mkdir -p "$PIP_CACHE_DIR" "$PYTHONPYCACHEPREFIX" "$npm_config_cache" "$XDG_CACHE_HOME" "$TMPDIR"
