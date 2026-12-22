# Anthropic IP Blocklist · Block ClaudeBot by IP and User-Agent

[![Server and CLI tests](https://github.com/xaronnn/anthropic-ip-blocklist/actions/workflows/test.yml/badge.svg)](https://github.com/xaronnn/anthropic-ip-blocklist/actions/workflows/test.yml)
[![Network refresh](https://github.com/xaronnn/anthropic-ip-blocklist/actions/workflows/refresh.yml/badge.svg)](https://github.com/xaronnn/anthropic-ip-blocklist/actions/workflows/refresh.yml)

> **Also blocking GPTBot and OAI-SearchBot?** See [OpenAI IP Blocklist](https://github.com/xaronnn/openai-ip-blocklist) for the same Cloudflare and web server setup.

Control how Claude crawlers, search bots and hosted browsers reach your website. Run the **Cloudflare WAF setup wizard**, install a web server snippet or download the IPv4 and IPv6 CIDR lists.

[Cloudflare setup](#cloudflare-waf) · [Web servers](#web-servers) · [Choose a policy](#choose-a-policy) · [nftables](#linux-nftables) · [Troubleshooting](#troubleshooting)

| Where do you want to filter traffic? | Start here |
| --- | --- |
| Cloudflare proxies my website | [Guided setup](#cloudflare-waf) or [paste a rule](#manual-cloudflare-rule) |
| I manage the origin server | [NGINX, Apache, Caddy and HAProxy](#web-servers) |
| I need a plain IP blocklist | [Crawler IPs](crawlers/ips.txt) · [All known networks](all/ips.txt) |
| I manage a Linux firewall | [nftables rules and rollback](#linux-nftables) |

> [!TIP]
> For a public site, start with **crawler IPs + three robot names**. This blocks ClaudeBot, Claude-SearchBot and Claude-User even when they use an unlisted IP. It can also prevent your pages from appearing in Claude search results.

## Cloudflare WAF

### 1. Get a credential

Open [Cloudflare API Tokens](https://dash.cloudflare.com/profile/api-tokens) and follow the [custom token guide](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/). Give the token two policies (start from scratch to make custom policy):

- **Zone policy → Zone: Read**
- **Zone policy → Zone WAF: Edit**

Limit zone resources to the sites you want to manage. Copy the token when Cloudflare displays it.

Already have a Global API Key? Choose option 2 at the credential prompt and enter your Cloudflare email. A scoped token limits access to the selected site.

### 2. Start the wizard

Install [Python 3.10+](https://www.python.org/downloads/) and Git. No pip packages are required.

```sh
git clone https://github.com/xaronnn/anthropic-ip-blocklist.git
cd anthropic-ip-blocklist
./cloudflare.sh
```

On Windows, use Git Bash or run `py -3 cloudflare_waf.py` from PowerShell inside the project folder. If you downloaded a ZIP, extract it first and run `sh cloudflare.sh` on Linux or macOS.

### 3. Preview and confirm

No configuration file is required. A first run looks like this.

```text
Zone domain (example.com): example.com
Zone: example.com (all proxied hostnames)
What should be blocked?
  1. Crawler IPs + three robot names (recommended for websites)
  2. All listed IPs + four names (may interrupt integrations)
  3. Four User-Agent names only
  4. Crawler IPs only
  5. All listed IPs only
Choose [1]: 1
Which Cloudflare credential do you have?
  1. API Token (recommended)
  2. Global API Key + email
Choose [1]: 1
Cloudflare API Token (hidden, paste and press Enter):
```

Use the zone name shown in Cloudflare, such as `example.com`. Paste the secret once and press Enter. The terminal stays blank while you type. The wizard displays the proposed expression, then asks for confirmation. **Enter cancels. Type `y` to deploy.** An identical rule returns `Unchanged`.

> [!IMPORTANT]
> The Block rule covers **all proxied hostnames in the selected zone**. The script manages one rule with reference `anthropic_ip_blocklist_v1` through the [Cloudflare Rulesets API](https://developers.cloudflare.com/waf/custom-rules/create-api/). Applying another policy replaces its expression and enables the rule. Other rules stay in place.

### Save settings locally with .env

For repeated use, copy [`.env.example`](.env.example) to `.env` beside `cloudflare.sh`. Skip this step if you already have a file.

```sh
cp -n .env.example .env
chmod 600 .env
```

Open `.env` in a text editor. Choose one method and replace the sample values.

**Option A · Scoped API token**

```dotenv
CF_DOMAIN=example.com
CF_API_TOKEN=replace_with_your_token
```

**Option B · Global API Key**

```dotenv
CF_DOMAIN=example.com
CF_API_EMAIL=admin@example.com
CF_API_KEY=replace_with_your_key
```

Leave a secret blank to enter it at the terminal each time. The wizard never writes secrets to disk. The file stores plain text and Git ignores it. Keep it outside public web directories and never share it in logs, screenshots or issues.

- A command-line domain overrides `CF_DOMAIN`. Exported environment variables override the same keys in the file.
- A token takes priority if both methods are configured. Use `--email admin@example.com` to select Global API Key authentication explicitly.
- Use one assignment per line. Quotes and full-line comments are supported. Shell commands and variable expansion are disabled.

### Repeatable commands

With saved settings, use explicit flags to skip the wizard. Commands without `--apply` or `--remove` only preview the policy.

```sh
./cloudflare.sh --preview --match both              # inspect the recommended rule
./cloudflare.sh --match both --apply                # crawler IPs or three names
./cloudflare.sh --match both --profile all --apply  # all IPs or four names
./cloudflare.sh --match ua --apply                  # four names only
./cloudflare.sh --match ip --apply                  # crawler IPs only
./cloudflare.sh --remove                            # delete the managed rule
```

For compatibility, explicit commands default to `--profile crawlers --match ip`. The guided menu recommends combined filtering. For unattended jobs, supply the domain and credentials in advance. Missing values stop the command when there is no interactive terminal.

### Manual Cloudflare rule

Choose [crawler IPs + three names](crawlers/combined/cloudflare.txt), [all IPs + four names](all/combined/cloudflare.txt), [headers only](user-agents/cloudflare.txt), [crawler IPs](crawlers/cloudflare.txt) or [all IPs](all/cloudflare.txt). Paste the expression into a WAF custom rule, select **Block** and deploy. Manually created rules are separate from the wizard's rule.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| No characters appear when pasting | Hidden input is active. Press Enter once. |
| No accessible zone | Copy the zone name from the dashboard and check the token's resource scope. |
| HTTP 401 or 403 during setup | Check token permissions. A Global API Key also needs the account email. |
| A request still succeeds | Check proxy status, earlier Skip rules and the [HTTP test](#verify-an-installed-policy). |
| A legitimate integration stops working | Switch from `all` to the crawler policy or remove the managed rule. |

## Choose a policy

| Policy | Plain CIDRs | Included sources |
| --- | --- | --- |
| [crawlers](crawlers/) | [Download](https://raw.githubusercontent.com/xaronnn/anthropic-ip-blocklist/main/crawlers/ips.txt) | Addresses in the [Claude crawler feed](https://claude.com/crawling/bots.json) |
| [all](all/) | [Download](https://raw.githubusercontent.com/xaronnn/anthropic-ip-blocklist/main/all/ips.txt) | Crawler addresses, [outbound service networks](https://platform.claude.com/docs/en/api/ip-addresses) and observed routes for Anthropic ASNs |

Start with **crawlers** for a public website. The broader policy can interrupt MCP integrations, file downloads and other customer requests. Addresses can be shared. A network match cannot identify a specific bot, customer or request purpose.

## User-Agent filtering

Choose **one directory** per deployment. Existing IP-only files and commands keep their original behavior. Combined rules deny a request when **either** its IP or its User-Agent matches.

| Directory | IP coverage | Header coverage |
| --- | --- | --- |
| [crawlers/combined](crawlers/combined/) | Crawler feed | Three robots |
| [all/combined](all/combined/) | Full network list | Three robots and hosted browsers |
| [user-agents](user-agents/) | None | Three robots and hosted browsers |

| Identifier | Traffic affected |
| --- | --- |
| `ClaudeBot` | Crawling for model development |
| `Claude-SearchBot` | Search discovery and indexing |
| `Claude-User` | Fetches requested by a user |
| `Claude-Agent` | Hosted browser sessions, including an identifier inside a browser string |

See [Anthropic robots](https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler) and [hosted browser identification](https://support.claude.com/en/articles/18234133-how-do-anthropic-hosted-browsers-identify-themselves-when-they-browse-the-web-on-a-user-s-behalf).

Matching is a case-insensitive substring search. Version numbers and surrounding browser text are allowed. A client named `MyClaudeBotTest` also matches. A generic `Claude` string or missing header alone passes this check. Headers are easy to change. Even the combined policy can miss clients using unlisted addresses and different names. IP overlap can also block hosted browsers under the crawler policy.

## Web servers

| Server | IP + three robots | IP + four names | Headers only |
| --- | --- | --- | --- |
| NGINX | [include](crawlers/combined/nginx.conf) | [include](all/combined/nginx.conf) | [include](user-agents/nginx.conf) |
| Apache 2.4 | [RequireAll](crawlers/combined/apache.conf) | [RequireAll](all/combined/apache.conf) | [RequireAll](user-agents/apache.conf) |
| Caddy | [import](crawlers/combined/Caddyfile) | [import](all/combined/Caddyfile) | [import](user-agents/Caddyfile) |
| HAProxy | [ACL](crawlers/combined/haproxy.cfg) | [ACL](all/combined/haproxy.cfg) | [ACL](user-agents/haproxy.cfg) |

The snippets below assume a direct client connection. Behind a CDN, filter at the edge or configure trusted proxies and real client IP handling first. Never trust arbitrary forwarded headers. Caddy's `remote_ip` and HAProxy's `src` match the connection peer.

Run the commands from the repository root. Examples assume Ubuntu 24.04, systemd and the packaged server paths. Back up existing configuration files before editing them. Install only the snippet for your server. Test before reloading. To revert, remove the include or inserted lines, validate and reload.

### NGINX

Inside the target `server` or `location` block, before any broad allow rule:

```nginx
include /etc/nginx/snippets/anthropic.conf;
```

```sh
sudo install -D -m 644 crawlers/combined/nginx.conf /etc/nginx/snippets/anthropic.conf
sudo nginx -t && sudo systemctl reload nginx
```

Keep the User-Agent check in the server block. Locations with their own access directives need the IP deny list repeated before broad allow rules. A location-only include must be in a regular location, outside any existing if block. A rewrite-phase `return` can also bypass access checks.

### Apache HTTP Server 2.4

For an otherwise public site with `mod_authz_core` and `mod_authz_host`, copy [apache.conf](crawlers/combined/apache.conf) to the path below and add this inside the virtual host.

```apache
<Directory "/var/www/html">
    Include /etc/apache2/anthropic.conf
</Directory>
```

Adjust the document root. For a public site, install the file and reload after validation.

```sh
sudo install -m 644 crawlers/combined/apache.conf /etc/apache2/anthropic.conf
sudo apache2ctl configtest && sudo systemctl reload apache2
```

**Do not stack two public Apache snippets in one directory.** When using both projects, keep one `RequireAll` with a single `Require all granted` and both sets of negative IP and header checks. See [Apache authorization merging](https://httpd.apache.org/docs/2.4/mod/mod_authz_core.html#authmerging).

The snippet grants public access outside the list. **On protected paths**, keep existing authentication requirements and combine the negative IP and header conditions with them inside a single `RequireAll`.

### Caddy 2

Copy [Caddyfile](crawlers/combined/Caddyfile) to `/etc/caddy/anthropic.caddy`. Import it inside the site block.

```caddy
example.com {
    import /etc/caddy/anthropic.caddy
    reverse_proxy localhost:8080
}
```

Replace the hostname and upstream with your own, then run

```sh
sudo install -m 644 crawlers/combined/Caddyfile /etc/caddy/anthropic.caddy
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && sudo systemctl reload caddy
```

### HAProxy

Insert all lines from [haproxy.cfg](crawlers/combined/haproxy.cfg) into an HTTP frontend before terminal request actions. Use the frontend that terminates HTTP or HTTPS. A TCP passthrough frontend cannot inspect User-Agent headers.

```sh
sudo haproxy -c -f /etc/haproxy/haproxy.cfg && sudo systemctl reload haproxy
```

### Verify an installed policy

Use an uncached public path that normally returns 200 from a client outside the IP list. Test the edge and origin separately when possible.

```sh
for ua in 'Mozilla/5.0' 'ClaudeBot/1.0' 'Claude-SearchBot' 'Claude-User' 'Mozilla/5.0 (Claude-Agent/1.0)'; do
  printf '%s ' "$ua"
  curl -sS -o /dev/null -w '%{http_code}\n' -A "$ua" https://example.com/
done
```

Full combined and header-only policies should return 200 followed by four 403s. Crawler combined should allow the last request. If all pass, check the active virtual host, rule order, caches and whether an upstream proxy rewrites the header.

## Linux nftables

The nftables exports remain IP-only. Apply header rules where HTTP is decoded after TLS termination.

Host input filtering affects every port and protocol, including replies. Forwarded container traffic may bypass this hook. Keep console access available.

```sh
sudo nft --check -f crawlers/anthropic.nft
sudo nft -f crawlers/anthropic.nft
sudo nft list table inet anthropic_crawlers
```

To roll back, remove any persistent include first, then run this separately.

```sh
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
git diff -- data all crawlers user-agents
```

The weekly [refresh job](.github/workflows/refresh.yml) commits only when a policy changes. Review changes and redeploy your chosen files or rerun the Cloudflare command. Updating the repository leaves installed rules untouched.

Based on the network inventory design of Robotic (de5a80d). Independent project, unaffiliated with Anthropic.
