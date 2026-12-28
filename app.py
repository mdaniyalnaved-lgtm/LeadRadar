import json, os, threading, time, secrets, webbrowser, argparse
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
from urllib.error import HTTPError
from core import *

class App:
 def __init__(self,db):
  self.db=db; self.lock=threading.Lock();self.last=0;self.running=False;self.token=secrets.token_urlsafe(32);self.check_lock=threading.Lock();self.last_check=0
  with db.connect() as c:
   c.execute("UPDATE runs SET status='Interrupted',detail='Restart application and retry manually' WHERE status='Running'")
   latest=c.execute('SELECT started FROM runs ORDER BY id DESC LIMIT 1').fetchone()
   if latest:self.last=datetime.fromisoformat(latest['started']).timestamp()
 def discover(self,v):
  area,category=v.get('area'),v.get('category')
  if area not in AREAS or category not in CATEGORIES:raise ValueError('Select a valid area and category')
  with self.lock:
   if self.running:raise ValueError('Discovery already running')
   remaining=int(120-(time.time()-self.last))
   if remaining>0:raise ValueError(f'Please wait {remaining}s before another request')
   self.last=time.time();self.running=True;rid=self.db.start_run(area,category)
  def work():
   try:
    rows=fetch_osm(area,category);result=self.db.add(rows);self.db.finish_run(rid,'Complete',f"{result['added']} added · {result['merged']} merged · {result['skipped']} skipped",len(rows))
   except HTTPError as e:
    if e.code in (429,503):self.last=time.time()+180
    self.db.finish_run(rid,'Failed',f'Source HTTP {e.code}. Wait before retrying or use an offline import.')
   except Exception as e:self.db.finish_run(rid,'Failed',str(e)[:250])
   finally:
    with self.lock:self.running=False
  threading.Thread(target=work,daemon=True).start();return {'id':rid}
 def demo(self):
  rows=json.loads((ROOT/'data/demo.json').read_text(encoding='utf8'));return self.db.add(rows)
 def handler(self):
  app=self
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*args):pass
   def send(self,body,status=200,ctype='application/json; charset=utf-8',filename=None):
    if isinstance(body,(dict,list)):body=json.dumps(body,ensure_ascii=False).encode()
    if isinstance(body,str):body=body.encode()
    self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'");self.send_header('Referrer-Policy','no-referrer')
    if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
    self.end_headers();self.wfile.write(body)
   def allowed(self):
    return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
   def do_GET(self):
    if not self.allowed():return self.send({'error':'Invalid host'},403)
    p=urlsplit(self.path);f={k:v[0] for k,v in parse_qs(p.query).items()}
    try:
     if p.path=='/':return self.send((ROOT/'static/index.html').read_text(encoding='utf8'),ctype='text/html; charset=utf-8')
     if p.path in ('/app.js','/style.css'):return self.send((ROOT/'static'/p.path[1:]).read_bytes(),ctype='text/javascript' if p.path.endswith('.js') else 'text/css')
     if p.path=='/api/config':return self.send({'token':app.token,'areas':list(AREAS),'categories':list(CATEGORIES),'stages':STAGES,'sheets':bool(os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))})
     if p.path=='/api/stats':return self.send(app.db.stats())
     if p.path=='/api/runs':return self.send(app.db.runs())
     if p.path=='/api/business':
      rows=app.db.rows(f);page=max(1,int(f.get('page',1)));return self.send({'rows':rows[(page-1)*25:page*25],'total':len(rows)})
     if p.path=='/api/detail':return self.send(app.db.get(int(f['id'])))
     if p.path in ('/api/export.csv','/api/export.xlsx'):
      rows=app.db.rows(f);xlsx=p.path.endswith('xlsx');return self.send(xlsx_bytes(rows) if xlsx else csv_bytes(rows),ctype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if xlsx else 'text/csv; charset=utf-8',filename='LeadRadar-businesses.'+('xlsx' if xlsx else 'csv'))
     self.send({'error':'Not found'},404)
    except Exception as e:self.send({'error':str(e)[:300]},400)
   def do_POST(self):
    if not self.allowed() or self.headers.get('X-LeadRadar-Token')!=app.token:return self.send({'error':'Invalid request token'},403)
    try:
     size=int(self.headers.get('Content-Length','0'))
     if size<0 or size>32_000_000:raise ValueError('Invalid request size (32 MB maximum)')
     v=json.loads(self.rfile.read(size));p=urlsplit(self.path).path
     if p=='/api/demo':result=app.demo()
     elif p=='/api/clear-demo':app.db.remove_demo();result={'ok':True}
     elif p=='/api/discover':result=app.discover(v)
     elif p=='/api/import':
      if v.get('permission') is not True:raise ValueError('Confirm dataset rights before importing')
      if v.get('kind') not in ('osm','csv'):raise ValueError('Invalid dataset type')
      result=app.db.add(import_data(v['content'],v['kind'],clean(v.get('source')) or 'Licensed import'))
     elif p=='/api/update':result=app.db.update(int(v['id']),v)
     elif p=='/api/check':
      r=app.db.get(int(v['id']))
      if not r['website']:raise ValueError('No website listed')
      if r['source']=='Demo':raise ValueError('Demo sites are fictional')
      with app.check_lock:
       if time.time()-app.last_check<10:raise ValueError('Please wait 10 seconds between checks')
       app.last_check=time.time();status=check_website(r['website'])
      result=app.db.update(r['id'],{'website_status':status})
     elif p=='/api/sheets':
      if v.get('confirm') is not True:raise ValueError('Confirm external transfer')
      rows=app.db.rows(v.get('filters'));result={'updatedRows':sheets_append(rows,v['spreadsheet'],v['tab'])}
     else:return self.send({'error':'Not found'},404)
     self.send(result)
    except Exception as e:self.send({'error':str(e)[:300]},400)
  return Handler

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);parser.add_argument('--no-browser',action='store_true');parser.add_argument('--db',default=str(ROOT/'data/leadradar.sqlite'));a=parser.parse_args()
 Path(a.db).parent.mkdir(parents=True,exist_ok=True)
 app=App(DB(a.db));server=ThreadingHTTPServer(('127.0.0.1',a.port),app.handler());url=f'http://127.0.0.1:{server.server_port}'
 print(f'LeadRadar is running at {url} — press Ctrl+C to close.',flush=True)
 if not a.no_browser:threading.Timer(.6,lambda:webbrowser.open(url)).start()
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
if __name__=='__main__':main()
