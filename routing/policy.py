"""Strict user rules, shared by the compiler and config builder."""
import ipaddress
import json
import tempfile
import pathlib
import re

GROUPS = ('block', 'proxy', 'direct')
KINDS = ('domain', 'ip')

def read_policy(directory):
    result = {}
    for group in GROUPS:
        rules = []
        for number, raw in enumerate((pathlib.Path(directory) / (group + '.txt')).read_text().splitlines(), 1):
            value = raw.strip()
            if not value or value.startswith('#'): continue
            try:
                try:
                    network = ipaddress.ip_network(value, strict=False)
                    rules.append(('ip_cidr', str(network))); continue
                except ValueError: pass
                kind, value = value.split(':', 1)
                if not value or any(c.isspace() for c in value): raise ValueError('empty value or whitespace')
                if kind in ('geosite', 'geoip'):
                    value = value.lower()
                    if not re.fullmatch(r'[a-z0-9_-]+', value): raise ValueError('invalid category')
                elif kind in ('domain', 'full'):
                    value = value.rstrip('.').encode('idna').decode().lower()
                    if not re.fullmatch(r'[a-z0-9_-]+(?:\.[a-z0-9_-]+)*', value): raise ValueError('invalid domain')
                    kind = 'domain_suffix' if kind == 'domain' else 'domain'
                else: raise ValueError('supported: domain, full, geosite, geoip, IP/CIDR')
                rules.append((kind, value))
            except ValueError as error:
                raise ValueError(f'{group}.txt:{number}: {error}') from error
        result[group] = rules
    return result


def routing_fragment(rule_sets):
    """Build matching DNS and route policies for local SRS or portable inline sets."""
    tags = {rule_set["tag"] for rule_set in rule_sets}
    dns_rules = []
    route_rules = [{"action": "sniff"}, {"protocol": "dns", "action": "hijack-dns"}]
    for kind in KINDS:
        if kind == "ip":
            route_rules.append({"action": "resolve", "server": "dns-remote"})
        for group in GROUPS:
            tag = f"user-{group}-{kind}"
            if tag not in tags:
                continue
            match = {"rule_set": [tag]}
            if kind == "domain":
                resolver = "dns-direct" if group == "direct" else "dns-remote"
                dns_rules.append(dict(match, action="reject") if group == "block" else dict(match, server=resolver))
            route_rules.append(dict(match, action="reject") if group == "block" else dict(match, action="route", outbound=group))

    servers = [
        {"type": "https", "tag": "dns-remote", "server": "1.1.1.1", "path": "/dns-query",
         "tls": {"enabled": True, "server_name": "cloudflare-dns.com"}, "detour": "proxy"},
        {"type": "https", "tag": "dns-direct", "server": "8.8.8.8", "path": "/dns-query",
         "tls": {"enabled": True, "server_name": "dns.google"}},
    ]
    return {
        "dns": {"servers": servers, "rules": dns_rules, "final": "dns-remote", "reverse_mapping": True},
        "route": {"rules": route_rules, "rule_set": rule_sets, "final": "proxy", "default_domain_resolver": "dns-direct"},
    }


def write_json(path, document, mode=0o600):
    """Publish complete JSON atomically. Client profiles are private by default."""
    path = pathlib.Path(path)
    output = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False)
    temporary = pathlib.Path(output.name)
    try:
        with output:
            json.dump(document, output, indent=2)
            output.write("\n")
        temporary.chmod(mode)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
