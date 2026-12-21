#!/bin/sh
set -eu
cd "$(dirname "$0")"
for interpreter in python3 python; do
    if "$interpreter" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        exec "$interpreter" cloudflare_waf.py "$@"
    fi
done
echo "Install Python 3.10 or newer from https://www.python.org/downloads/ and reopen your terminal." >&2
exit 1
