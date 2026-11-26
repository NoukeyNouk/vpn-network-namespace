#!/usr/bin/env python3
"""Extract category-ru from Loyalsoldier's protobuf; validate before atomic publish."""
import re
import argparse, fcntl, hashlib, json, os, pathlib, subprocess, tempfile, urllib.request, ipaddress
from policy import read_policy, routing_fragment, write_json

def varint(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= len(data): raise ValueError('Truncated protobuf')
        byte = data[pos]; pos += 1; value |= (byte & 127) << shift
        if not byte & 128: return value, pos
    raise ValueError('Invalid varint')

def fields(data):
    pos = 0
    while pos < len(data):
        tag, pos = varint(data, pos); number, wire = tag >> 3, tag & 7
        if not number: raise ValueError('Invalid field')
        if wire == 0: value, pos = varint(data, pos)
        elif wire in (1, 2, 5):
            if wire == 2: size, pos = varint(data, pos)
            else: size = 8 if wire == 1 else 4
            if pos + size > len(data): raise ValueError('Truncated field')
            value = data[pos:pos+size]; pos += size
        else: raise ValueError('Unsupported protobuf wire type')
        yield number, value

def extract(data, category="category-ru", database="geosite"):
    keys = {0:'domain_keyword', 1:'domain_regex', 2:'domain_suffix', 3:'domain'}
    result = {}
    found = False
    for number, entry in fields(data):
        if number != 1: continue
        items = list(fields(entry))
        if not any(n == 1 and v.decode().lower() == category for n,v in items): continue
        found = True
        if database == 'geoip':
            if any(n == 3 and v for n, v in items): raise ValueError('Inverse GeoIP not supported')
            for n, cidr in items:
                if n != 2: continue
                parts = dict(fields(cidr))
                address = ipaddress.ip_address(parts[1])
                network = ipaddress.ip_network(f'{address}/{parts.get(2,0)}', strict=False)
                result.setdefault('ip_cidr', []).append(str(network))
            continue
        for n, domain in items:
            if n != 2: continue
            parts = dict(fields(domain)); kind = parts.get(1, 0)
            if kind not in keys: raise ValueError('Unknown domain type')
            value = parts[2].decode()
            if not value: raise ValueError('Empty domain')
            result.setdefault(keys[kind], []).append(value)
    if not found or not result: raise ValueError(f'{database}:{category} missing or empty')
    return {'version':3,'rules':[{k:sorted(set(v)) for k,v in result.items()}]}

def fetch(url, limit):
    req = urllib.request.Request(url, headers={'User-Agent':'MegaVPN-rule-updater'})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read(limit+1)
    if len(data) > limit: raise ValueError('Download exceeds size limit')
    return data

def load_databases(policy, directory):
    kinds = {kind for rules in policy.values() for kind, _ in rules if kind in ("geoip", "geosite")}
    data = {}
    checksums = {}
    if not kinds:
        return data, checksums, "no-remote-rules"
    lock = json.loads((directory / "release.json").read_text())
    release = lock["release"]
    if not re.fullmatch(r"[0-9]+", release):
        raise ValueError("Invalid release in release.json")
    base = f"https://github.com/Loyalsoldier/v2ray-rules-dat/releases/download/{release}"
    for kind in sorted(kinds):
        checksum = lock["sha256"][kind]
        data[kind] = fetch(f"{base}/{kind}.dat", 64_000_000)
        if hashlib.sha256(data[kind]).hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch: {kind}.dat")
        checksums[kind] = checksum
    return data, checksums, release


def collect_rules(policy, data):
    result = {}
    for group, entries in policy.items():
        buckets = {"domain": [], "ip": []}
        for kind, value in entries:
            if kind in ("geosite", "geoip"):
                rules = extract(data[kind], value, kind)["rules"]
            else:
                rules = [{kind: [value]}]
            bucket = "ip" if kind in ("geoip", "ip_cidr") else "domain"
            buckets[bucket].extend(rules)
        for bucket, rules in buckets.items():
            result[f"{group}-{bucket}"] = rules
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy-dir", required=True, type=pathlib.Path)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--output-dir", type=pathlib.Path)
    target.add_argument("--export-split", type=pathlib.Path, help="write portable sing-box DNS and route JSON")
    args = parser.parse_args()
    policy = read_policy(args.policy_dir)
    if args.export_split:
        data, _, _ = load_databases(policy, args.policy_dir)
        sets = [{"type": "inline", "tag": f"user-{name}", "rules": rules}
                for name, rules in collect_rules(policy, data).items() if rules]
        write_json(args.export_split, routing_fragment(sets), mode=0o644)
        return
    dest = args.output_dir
    dest.mkdir(parents=True, exist_ok=True)
    with open(dest / ".update.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data, checksums, release = load_databases(policy, args.policy_dir)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            p=pathlib.Path(tmp); outputs=[]; counts={}
            for name, rules in collect_rules(policy, data).items():
                source=p/(name+'.json'); source.write_text(json.dumps({'version':3,'rules':rules}))
                binary=p/(name+'.srs')
                subprocess.run(['sing-box','rule-set','compile',str(source),'-o',str(binary)],check=True,capture_output=True)
                binary.chmod(0o644); outputs.append(binary); counts[name]=len(rules)
            # All six files are validated before publishing any of them.
            # Replacement is atomic per file; multi-file reload is not transactional.
            changed=[]
            for binary in outputs:
                target=dest/binary.name
                if not target.exists() or target.read_bytes()!=binary.read_bytes():
                    os.replace(binary,target); changed.append(target.name)
        print(json.dumps({'release':release,'sha256':checksums,'rule_counts':counts,'changed':changed}),flush=True)
if __name__=='__main__': main()
