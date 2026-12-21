#!/usr/bin/env bash
# Isolated loopback listeners on the Ubuntu CI runner.
set -euo pipefail
tmp=$(mktemp -d)
chmod 755 "$tmp"
echo ok > "$tmp/index.html"
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait || true
  pids=()
}
trap 'cleanup; rm -rf "$tmp"' EXIT
probe() {
  local code
  code=$(curl --interface "${3:-127.0.0.1}" --noproxy '*' --retry 5 --retry-connrefused --max-time 3 -sS -o /dev/null -w '%{http_code}' -A "$1" "http://127.0.0.1:$port/index.html")
  echo "$mode $port [${3:-127.0.0.1}] [$1] $code"
  [[ "$code" == "$2" ]]
}
for mode in crawlers all user-agents crawlers/combined all/combined; do
  dir="$PWD/$mode"
  cat > "$tmp/nginx.conf" <<EOF
pid $tmp/nginx.pid;
error_log stderr;
events {}
http {
  access_log off;
  client_body_temp_path $tmp/client;
  proxy_temp_path $tmp/proxy;
  fastcgi_temp_path $tmp/fastcgi;
  scgi_temp_path $tmp/scgi;
  uwsgi_temp_path $tmp/uwsgi;
  server { listen 127.0.0.1:18081; root $tmp; include $dir/nginx.conf; }
}
EOF
  nginx -c "$tmp/nginx.conf" -g 'daemon off;' & pids+=($!)
  cat > "$tmp/apache.conf" <<EOF
ServerRoot /etc/apache2
ServerName localhost
PidFile $tmp/apache.pid
DefaultRuntimeDir $tmp
ErrorLog /dev/stderr
Listen 127.0.0.1:18082
LoadModule mpm_event_module /usr/lib/apache2/modules/mod_mpm_event.so
LoadModule authz_core_module /usr/lib/apache2/modules/mod_authz_core.so
LoadModule authz_host_module /usr/lib/apache2/modules/mod_authz_host.so
DocumentRoot "$tmp"
<Directory "$tmp">
    Include $dir/apache.conf
</Directory>
EOF
  apache2 -X -f "$tmp/apache.conf" & pids+=($!)
  printf '{\n admin off\n}\nhttp://127.0.0.1:18083 {\nimport %s/Caddyfile\nroot * %s\nfile_server\n}\n' "$dir" "$tmp" > "$tmp/Caddyfile"
  caddy run --config "$tmp/Caddyfile" --adapter caddyfile & pids+=($!)
  printf 'defaults\n mode http\n timeout connect 5s\n timeout client 5s\n timeout server 5s\nfrontend test\n bind 127.0.0.1:18084\n' > "$tmp/ha.cfg"
  cat "$dir/haproxy.cfg" >> "$tmp/ha.cfg"
  echo 'http-request return status 200' >> "$tmp/ha.cfg"
  haproxy -db -f "$tmp/ha.cfg" & pids+=($!)
  for port in 18081 18082 18083 18084; do
    probe 'Mozilla/5.0' 200
    case "$mode" in
      crawlers*) probe 'Mozilla/5.0' 403 "$1" ;;
      all*) probe 'Mozilla/5.0' 403 "$2" ;;
      user-agents) probe 'Mozilla/5.0' 200 "$1" ;;
    esac
    if [[ "$mode" == crawlers || "$mode" == all ]]; then
      probe 'ClaudeBot/1.0' 200
      continue
    fi
    probe '' 200
    probe 'Claude/1.0' 200
    probe 'Mozilla/5.0 (compatible; cLaUdEbOt/1.0)' 403
    probe 'CLAUDE-SEARCHBOT/1.0' 403
    probe 'Claude-User' 403
    expected=403
    if [[ "$mode" == crawlers/combined ]]; then expected=200; fi
    probe 'Mozilla/5.0 (Claude-Agent/1.0)' "$expected"
  done
  cleanup
done
