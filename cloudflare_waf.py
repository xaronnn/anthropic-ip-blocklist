"""Manage one zone-wide Cloudflare WAF rule."""
import argparse
import getpass
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from build import ROOT, build
from cf_settings import ask, choose, credentials, settings, zone_name

PHASE = "http_request_firewall_custom"
REF = "anthropic_ip_blocklist_v1"


def client(headers):
    def api(method, path, body=None):
        request = Request("https://api.cloudflare.com/client/v4" + path,
                          data=json.dumps(body).encode() if body else None,
                          headers={"Content-Type": "application/json", **headers}, method=method)
        try:
            with urlopen(request, timeout=30) as response:
                if response.status == 204:
                    return None
                payload = json.load(response)
        except HTTPError as exc:
            if exc.code == 404 and path.endswith("/entrypoint"):
                return None
            hints = {401: "Check the credential and authentication method.",
                     403: "Check the zone scope, Zone Read and Zone WAF Edit permissions.",
                     429: "Rate limited. Wait before retrying."}
            raise RuntimeError(f"Cloudflare HTTP {exc.code}. " +
                               hints.get(exc.code, "Check the zone and custom rule quota.")) from None
        if not payload["success"]:
            raise RuntimeError("Cloudflare rejected the request. Check the token scope and rule quota.")
        return payload["result"]
    return api


def sync(api, zone, profile, operation, match="ip"):
    base = f"/zones/{zone}/rulesets"
    current = api("GET", f"{base}/phases/{PHASE}/entrypoint")
    matches = [r for r in (current or {}).get("rules", []) if r.get("ref") == REF]
    if len(matches) > 1:
        raise ValueError("Multiple managed rules. Review the zone manually.")
    existing = matches[0] if matches else None
    if current:
        path = f"{base}/{current['id']}/rules"
        if existing:
            path += "/" + existing["id"]
    if operation == "remove":
        if existing:
            api("DELETE", path)
            return "Removed"
        return "Already absent"
    build(check=True)
    directory = {"ip": profile, "both": profile + "/combined", "ua": "user-agents"}[match]
    rule = dict(ref=REF, action="block", enabled=True,
                description=f"Anthropic IP Blocklist ({directory})",
                expression=(ROOT / directory / "cloudflare.txt").read_text().strip())
    if existing and all(existing.get(k) == v for k, v in rule.items()):
        return "Unchanged"
    if operation == "plan":
        return ("Would update" if existing else "Would create") + "\n" + rule["expression"]
    if current:
        api("PATCH" if existing else "POST", path, rule)
    else:
        api("POST", base, dict(name="Zone custom rules", kind="zone", phase=PHASE, rules=[rule]))
    return "Updated" if existing else "Created"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", nargs="?")
    parser.add_argument("--profile", choices=["crawlers", "all"], default="crawlers")
    parser.add_argument("--match", choices=["ip", "ua", "both"], default="ip",
                        help="IP only (default), all four User-Agent names, or IP OR profile agents")
    parser.add_argument("--email", help="Use Global API Key authentication with this account email")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--remove", action="store_true")
    mode.add_argument("--preview", action="store_true", help="Show changes without applying")
    args = parser.parse_args()
    cfg = settings()
    wizard = len(sys.argv) == 1 and sys.stdin.isatty()
    if wizard:
        print("Cloudflare WAF setup | Preview first. Secrets are never saved by this command.")
    domain = zone_name(args.domain or cfg["CF_DOMAIN"] or ask("Zone domain (example.com)"))
    if wizard:
        print(f"Zone: {domain} (all proxied hostnames)")
        selection = choose("What should be blocked?", [
            "Crawler IPs + three robot names (recommended for websites)",
            "All listed IPs + four names (may interrupt integrations)",
            "Four User-Agent names only",
            "Crawler IPs only",
            "All listed IPs only"])
        args.profile, args.match = [("crawlers", "both"), ("all", "both"),
                                    ("crawlers", "ua"), ("crawlers", "ip"), ("all", "ip")][selection - 1]
    api = client(credentials(cfg, args.email))
    zones = api("GET", "/zones?name=" + domain)
    if len(zones) != 1:
        raise ValueError("Expected one accessible zone. Check CF_DOMAIN and token scope.")
    zone = zones[0]
    if zone["name"] != domain or not re.fullmatch("[a-f0-9]{32}", zone["id"]):
        raise ValueError("Zone mismatch")
    operation = "remove" if args.remove else "apply" if args.apply else "plan"
    result = sync(api, zone["id"], args.profile, operation, args.match)
    print(domain, result)
    if wizard and result.startswith("Would"):
        answer = input(f"Apply this Block rule to all proxied hosts in {domain}? [y/N] ")
        if answer.strip().lower() in ("yes", "y"):
            print(domain, sync(api, zone["id"], args.profile, "apply", args.match))
        else:
            print("No changes made.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nCancelled.")
    except (RuntimeError, ValueError, KeyError, OSError, URLError) as error:
        sys.exit(f"Cloudflare setup failed: {error}")
