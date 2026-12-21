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
            raise RuntimeError(f"Cloudflare HTTP {exc.code}: {exc.read(600).decode(errors='replace')}") from exc
        if not payload["success"]:
            raise RuntimeError(payload["errors"])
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
    args = parser.parse_args()
    domain = (args.domain or input("Zone domain: ")).strip().lower().rstrip(".").encode("idna").decode()
    if not re.fullmatch(r"[a-z0-9.-]+", domain):
        raise ValueError("Expected a zone name such as example.com")
    if args.email:
        key = os.getenv("CF_API_KEY") or getpass.getpass("Global API Key: ")
        headers = {"X-Auth-Email": args.email, "X-Auth-Key": key}
    else:
        token = os.getenv("CF_API_TOKEN") or getpass.getpass("Cloudflare API token: ")
        headers = {"Authorization": "Bearer " + token}
    api = client(headers)
    zone, = api("GET", "/zones?name=" + domain)
    if zone["name"] != domain or not re.fullmatch("[a-f0-9]{32}", zone["id"]):
        raise ValueError("Zone mismatch")
    operation = "remove" if args.remove else "apply" if args.apply else "plan"
    print(domain, sync(api, zone["id"], args.profile, operation, args.match))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, KeyError, OSError, URLError) as error:
        sys.exit(f"Cloudflare request failed. Check zone name and permissions. {error}")
