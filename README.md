# Anthropic IP Blocklist

[![Validate](https://github.com/xaronnn/anthropic-ip-blocklist/actions/workflows/test.yml/badge.svg)](https://github.com/xaronnn/anthropic-ip-blocklist/actions/workflows/test.yml)

Block requests from known Anthropic networks at your CDN, web server or Linux host. Choose a policy, then copy one file. The server snippets have no runtime dependencies.

| Policy | Plain CIDRs | Included sources |
| --- | --- | --- |
| [crawlers](crawlers/) | [Download](https://raw.githubusercontent.com/xaronnn/anthropic-ip-blocklist/main/crawlers/ips.txt) | Addresses in the [Claude crawler feed](https://claude.com/crawling/bots.json) |
| [all](all/) | [Download](https://raw.githubusercontent.com/xaronnn/anthropic-ip-blocklist/main/all/ips.txt) | Crawler addresses, [outbound service networks](https://platform.claude.com/docs/en/api/ip-addresses) and observed routes for Anthropic ASNs |

Start with **crawlers** for a public website. The broader policy can interrupt MCP integrations, file downloads and other customer requests. Addresses can be shared. A network match cannot identify a specific bot, customer or request purpose.

## Cloudflare WAF

For a manual rule, paste [crawlers/cloudflare.txt](crawlers/cloudflare.txt) or [all/cloudflare.txt](all/cloudflare.txt) into the custom rule expression editor and select **Block**.

For the CLI, clone the repository and use a POSIX shell with Python 3.10+. Create a zone-scoped token with Zone Read and Zone WAF Edit. Enter it at the hidden prompt or supply it through `CF_API_TOKEN`.

```sh
git clone https://github.com/xaronnn/anthropic-ip-blocklist.git
cd anthropic-ip-blocklist

./cloudflare.sh example.com                  # preview
./cloudflare.sh example.com --apply          # block crawler IPs
./cloudflare.sh example.com --profile all --apply
./cloudflare.sh example.com --remove
```

Use the zone name. **All proxied hostnames in that zone are in scope.** The script uses [Cloudflare's custom rules API](https://developers.cloudflare.com/waf/custom-rules/create-api/) and manages one rule with reference `anthropic_ip_blocklist_v1`. Applying a different profile replaces that rule's expression. Reapplying enables it again. Check earlier Skip rules and available rule slots. For a Global API Key, add `--email admin@example.com` and enter the key at the prompt or set `CF_API_KEY`.

## Web servers

The snippets below assume a direct client connection. Behind a CDN, filter at the edge or configure trusted proxies and real client IP handling first. Never trust arbitrary forwarded headers. Caddy's `remote_ip` and HAProxy's `src` match the connection peer.

Copy the chosen directory's files to an absolute path readable by the server. Test before reloading. To revert, remove the include or inserted lines, validate and reload.

### NGINX

Inside the target `server` or `location` block, before any broad allow rule:

```nginx
include /etc/nginx/snippets/anthropic.conf;
```

```sh
sudo install -m 644 crawlers/nginx.conf /etc/nginx/snippets/anthropic.conf
sudo nginx -t && sudo systemctl reload nginx
```

Locations with their own access rules need their own include. A rewrite-phase `return` can also bypass access checks.

### Apache HTTP Server 2.4

For an otherwise public site with `mod_authz_core` and `mod_authz_host`, copy [apache.conf](crawlers/apache.conf) to the path below and add this inside the virtual host.

```apache
<Directory "/var/www/html">
    Include /etc/apache2/anthropic.conf
</Directory>
```

Adjust the document root and run `sudo apache2ctl configtest`. The snippet grants public access outside the list. **On protected paths**, keep existing authentication requirements and combine the negative IP condition with them inside a single `RequireAll`.

### Caddy 2

Copy [Caddyfile](crawlers/Caddyfile) to `/etc/caddy/anthropic.caddy`. Import it inside the site block.

```caddy
example.com {
    import /etc/caddy/anthropic.caddy
    reverse_proxy localhost:8080
}
```

Validate with `caddy validate --config /etc/caddy/Caddyfile`.

### HAProxy

Insert both lines from [haproxy.cfg](crawlers/haproxy.cfg) into an HTTP frontend before terminal request actions. Run `haproxy -c -f /etc/haproxy/haproxy.cfg`.

## Linux nftables

Host input filtering affects every port and protocol, including replies. Forwarded container traffic may bypass this hook. Keep console access available.

```sh
sudo nft --check -f crawlers/anthropic.nft
sudo nft -f crawlers/anthropic.nft
sudo nft list table inet anthropic_crawlers
# Roll back
sudo nft delete table inet anthropic_crawlers
```

The full policy uses a separate table, `inet anthropic_all`. Remove the old table when switching. For persistence, include the chosen file in your distribution's nftables configuration.

## Data and maintenance

[Network inventory](data/anthropic.json) records the source URLs, timestamps and ASN observations. The updater checks [ARIN registration](https://rdap.arin.net/registry/entity/AP-2440) and takes active prefixes from RIPEstat with a ten-peer visibility threshold. Overlapping networks collapse into a single entry. The Cloudflare expression uses the same snapshot as the servers.

```sh
python3 refresh.py                    # fetch with curl and rebuild
python3 build.py                      # rebuild offline
python3 build.py --check              # detect stale files
python3 -m unittest discover -s tests
git diff -- data all crawlers
```

The weekly [refresh job](.github/workflows/refresh.yml) commits only when a policy changes. Review changes and redeploy your chosen files or rerun the Cloudflare command. Updating the repository leaves installed rules untouched.

Based on the network inventory design of Robotic (de5a80d). Independent project, unaffiliated with Anthropic.
