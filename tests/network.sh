#!/usr/bin/env bash
# Run only inside a fresh network namespace. Never load test tables on the host.
set -euo pipefail
[[ "$(readlink /proc/self/ns/net)" != "$(readlink /proc/1/ns/net)" ]]
[[ "$(ip -o link show | wc -l)" == 1 ]]
ip link set lo up

for profile in crawlers all; do
  addresses=$(python3 - "$profile/ips.txt" <<'PY'
import ipaddress, sys
nets = [ipaddress.ip_network(line.strip()) for line in open(sys.argv[1])]
for family in (4, 6):
    group = [n for n in nets if n.version == family]
    if group:
        print(next(iter(group[0].hosts())))
        if len(group) > 1:
            print(next(iter(group[-1].hosts())))
PY
)
  [[ -n $addresses ]]
  mapfile -t sources <<< "$addresses"
  table=anthropic_$profile
  for address in "${sources[@]}"; do
    if [[ $address == *:* ]]; then
      ip -6 addr replace "$address/128" dev lo nodad
    else
      ip addr replace "$address/32" dev lo
    fi
    ping -n -c1 -W1 "$address" >/dev/null
  done
  nft -f "$profile/anthropic.nft"
  nft -f "$profile/anthropic.nft"
  ping -n -c1 -W1 127.0.0.1 >/dev/null
  for address in "${sources[@]}"; do
    if ping -n -c1 -W1 "$address" >/dev/null; then
      echo "Expected drop for $address"; exit 1
    fi
    echo "$table dropped $address"
  done
  nft list table inet "$table" | grep -E 'counter packets [1-9]'
  nft delete table inet "$table"
  for address in "${sources[@]}"; do
    ping -n -c1 -W1 "$address" >/dev/null
  done
  echo "$table rollback passed"
  if [[ $profile == crawlers ]]; then crawler=${sources[0]}; fi
done
runuser -u "$1" -- bash tests/http.sh "$crawler" "${sources[0]}"
