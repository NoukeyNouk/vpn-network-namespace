#!/usr/bin/env python3
"""Extract category-ru from Loyalsoldier's protobuf; validate before atomic publish."""
import argparse, fcntl, hashlib, json, os, pathlib, subprocess, tempfile, urllib.request, ipaddress
from policy import read_policy, GROUPS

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

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--policy-dir', required=True)
    args=parser.parse_args()
    policy=read_policy(args.policy_dir)  # Fail before downloads or any publication.
    dest=pathlib.Path(args.output_dir); dest.mkdir(parents=True,exist_ok=True)
    with open(dest/'.update.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        databases={kind for rules in policy.values() for kind,value in rules if kind in ('geoip','geosite')}
        data={}; checksums={}; release={'tag_name':'no-remote-rules'}
        if databases:
            release=json.loads(fetch('https://api.github.com/repos/Loyalsoldier/v2ray-rules-dat/releases/latest',2_000_000))
            assets={a['name']:a['browser_download_url'] for a in release['assets']}
            for database in sorted(databases):
                name=database+'.dat'
                checksum=fetch(assets[name+'.sha256sum'],4096).decode().split()[0].lower()
                data[database]=fetch(assets[name],64_000_000)
                if hashlib.sha256(data[database]).hexdigest()!=checksum: raise ValueError('Checksum mismatch: '+name)
                checksums[database]=checksum
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            p=pathlib.Path(tmp); outputs=[]; counts={}
            for group in GROUPS:
                buckets={'domain':[], 'ip':[]}
                for kind,value in policy[group]:
                    if kind in ('geosite','geoip'):
                        rules=extract(data[kind],value,kind)['rules']
                        bucket='ip' if kind=='geoip' else 'domain'
                    else:
                        rules=[{kind:[value]}]; bucket='ip' if kind=='ip_cidr' else 'domain'
                    buckets[bucket].extend(rules)
                for bucket,rules in buckets.items():
                    name=f'{group}-{bucket}'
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
        print(json.dumps({'release':release['tag_name'],'sha256':checksums,'rule_counts':counts,'changed':changed}),flush=True)
if __name__=='__main__': main()
