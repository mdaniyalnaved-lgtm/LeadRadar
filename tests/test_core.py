import tempfile, unittest, json, io, csv, zipfile, threading, urllib.request, urllib.error
from pathlib import Path
from unittest.mock import patch
from core import *
from app import App
from http.server import ThreadingHTTPServer
class CoreTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=DB(Path(self.tmp.name)/'test.sqlite')
 def tearDown(self):self.tmp.cleanup()
 def test_osm(self):
  rows=list(osm_rows({'elements':[{'type':'node','id':2,'lat':21.5,'lon':39.2,'tags':{'name':'مقهى','name:en':'Cafe','amenity':'cafe','contact:phone':'+966000','website':'example.com'}},{'id':3,'tags':{'amenity':'cafe'}}]}))
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['name_ar'],'مقهى');self.assertEqual(self.db.add(rows)['added'],1)
  self.assertEqual(self.db.add(rows)['merged'],1);self.assertEqual(len(self.db.rows({'q':'مقهى'})),1)
  self.assertEqual(self.db.rows()[0]['website'],'https://example.com')
 def test_dedupe(self):
  self.db.add([dict(name='Café A',latitude=21.5,longitude=39.1,source='one',source_id='a')])
  self.db.add([dict(name='CAFÉ A',latitude=21.5001,longitude=39.1,source='two',source_id='b',email='shop@example.invalid')])
  self.db.add([dict(name='CAFÉ A',latitude=21.6,longitude=39.1,source='two',source_id='c')])
  self.assertEqual(len(self.db.rows()),2);self.assertEqual(len(self.db.get(1)['provenance']),2)
  self.assertEqual(self.db.get(1)['email'],'shop@example.invalid')
 def test_stage_and_filter(self):
  self.db.add([dict(name='Test',category='cafe',phone='+966',source='Import')]);r=self.db.rows()[0];self.assertEqual(r['score'],55)
  self.db.update(r['id'],{'stage':'Do not contact'});self.assertEqual(self.db.get(r['id'])['score'],0)
  self.assertEqual(len(self.db.rows({'category':'cafe','stage':'Do not contact'})),1)
 def test_export(self):
  self.db.add([dict(name='=2+2',name_ar='مقهى',phone='+966')]);rows=self.db.rows()
  self.assertIn("'=2+2",csv_bytes(rows).decode('utf-8-sig'));self.assertIn('مقهى',csv_bytes(rows).decode('utf-8-sig'))
  with zipfile.ZipFile(io.BytesIO(xlsx_bytes(rows))) as z:self.assertIsNone(z.testzip());self.assertIn('مقهى',z.read('xl/worksheets/sheet1.xml').decode())
 def test_import(self):
  self.assertEqual(import_data('name,category\nDemo,cafe','csv')[0]['name'],'Demo')
  with self.assertRaises(ValueError):import_data('wrong,category\nDemo,cafe','csv')
 def test_website_security(self):
  self.assertEqual(check_website('http://127.0.0.1'),'Blocked · unsafe URL')
  self.assertEqual(check_website('http://169.254.169.254'),'Blocked · unsafe URL')
  self.assertEqual(check_website('http://example.com:8080'),'Blocked · unsafe URL')
  self.assertEqual(website('javascript:alert(1)'),'')
 def test_query(self):
  self.assertIn('restaurant',overpass_query(next(iter(AREAS)),'food'))
  self.assertNotIn('restaurant',overpass_query(next(iter(AREAS)),'retail'))
 def test_demo(self):
  a=App(self.db);self.assertGreater(a.demo()['added'],0);self.assertEqual(a.demo()['added'],0);self.db.remove_demo();self.assertEqual(self.db.stats()['total'],0)
 def test_discovery_mock(self):
  a=App(self.db)
  with patch('app.fetch_osm',return_value=[dict(name='Fixture',source='OpenStreetMap',source_id='node/7')]):
   a.discover({'area':next(iter(AREAS)),'category':'all'})
   for _ in range(100):
    if not a.running:break
    time.sleep(.01)
  self.assertEqual(self.db.runs()[0]['status'],'Complete')
  with self.assertRaises(ValueError):a.discover({'area':next(iter(AREAS)),'category':'all'})
 def test_api(self):
  app=App(self.db);s=ThreadingHTTPServer(('127.0.0.1',0),app.handler());t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
  base='http://127.0.0.1:'+str(s.server_port)
  try:
   self.assertEqual(json.load(urllib.request.urlopen(base+'/api/stats'))['total'],0)
   req=urllib.request.Request(base+'/api/demo',data=b'{}',headers={'Content-Type':'application/json'})
   with self.assertRaises(urllib.error.HTTPError) as exc:urllib.request.urlopen(req)
   self.assertEqual(exc.exception.code,403)
   req.add_header('X-LeadRadar-Token',app.token);self.assertGreater(json.load(urllib.request.urlopen(req))['added'],0)
   self.assertTrue(urllib.request.urlopen(base+'/api/export.xlsx').read().startswith(b'PK'))
  finally:s.shutdown();s.server_close();t.join()
if __name__=='__main__':unittest.main()
