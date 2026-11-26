#!/usr/bin/env python3
"""Build a candidate while preserving the user's TUN and proxy credentials."""
import argparse,json,os,pathlib
from policy import GROUPS, KINDS, read_policy

def build(config, rule_directory):
    tags={o.get('tag') for o in config['outbounds']}
    if not {'direct','proxy'} <= tags: raise ValueError('direct/proxy outbounds required')
    dns_rules=[]; route_rules=[{'action':'sniff'},{'protocol':'dns','action':'hijack-dns'}]
    sets=[]
    for group in GROUPS:
        for kind in KINDS:
            tag=f'user-{group}-{kind}'
            sets.append({'type':'local','tag':tag,'format':'binary','path':str(pathlib.Path(rule_directory)/f'{group}-{kind}.srs')})
        domain_match={'rule_set':[f'user-{group}-domain']}
        if group=='block': dns_rules.append(dict(domain_match,action='reject'))
        else: dns_rules.append(dict(domain_match,server='dns-direct' if group=='direct' else 'dns-remote'))
    # Domain decisions take precedence; resolve only unmatched domains for GeoIP.
    for kind in KINDS:
        if kind=='ip': route_rules.append({'action':'resolve','server':'dns-remote'})
        for group in GROUPS:
            match={'rule_set':[f'user-{group}-{kind}']}
            route_rules.append(dict(match,action='reject') if group=='block' else dict(match,action='route',outbound=group))
    config['dns']={'servers':[
        {'type':'https','tag':'dns-remote','server':'1.1.1.1','path':'/dns-query','tls':{'enabled':True,'server_name':'cloudflare-dns.com'},'detour':'proxy'},
        {'type':'https','tag':'dns-direct','server':'8.8.8.8','path':'/dns-query','tls':{'enabled':True,'server_name':'dns.google'}}],
        'rules':dns_rules,'final':'dns-remote','reverse_mapping':True}
    config.setdefault('route',{}).update({'rules':route_rules,'rule_set':sets,'final':'proxy','default_domain_resolver':'dns-direct'})
    return config
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);p.add_argument('--rules',required=True);a=p.parse_args()
    data=build(json.load(open(a.input)),a.rules)
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f,indent=2);f.write('\n')
