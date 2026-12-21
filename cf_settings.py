"""Read a small, literal .env format without running shell commands."""
import getpass
import os
import re
import sys
import warnings

from build import ROOT

FIELDS = ("CF_DOMAIN", "CF_API_TOKEN", "CF_API_EMAIL", "CF_API_KEY")


def settings(path=ROOT / ".env"):
    values = {}
    if path.is_file():
        for line_no, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            name, sep, value = line.partition("=")
            name = name.strip()
            value = value.strip()
            if name not in FIELDS:
                continue
            if not sep or name in values:
                raise ValueError(f"Check .env line {line_no} for a duplicate or missing '='.")
            if value.startswith(("'", '"')):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError(f"Unclosed quote in .env line {line_no}.")
                value = value[1:-1]
            values[name] = value
    return {k: os.getenv(k, values.get(k, "")).strip() for k in FIELDS}


def ask(label, secret=False):
    if not sys.stdin.isatty():
        raise ValueError(f"Missing {label}. Set it in .env or run in a terminal.")
    while True:
        if secret:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                try:
                    value = getpass.getpass(label + " (hidden, paste and press Enter): ")
                except getpass.GetPassWarning:
                    raise ValueError("Cannot hide input here. Use a terminal or .env.") from None
        else:
            value = input(label + ": ")
        if value.strip():
            return value.strip()
        print("Please enter a value.")


def choose(question, options):
    print(question)
    for index, label in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        answer = input("Choose [1]: ").strip() or "1"
        if answer in map(str, range(1, len(options) + 1)):
            return int(answer)
        print("Enter one of the numbers above.")


def zone_name(raw):
    domain = raw.strip().lower().rstrip(".").encode("idna").decode()
    if len(domain) > 253 or "." not in domain or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
        for part in domain.split(".")
    ):
        raise ValueError("Use the Cloudflare zone name, e.g. example.com without https:// or a path.")
    return domain


def credentials(cfg, email=None):
    token, key = cfg["CF_API_TOKEN"], cfg["CF_API_KEY"]
    use_key = bool(email or (not token and (key or cfg["CF_API_EMAIL"])))
    if not use_key and not token and sys.stdin.isatty():
        use_key = choose("Which Cloudflare credential do you have?",
                         ["API Token (recommended)", "Global API Key + email"]) == 2
    if use_key:
        account = email or cfg["CF_API_EMAIL"] or ask("Cloudflare account email")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+", account):
            raise ValueError("Check your Cloudflare account email.")
        secret = key or ask("Cloudflare Global API Key", secret=True)
    else:
        secret = token or ask("Cloudflare API Token", secret=True)
    if not re.fullmatch(r"[!-~]+", secret):
        raise ValueError("Check your credential for spaces or unsupported characters.")
    if use_key:
        return {"X-Auth-Email": account, "X-Auth-Key": secret}
    return {"Authorization": "Bearer " + secret}
