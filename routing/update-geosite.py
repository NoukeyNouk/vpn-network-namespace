#!/usr/bin/env python3
"""Extract category-ru from Loyalsoldier's protobuf; validate before atomic publish."""
import argparse, fcntl, hashlib, json, os, pathlib, subprocess, tempfile, urllib.request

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

def extract(data):
    keys = {0:'domain_keyword', 1:'domain_regex', 2:'domain_suffix', 3:'domain'}
    result = {}
    found = False
    for number, entry in fields(data):
        if number != 1: continue
        items = list(fields(entry))
        if not any(n == 1 and v.decode().lower() == 'category-ru' for n,v in items): continue
        found = True
        for n, domain in items:
            if n != 2: continue
            parts = dict(fields(domain)); kind = parts.get(1, 0)
            if kind not in keys: raise ValueError('Unknown domain type')
            value = parts[2].decode()
            if not value: raise ValueError('Empty domain')
            result.setdefault(keys[kind], []).append(value)
    if not found or not result: raise ValueError('category-ru missing or empty')
    return {'version':3,'rules':[{k:sorted(set(v)) for k,v in result.items()}]}

def fetch(url, limit):
    req = urllib.request.Request(url, headers={'User-Agent':'MegaVPN-rule-updater'})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read(limit+1)
    if len(data) > limit: raise ValueError('Download exceeds size limit')
    return data

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--output-dir', required=True)
    args=parser.parse_args(); dest=pathlib.Path(args.output_dir); dest.mkdir(parents=True,exist_ok=True)
    with open(dest/'.update.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        release=json.loads(fetch('https://api.github.com/repos/Loyalsoldier/v2ray-rules-dat/releases/latest',2_000_000))
        assets={a['name']:a['browser_download_url'] for a in release['assets']}
        # Both downloads use the exact same immutable release URL.
        checksum=fetch(assets['geosite.dat.sha256sum'],4096).decode().split()[0].lower()
        data=fetch(assets['geosite.dat'],64_000_000)
        if hashlib.sha256(data).hexdigest()!=checksum: raise ValueError('Checksum mismatch')
        source=extract(data)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            p=pathlib.Path(tmp); (p/'rules.json').write_text(json.dumps(source))
            subprocess.run(['sing-box','rule-set','compile',str(p/'rules.json'),'-o',str(p/'category-ru.srs')],check=True,capture_output=True)
            target=dest/'category-ru.srs'; candidate=p/'category-ru.srs'
            changed=not target.exists() or target.read_bytes()!=candidate.read_bytes()
            if changed:
                candidate.chmod(0o644); os.replace(candidate,target)
        print(json.dumps({'release':release['tag_name'],'sha256':checksum,'entries':sum(len(v) for v in source['rules'][0].values()),'changed':changed}),flush=True)
if __name__=='__main__': main()
