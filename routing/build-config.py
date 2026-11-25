#!/usr/bin/env python3
import argparse,json,os

def build(config, rule_path):
    tags={o.get('tag') for o in config['outbounds']}
    if not {'direct','proxy'} <= tags: raise ValueError('direct/proxy outbounds required')
    suffix=['ru','xn--p1ai']
    config['dns']={
        'servers':[
            {'type':'https','tag':'dns-remote','server':'1.1.1.1','path':'/dns-query','tls':{'enabled':True,'server_name':'cloudflare-dns.com'},'detour':'proxy'},
            {'type':'https','tag':'dns-direct','server':'8.8.8.8','path':'/dns-query','tls':{'enabled':True,'server_name':'dns.google'},'detour':'direct'}],
        'rules':[{'domain_suffix':suffix,'server':'dns-direct'}, {'rule_set':['loyal-category-ru'],'server':'dns-direct'}],
        'final':'dns-remote','reverse_mapping':True}
    route=config.setdefault('route',{})
    route.update({'final':'proxy','default_domain_resolver':'dns-direct',
      'rules':[{'action':'sniff'}, {'protocol':'dns','action':'hijack-dns'},
       {'domain_suffix':suffix,'action':'route','outbound':'direct'},
       {'rule_set':['loyal-category-ru'],'action':'route','outbound':'direct'},
       {'ip_cidr':['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16','224.0.0.0/4','255.255.255.255/32'],'action':'route','outbound':'direct'}],
      'rule_set':[{'type':'local','tag':'loyal-category-ru','format':'binary','path':rule_path}]})
    return config
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);p.add_argument('--rules',required=True);a=p.parse_args()
    data=build(json.load(open(a.input)),a.rules)
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f,indent=2);f.write('\n')
