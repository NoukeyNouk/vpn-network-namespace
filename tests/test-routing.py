import importlib.util,pathlib,unittest,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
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
 def test_fail_closed(self):
  for data in [b'',b'\x0a\xff',string(1,string(1,b'OTHER'))]:
   with self.assertRaises(ValueError):u.extract(data)
 def test_routing_preserves_proxy(self):
  original={'inbounds':[{'type':'tun','auto_route':False}], 'outbounds':[{'tag':'proxy','password':'TEST'},{'tag':'direct'}]}
  c=b.build(copy.deepcopy(original),'/rules.srs')
  self.assertEqual(c['outbounds'],original['outbounds']);self.assertEqual(c['inbounds'],original['inbounds'])
  self.assertEqual(c['route']['final'],'proxy')
  self.assertEqual(c['dns']['final'],'dns-remote')
  self.assertNotIn('detour',c['dns']['servers'][1])
  self.assertFalse(any('geoip' in r for r in c['route']['rules']))
  self.assertEqual(c['route']['rules'][2]['domain_suffix'],['ru','xn--p1ai'])
  self.assertTrue(any('224.0.0.0/4' in r.get('ip_cidr',[]) for r in c['route']['rules']))
if __name__=='__main__':unittest.main()
