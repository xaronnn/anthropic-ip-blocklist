#!/usr/bin/env bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for mode in crawlers all user-agents crawlers/combined all/combined; do
  dir="$PWD/$mode"
  printf 'events {} http { server { listen 8080; include %s/nginx.conf; } }\n' "$dir" > "$tmp/nginx.conf"
  sudo nginx -t -c "$tmp/nginx.conf"
  printf '<Location />\nInclude %s/apache.conf\n</Location>\n' "$dir" > "$tmp/httpd.conf"
  sudo apache2ctl -t -c "Include $tmp/httpd.conf"
  printf ':8080 {\nimport %s/Caddyfile\n}\n' "$dir" > "$tmp/Caddyfile"
  caddy validate --config "$tmp/Caddyfile" --adapter caddyfile
  printf 'defaults\n mode http\n timeout connect 5s\n timeout client 5s\n timeout server 5s\nfrontend web\n bind :8080\n' > "$tmp/proxy.cfg"
  cat "$dir/haproxy.cfg" >> "$tmp/proxy.cfg"
  haproxy -c -f "$tmp/proxy.cfg"
  if [[ -f "$dir/anthropic.nft" ]]; then sudo nft --check -f "$dir/anthropic.nft"; fi
done
sudo unshare --net bash tests/network.sh "$(id -un)"
