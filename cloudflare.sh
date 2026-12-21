#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec python3 cloudflare_waf.py "$@"
