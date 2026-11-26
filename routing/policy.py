"""Strict user rules, shared by the compiler and config builder."""
import ipaddress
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
