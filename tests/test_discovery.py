"""Regression coverage for the actual HTTP discovery flow (local fixture upstream)."""
import json, tempfile, threading, time, unittest, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from core import DB, AREAS, fetch_osm, parse_osm_response, retry_after_seconds, overpass_query
from app import App, make_server

class Upstream(BaseHTTPRequestHandler):
 body={'elements':[{'type':'node','id':123,'lat':21.54,'lon':39.17,'tags':{'name':'Fixture café','name:ar':'مقهى تجريبي','amenity':'cafe'}}]}
 status=200
 seen=[]
 def log_message(self,*args):pass
 def do_POST(self):
  self.__class__.seen.append(self.rfile.read(int(self.headers['Content-Length'])))
  raw=json.dumps(self.body).encode()
  self.send_response(self.status);self.send_header('Content-Length',str(len(raw)));self.send_header('Content-Type','application/json')
  if self.status==429:self.send_header('Retry-After','420')
  self.end_headers();self.wfile.write(raw)
def serve(s):
 t=threading.Thread(target=s.serve_forever,daemon=True);t.start();return t

class DiscoveryTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=DB(Path(self.tmp.name)/'test.sqlite');self.app=App(self.db)
  Upstream.status=200;Upstream.seen=[]
  self.upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream);self.upthread=serve(self.upstream)
  self.server=make_server(self.app,0);self.thread=serve(self.server)
  self.base=f'http://127.0.0.1:{self.server.server_port}'
  self.fixture=f'http://127.0.0.1:{self.upstream.server_port}'
  self.area=list(AREAS)[1]
 def tearDown(self):
  self.server.shutdown();self.server.server_close();self.thread.join()
  self.upstream.shutdown();self.upstream.server_close();self.upthread.join()
  self.tmp.cleanup()
 def request(self,path,body=None,token=None):
  heads={'Content-Type':'application/json','X-LeadRadar-Token':token or self.app.token}
  req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=heads)
  with urllib.request.urlopen(req,timeout=5) as r:return json.load(r)
 def wait(self):
  for _ in range(200):
   if not self.app.running:return
   time.sleep(.01)
  self.fail('Discovery worker did not finish')
 def test_live_http_fixture_success_and_idempotency(self):
  body={'area':self.area,'category':'food','request_id':'same-request'}
  with patch('core.OVERPASS_URL',self.fixture):
   config=self.request('/api/config')
   result=self.request('/api/discover',body,config['token'])
   self.wait()
   duplicate=self.request('/api/discover',body)
   self.assertEqual(result['id'],duplicate['id'])
  self.assertEqual(len(Upstream.seen),1)
  self.assertIn(b'out+body+center',Upstream.seen[0])
  run=self.request('/api/runs')[0];self.assertEqual(run['status'],'Complete')
  self.assertEqual(run['count'],1)
  r=self.request('/api/business?q=%D9%85%D9%82%D9%87%D9%89')['rows'][0]
  self.assertEqual(r['latitude'],21.54);self.assertEqual(r['name'],'Fixture café')
  self.assertGreater(self.request('/api/discovery-status')['cooldown'],0)
 def test_http_rate_limit_persisted(self):
  Upstream.status=429
  with patch('core.OVERPASS_URL',self.fixture):
   self.request('/api/discover',{'area':self.area,'category':'food'});self.wait()
  self.assertIn('429',self.request('/api/runs')[0]['detail'])
  self.assertGreater(self.app.discovery_status()['cooldown'],400)
  restarted=App(self.db);self.assertGreater(restarted.discovery_status()['cooldown'],400)
  with self.assertRaises(ValueError):restarted.discover({'area':self.area,'category':'food'})
 def test_bad_token_cannot_start_job(self):
  with self.assertRaises(urllib.error.HTTPError) as ctx:
   self.request('/api/discover',{'area':self.area,'category':'food'},'old-token')
  self.assertEqual(ctx.exception.code,403)
  self.assertEqual(json.loads(ctx.exception.read())['code'],'STALE_TOKEN')
  self.assertEqual(self.db.runs(),[])
 def test_local_health_and_busy_port(self):
  self.assertTrue(self.request('/api/health')['ok'])
  other=make_server(self.app,self.server.server_port)
  try:self.assertNotEqual(other.server_port,self.server.server_port)
  finally:other.server_close()
 def test_query_export(self):
  from urllib.parse import urlencode
  r=self.request('/api/query?'+urlencode({'area':self.area,'category':'food'}))
  self.assertIn('out body center;',r['query'])
  self.assertIn('^name(:ar|:en)?$',r['query'])
 def test_parse_errors(self):
  for data in (b'<html>Proxy error</html>', b'{"remark":"timeout","elements":[]}',b'{}',b'[]'):
   with self.subTest(data=data),self.assertRaises(ValueError):parse_osm_response(data)
  self.assertEqual(parse_osm_response(b'{"elements":[]}'),[])
 def test_retry_after(self):
  self.assertEqual(retry_after_seconds({'Retry-After':'900'}),900)
  self.assertEqual(retry_after_seconds({'Retry-After':'invalid'}),300)
if __name__=='__main__':unittest.main()
