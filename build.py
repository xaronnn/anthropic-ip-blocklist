"""Build deterministic access rules from the reviewed network inventory."""
import argparse
import ipaddress as ip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/anthropic.json"


def normalize(values):
    nets = set()
    for raw in values:
        if not isinstance(raw, str) or "%" in raw:
            raise ValueError(raw)
        net = ip.ip_network(raw)
        if not net.is_global or net.is_multicast or net.prefixlen < {4: 16, 6: 32}[net.version]:
            raise ValueError(f"Unsafe network {raw}")
        nets.add(net)
    if not nets:
        raise ValueError("Missing network data")
    return [str(n) for v in (4, 6)
            for n in ip.collapse_addresses(x for x in nets if x.version == v)]


def profiles(data):
    bots = []
    for row in data["crawlers"]["prefixes"]:
        (field, cidr), = row.items()
        if field != f"ipv{ip.ip_network(cidr).version}Prefix":
            raise ValueError(field)
        bots.append(cidr)
    routes = normalize(p for record in data["asns"] for p in record["prefixes"])
    return {"crawlers": normalize(bots),
            "all": normalize(bots + routes + normalize(data["service_prefixes"]))}


def exports(name, nets):
    addresses = " ".join(nets)
    expression = f"(ip.src in {{{addresses}}})"
    if len(expression) > 4096:
        raise ValueError("Cloudflare expression too long")
    table = f"anthropic_{name}"
    nft = [f"add table inet {table}", f"delete table inet {table}",
           f"table inet {table} {{", "  chain input {",
           "    type filter hook input priority -10; policy accept;"]
    for family in ("ip", "ip6"):
        group = [n for n in nets if (":" in n) == (family == "ip6")]
        if group:
            nft.append(f"    {family} saddr {{ {', '.join(group)} }} counter drop")
    return {
        "ips.txt": "\n".join(nets),
        "nginx.conf": "\n".join(f"deny {n};" for n in nets),
        "apache.conf": "<RequireAll>\n    Require all granted\n"
                       f"    Require not ip {addresses}\n</RequireAll>",
        "Caddyfile": f"@anthropic remote_ip {addresses}\nrespond @anthropic 403",
        "haproxy.cfg": f"acl anthropic_src src {addresses}\nhttp-request deny if anthropic_src",
        "cloudflare.txt": expression,
        "anthropic.nft": "\n".join(nft + ["  }", "}"]),
    }


def http_rules(tokens, base=None):
    base = base or {}
    pattern = "|".join(tokens)
    cloud = " or ".join(f'lower(http.user_agent) contains "{t.lower()}"' for t in tokens)
    if base:
        cloud = base["cloudflare.txt"] + " or " + cloud
    if len(cloud) + 2 > 4096:
        raise ValueError("Combined Cloudflare expression too long")
    apache = base.get("apache.conf", "<RequireAll>\n    Require all granted\n</RequireAll>")
    return {
        "nginx.conf": (f'if ($http_user_agent ~* "({pattern})") {{ return 403; }}\n'
                       + base.get("nginx.conf", "")).strip(),
        "apache.conf": apache.replace("</RequireAll>",
            f'    Require expr "%{{HTTP_USER_AGENT}} !~ m#({pattern})#i"\n</RequireAll>'),
        "Caddyfile": (f"@anthropicUA header_regexp User-Agent (?i)({pattern})\n"
                      "respond @anthropicUA 403\n" + base.get("Caddyfile", "")).strip(),
        "haproxy.cfg": (f"acl anthropic_ua req.hdr(user-agent) -m sub -i {' '.join(tokens)}\n"
                        "http-request deny if anthropic_ua\n" + base.get("haproxy.cfg", "")).strip(),
        "cloudflare.txt": f"({cloud})",
    }


def build(check=False):
    agents = ["ClaudeBot", "Claude-SearchBot", "Claude-User", "Claude-Agent"]
    output = {ROOT / "user-agents" / "tokens.txt": ("\n".join(agents) + "\n").encode()}
    for file, body in http_rules(agents).items():
        output[ROOT / "user-agents" / file] = (body + "\n").encode()
    for name, nets in profiles(json.loads(SOURCE.read_text())).items():
        base = exports(name, nets)
        for file, body in http_rules(agents if name == "all" else agents[:3], base).items():
            output[ROOT / name / "combined" / file] = (body + "\n").encode()
        for file, body in base.items():
            output[ROOT / name / file] = (body + "\n").encode()
    output[ROOT / "data/ips.txt"] = output[ROOT / "all/ips.txt"]
    for path, content in output.items():
        if check:
            if not path.exists() or path.read_bytes() != content:
                raise SystemExit(f"Out of date: {path.name}")
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(parser.parse_args().check)
