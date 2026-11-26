import importlib.util,pathlib,unittest,copy,sys,tempfile,json,subprocess
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'routing'))
from policy import read_policy

def load(name,file):
 s=importlib.util.spec_from_file_location(name,ROOT/'routing'/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
u=load('updater','update-geosite.py');b=load('builder','build-config.py')
def integer(n):
 out=b''
 while n>127:out+=bytes([(n&127)|128]);n>>=7
 return out+bytes([n])
def string(n,data):return integer(n*8+2)+integer(len(data))+data
class Rules(unittest.TestCase):
 def test_all_domain_types(self):
  entry=string(1,b'CATEGORY-RU')
  for kind,value in enumerate([b'keyword',b'^test$',b'example.ru',b'exact.test']):
   entry+=string(2,b'\x08'+integer(kind)+string(2,value))
  result=u.extract(string(1,entry))['rules'][0]
  self.assertEqual(result,{'domain_keyword':['keyword'],'domain_regex':['^test$'],'domain_suffix':['example.ru'],'domain':['exact.test']})
 def test_geoip(self):
  entry=string(1,b'RU')+string(2,string(1,bytes([10,0,0,0]))+b'\x10\x08')
  self.assertEqual(u.extract(string(1,entry),'ru','geoip')['rules'],[{'ip_cidr':['10.0.0.0/8']}])
 def test_fail_closed(self):
  for data in [b'',b'\x0a\xff',string(1,string(1,b'OTHER'))]:
   with self.assertRaises(ValueError):u.extract(data)
 def test_policy(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)
   for g in ['block','proxy','direct']:(p/(g+'.txt')).write_text('')
   (p/'proxy.txt').write_text('# example\ngeosite:roscomnadzor\ngeoip:ru\ndomain:рф\n2001:db8::/32\n')
   r=read_policy(p)['proxy'];self.assertIn(('domain_suffix','xn--p1ai'),r);self.assertIn(('geoip','ru'),r)
   (p/'block.txt').write_text('bogus:ru')
   with self.assertRaises(ValueError):read_policy(p)
 def test_compilation_failure_preserves_all_live_files(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);policy=root/'policy';policy.mkdir();out=root/'out';out.mkdir()
   for group in ['block','proxy','direct']:
    (policy/(group+'.txt')).write_text('domain:example.org')
    for kind in ['domain','ip']:(out/f'{group}-{kind}.srs').write_bytes(b'PREVIOUS')
   with patch.object(sys,'argv',['update','--policy-dir',str(policy),'--output-dir',str(out)]), patch.object(u.subprocess,'run',side_effect=subprocess.CalledProcessError(1,'compile')):
    with self.assertRaises(subprocess.CalledProcessError):u.main()
   self.assertTrue(all(p.read_bytes()==b'PREVIOUS' for p in out.glob('*.srs')))
 def test_routing_preserves_proxy(self):
  original={'inbounds':[{'type':'tun','auto_route':False}], 'outbounds':[{'tag':'proxy','password':'TEST'},{'tag':'direct'}]}
  c=b.build(copy.deepcopy(original),'/rules')
  self.assertEqual(c['outbounds'],original['outbounds']);self.assertEqual(c['inbounds'],original['inbounds'])
  self.assertEqual(c['route']['final'],'proxy');self.assertEqual(c['dns']['final'],'dns-remote')
  self.assertNotIn('detour',c['dns']['servers'][1])
  self.assertEqual([r.get('action') for r in c['route']['rules']],['sniff','hijack-dns','reject','route','route','resolve','reject','route','route'])
  self.assertEqual(c['route']['rules'][2]['rule_set'],['user-block-domain'])
  self.assertEqual(len(c['route']['rule_set']),6)
 def test_pinned_download_rejects_unexpected_contents(self):
  with tempfile.TemporaryDirectory() as tmp:
   directory = pathlib.Path(tmp)
   (directory / 'release.json').write_text(json.dumps({'release': '123', 'sha256': {'geoip': '0' * 64}}))
   with patch.object(u, 'fetch', return_value=b'incorrect') as fetch:
    with self.assertRaisesRegex(ValueError, 'Checksum mismatch'):
     u.load_databases({'direct': [('geoip', 'ru')]}, directory)
    self.assertEqual(fetch.call_args.args[0], 'https://github.com/Loyalsoldier/v2ray-rules-dat/releases/download/123/geoip.dat')

 def test_portable_policy_matches_local_policy(self):
  with tempfile.TemporaryDirectory() as tmp:
   directory = pathlib.Path(tmp)
   (directory/'direct.txt').write_text('domain:ru\n31.44.9.207\n')
   (directory/'block.txt').write_text('full:blocked.ru\n')
   (directory/'proxy.txt').write_text('')
   split = directory/'split.json'
   with patch.object(sys, 'argv', ['update','--policy-dir',tmp,'--export-split',str(split)]):
    u.main()
   fragment = json.loads(split.read_text())
   self.assertEqual(set(fragment), {'dns', 'route'})
   route = fragment['route']
   self.assertEqual([s['tag'] for s in route['rule_set']], ['user-block-domain','user-direct-domain','user-direct-ip'])
   self.assertEqual([r['action'] for r in route['rules']], ['sniff','hijack-dns','reject','route','resolve','route'])
   self.assertEqual(route['rule_set'][-1]['rules'], [{'ip_cidr':['31.44.9.207/32']}])
   original = json.loads((ROOT/'config/client.json').read_text())
   imported = b.apply_fragment(copy.deepcopy(original), fragment)
   self.assertEqual(imported['outbounds'], original['outbounds'])
   self.assertEqual(imported['inbounds'], original['inbounds'])
   self.assertTrue(imported['route']['auto_detect_interface'])
   self.assertEqual(imported['dns']['rules'][0]['action'], 'reject')

 def test_committed_client_split_matches_export(self):
  base = json.loads((ROOT/'config/client.json').read_text())
  fragment = json.loads((ROOT/'config/split.json').read_text())
  committed = json.loads((ROOT/'config/client-split.json').read_text())
  self.assertEqual(b.apply_fragment(base, fragment), committed)

if __name__=='__main__':unittest.main()
