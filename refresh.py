"""Refresh network facts. Run from a clean checkout and review the diff."""
import json
import re
import subprocess
from datetime import datetime, timezone

from build import SOURCE, build, normalize, profiles


def get(url, markdown=False):
    raw = subprocess.check_output([
        "curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
        "--retry", "2", "--max-time", "45", url
    ]).decode().replace("\r\n", "\n")
    return raw if markdown else json.loads(raw)


def date(value):
    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def outbound(text):
    section = text.split("\n## Outbound IP addresses\n", 1)[1].split("\n## ", 1)[0]
    blocks = re.findall(r"^```[^\n]*\n(.*?)^```", section, re.M | re.S)
    return normalize(s.strip() for block in blocks for s in block.splitlines() if s.strip())


def collect(urls):
    org = get(urls["organization"])
    if org["handle"] != "AP-2440":
        raise ValueError("Unexpected ARIN handle")
    records = []
    for item in sorted(org["autnums"], key=lambda a: a["startAutnum"]):
        number = item["startAutnum"]
        reg = get(urls["asn"].format(asn=number))
        if (number != item["endAutnum"] or number != reg["startAutnum"]
                or number != reg["endAutnum"] or not any(
                    e["handle"] == org["handle"] and "registrant" in e.get("roles", [])
                    for e in reg["entities"])):
            raise ValueError(f"Check AS{number} ownership")
        response = get(urls["routing"].format(asn=number))
        info = response["data"]
        if response["status"] != "ok" or int(info["resource"]) != number:
            raise ValueError(f"Invalid routes for AS{number}")
        point = min(date(info[k]) for k in ("latest_time", "query_endtime"))
        active = [row["prefix"] for row in info["prefixes"]
                  if any(date(t["starttime"]) <= point <= date(t["endtime"])
                         for t in row["timelines"])]
        records.append(dict(asn=number, name=reg["name"], observed_at=stamp(point),
                            prefixes=normalize(active) if active else []))
    return dict(schema_version=1, updated_at=stamp(datetime.now(timezone.utc)),
                sources=urls, routing_min_peers_seeing=10, asns=records,
                crawlers=get(urls["crawlers"]), service_prefixes=outbound(get(urls["services"], True)))


def stamp(value):
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    snapshot = collect(json.loads(SOURCE.read_text())["sources"])
    profiles(snapshot)
    SOURCE.write_bytes((json.dumps(snapshot, indent=2) + "\n").encode())
    build()
