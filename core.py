"""Local business database, supported source adapters, safe exports and URL checks."""
import csv, io, json, sqlite3, re, unicodedata, math, time, os, zipfile, socket, ssl, http.client, ipaddress
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from email.utils import parsedate_to_datetime
from xml.sax.saxutils import escape

ROOT=Path(__file__).resolve().parent
CATEGORIES={'all':None,'food':['restaurant','cafe','fast_food','ice_cream','food_court'],'retail':['shop'],'fitness':['fitness_centre','sports_centre'],'beauty':['hairdresser','beauty','spa'],'professional':['office'],'health':['clinic','dentist','doctors','pharmacy'],'hospitality':['hotel','guest_house','hostel'],'automotive':['car','car_repair','tyres','car_parts'],'education':['language_school','training','driving_school']}
AREAS={'Jeddah (approximate city bounds)':[21.27,39.03,21.85,39.40],'Central / Al Aziziyah':[21.49,39.13,21.60,39.25],'North Jeddah':[21.60,39.05,21.85,39.28],'South Jeddah':[21.27,39.12,21.49,39.40]}
FIELDS=['name','name_ar','name_en','category','district','address','phone','email','website','latitude','longitude','source','source_id','source_url','license','observed_at','status','website_status','score','notes','stage']
STAGES=['New','Reviewing','Qualified','Contacted','Won','Not interested','Do not contact']
ATTR='© OpenStreetMap contributors — ODbL'
VERSION='0.1.1-alpha'
OVERPASS_URL='https://overpass-api.de/api/interpreter'
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def norm(s):
 s=unicodedata.normalize('NFKC',str(s or '')).casefold()
 s=re.sub(r'[\u064b-\u065f\u0670\u0640]','',s).translate(str.maketrans('أإآى','اااي'))
 return re.sub(r'[^\w]+',' ',s).strip()
def clean(v,n=500): return str(v or '').strip()[:n]
def website(v):
 v=clean(v,1000)
 if not v:return ''
 if '://' not in v:v='https://'+v
 try:
  p=urlsplit(v); port=p.port
  if port is not None and port not in (80,443):return ''
  return v if p.scheme in ('http','https') and p.hostname and not p.username and not p.password else ''
 except ValueError:return ''
def score(r):
 if r.get('status')=='closed' or r.get('stage')=='Do not contact':return 0
 s=45 if not r.get('website') else 0
 s+=35 if r.get('website_status') in ('HTTP error','Unreachable') else 0
 s+=10 if r.get('phone') or r.get('email') else 0
 s+=10 if r.get('address') or r.get('latitude') is not None else 0
 return min(100,s)
def distance(a,b):
 try:
  p,q=map(math.radians,[a['latitude'],b['latitude']]); dp=q-p; dl=math.radians(a['longitude']-b['longitude'])
  return 6371000*2*math.asin(min(1,math.sqrt(math.sin(dp/2)**2+math.cos(p)*math.cos(q)*math.sin(dl/2)**2)))
 except (ValueError,TypeError,KeyError):return float('inf')
def coordinate(v,lim):
 try:
  x=float(v);return x if math.isfinite(x) and -lim<=x<=lim else None
 except (ValueError,TypeError):return None
def normalized(row):
 r={f:clean(row.get(f),2000 if f=='notes' else 500) for f in FIELDS}
 r['name']=r['name'] or r['name_en'] or r['name_ar']
 r['website']=website(row.get('website'));r['latitude']=coordinate(row.get('latitude'),90);r['longitude']=coordinate(row.get('longitude'),180)
 r['status']=r['status'] or 'unknown';r['stage']=r['stage'] if r['stage'] in STAGES else 'New'
 r['website_status']=r['website_status'] or ('Listed · unverified' if r['website'] else 'Not listed')
 r['observed_at']=r['observed_at'] or now();r['score']=score(r)
 return r
class ClosingConnection(sqlite3.Connection):
 def __exit__(self,*exc):
  try:return super().__exit__(*exc)
  finally:self.close()

class DB:
 def __init__(self,path):
  self.path=path
  with self.connect() as c:
   c.execute('PRAGMA journal_mode=WAL')
   c.execute('CREATE TABLE IF NOT EXISTS businesses (id INTEGER PRIMARY KEY, '+','.join(f'{f} '+('REAL' if f in ('latitude','longitude') else 'INTEGER' if f=='score' else 'TEXT') for f in FIELDS)+', namekey TEXT)')
   c.execute('CREATE INDEX IF NOT EXISTS names ON businesses(namekey)')
   c.execute('CREATE TABLE IF NOT EXISTS provenance (source TEXT, source_id TEXT, business_id INTEGER, source_url TEXT, license TEXT, observed_at TEXT, PRIMARY KEY(source,source_id))')
   c.execute('CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, area TEXT, category TEXT, started TEXT, status TEXT, detail TEXT, count INTEGER DEFAULT 0)')
   c.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
 def connect(self):
  c=sqlite3.connect(self.path,timeout=15,factory=ClosingConnection);c.row_factory=sqlite3.Row;return c
 def add(self,rows):
  added=merged=skipped=0
  with self.connect() as c:
   for raw in rows:
    r=normalized(raw)
    if not r['name']:skipped+=1;continue
    key=norm(r['name']); existing=None
    if r['source'] and r['source_id']:
     existing=c.execute('SELECT b.* FROM businesses b JOIN provenance p ON p.business_id=b.id WHERE p.source=? AND p.source_id=?',(r['source'],r['source_id'])).fetchone()
    if not existing:
     for candidate in c.execute('SELECT * FROM businesses WHERE namekey=?',(key,)):
      if (candidate['source']=='Demo') != (r['source']=='Demo'):continue
      if distance(candidate,r)<70 or (r['address'] and norm(r['address'])==norm(candidate['address'])):
       existing=candidate;break
    if existing:
     combined=dict(existing)
     for f in FIELDS:
      if f not in ('stage','notes','score','website_status','source','source_id','license','source_url','observed_at') and (not combined.get(f) or combined.get(f)=='unknown') and r[f] not in ('',None):combined[f]=r[f]
     if not existing['website'] and combined['website']:combined['website_status']='Listed · unverified'
     combined['score']=score(combined)
     c.execute('UPDATE businesses SET '+','.join(f'{f}=?' for f in FIELDS)+' WHERE id=?',[combined[f] for f in FIELDS]+[existing['id']]);bid=existing['id'];merged+=1
    else:
     bid=c.execute('INSERT INTO businesses ('+','.join(FIELDS)+',namekey) VALUES ('+','.join('?' for _ in range(len(FIELDS)+1))+')',[r[f] for f in FIELDS]+[key]).lastrowid;added+=1
    if r['source'] and r['source_id']:c.execute('INSERT OR IGNORE INTO provenance VALUES (?,?,?,?,?,?)',(r['source'],r['source_id'],bid,r['source_url'],r['license'],r['observed_at']))
  return {'added':added,'merged':merged,'skipped':skipped}
 def rows(self,filters=None):
  f=filters or {}; q=norm(f.get('q'));out=[]
  with self.connect() as c:
   rows=c.execute('SELECT * FROM businesses ORDER BY score DESC,id DESC').fetchall()
   provenance={}
   for p in c.execute('SELECT * FROM provenance'):provenance.setdefault(p['business_id'],[]).append(dict(p))
  for row in rows:
   r=dict(row)
   if q and q not in norm(' '.join(str(r.get(k) or '') for k in ['name','name_ar','name_en','category','district','address'])):continue
   if f.get('category') and r['category']!=f['category']:continue
   if f.get('stage') and r['stage']!=f['stage']:continue
   if f.get('website')=='missing' and r['website']:continue
   if f.get('website')=='listed' and not r['website']:continue
   if f.get('source') and r['source']!=f['source']:continue
   r['provenance']=provenance.get(r['id'],[]);out.append(r)
  return out
 def get(self,id):
  with self.connect() as c:
   r=c.execute('SELECT * FROM businesses WHERE id=?',(id,)).fetchone()
   if not r:raise ValueError('Business not found')
   result=dict(r);result['provenance']=[dict(p) for p in c.execute('SELECT * FROM provenance WHERE business_id=?',(id,))];return result
 def update(self,id,changes):
  r=self.get(id)
  for f in ('stage','notes','website_status'):
   if f in changes:r[f]=clean(changes[f],2000)
  if r['stage'] not in STAGES:raise ValueError('Invalid stage')
  r['score']=score(r)
  with self.connect() as c:c.execute('UPDATE businesses SET stage=?,notes=?,website_status=?,score=? WHERE id=?',(r['stage'],r['notes'],r['website_status'],r['score'],id))
  return self.get(id)
 def remove_demo(self):
  with self.connect() as c:
   c.execute("DELETE FROM provenance WHERE business_id IN (SELECT id FROM businesses WHERE source='Demo')")
   c.execute("DELETE FROM businesses WHERE source='Demo'")
 def stats(self):
  rows=self.rows();cats={}
  for r in rows:cats[r['category']]=cats.get(r['category'],0)+1
  return {'total':len(rows),'missing':sum(not r['website'] for r in rows),'priority':sum(r['score']>=55 for r in rows),'contact':sum(bool(r['phone'] or r['email']) for r in rows),'categories':dict(sorted(cats.items(),key=lambda x:-x[1])),'demo':sum(r['source']=='Demo' for r in rows),'sources':sorted({r['source'] for r in rows})}
 def setting(self,key,default=''):
  with self.connect() as c:
   row=c.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone();return row['value'] if row else default
 def set_setting(self,key,value):
  with self.connect() as c:c.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,str(value)))
 def start_run(self,area,cat):
  with self.connect() as c:return c.execute('INSERT INTO runs(area,category,started,status,detail) VALUES (?,?,?,?,?)',(area,cat,now(),'Running','Waiting for source')).lastrowid
 def finish_run(self,id,status,detail,count=0):
  with self.connect() as c:c.execute('UPDATE runs SET status=?,detail=?,count=? WHERE id=?',(status,detail,count,id))
 def runs(self):
  with self.connect() as c:return [dict(r) for r in c.execute('SELECT * FROM runs ORDER BY id DESC LIMIT 30')]
def osm_rows(data):
 for e in data.get('elements',[]):
  t=e.get('tags',{});name=t.get('name') or t.get('name:ar') or t.get('name:en')
  if not name or t.get('disused')=='yes' or t.get('abandoned')=='yes':continue
  category=t.get('shop') or t.get('office') or t.get('tourism') or t.get('leisure') or t.get('amenity') or t.get('craft') or t.get('healthcare') or 'business'
  pos=e.get('center',e); sid=f"{e.get('type','node')}/{e.get('id')}"
  yield dict(name=name,name_ar=t.get('name:ar') or (name if re.search('[\u0600-\u06ff]',name) else ''),name_en=t.get('name:en') or (name if not re.search('[\u0600-\u06ff]',name) else ''),category=category.replace('_',' '),district=t.get('addr:suburb') or t.get('addr:district',''),address=' '.join(t.get(k,'') for k in ['addr:housenumber','addr:street','addr:city']).strip(),phone=t.get('contact:phone') or t.get('phone',''),email=t.get('contact:email') or t.get('email',''),website=t.get('contact:website') or t.get('website',''),latitude=pos.get('lat'),longitude=pos.get('lon'),source='OpenStreetMap',source_id=sid,source_url='https://www.openstreetmap.org/'+sid,license=ATTR,status='unknown')
def overpass_query(area,category):
 bbox=','.join(map(str,AREAS[area]))
 tags={'amenity':'restaurant|cafe|fast_food|ice_cream|food_court|clinic|dentist|doctors|pharmacy|language_school|training|driving_school','shop':'.+','office':'.+','craft':'.+','tourism':'hotel|guest_house|hostel','leisure':'fitness_centre|sports_centre','healthcare':'.+'}
 if category!='all':
  wanted=CATEGORIES[category]
  if category in ('retail','professional'):tags={wanted[0]:'.+'}
  elif category in ('beauty','automotive'):tags={'shop':'|'.join(wanted)}
  else:tags={k:'|'.join(x for x in wanted if x in v.split('|')) for k,v in tags.items() if v!='.+' and any(x in v.split('|') for x in wanted)}
 # Avoid unnamed geometries; body includes node coordinates and center covers ways/relations.
 return '[out:json][timeout:60];('+''.join(f'nwr["{k}"~"^({v})$"][~"^name(:ar|:en)?$"~".+"]({bbox});' for k,v in tags.items())+');out body center;'
def parse_osm_response(raw):
 try:data=json.loads(raw)
 except (ValueError,UnicodeError):raise ValueError('Overpass returned a non-JSON response (possibly a proxy or upstream error). Use offline import if this persists.')
 if not isinstance(data,dict):raise ValueError('Invalid Overpass response: expected an object')
 if data.get('remark'):raise ValueError('Source reported an incomplete response: '+str(data['remark'])[:180])
 if not isinstance(data.get('elements'),list):raise ValueError('Invalid Overpass response: missing elements array')
 return list(osm_rows(data))
def retry_after_seconds(headers,default=300):
 raw=headers.get('Retry-After') if headers else None
 if raw:
  try:return max(default,int(raw))
  except ValueError:
   try:return max(default,int(parsedate_to_datetime(raw).timestamp()-time.time()))
   except (ValueError,TypeError,OverflowError):pass
 return default
def fetch_osm(area,category):
 q=overpass_query(area,category)
 req=Request(OVERPASS_URL,data=urlencode({'data':q}).encode(),headers={'User-Agent':f'LeadRadar/{VERSION} (local OpenStreetMap business research)','Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'})
 with urlopen(req,timeout=90) as res:
  raw=res.read(30_000_001)
  if len(raw)>30_000_000:raise ValueError('Response too large: select a smaller area or category')
 return parse_osm_response(raw)
def import_data(content,kind,source='Licensed import'):
 if kind=='osm':return parse_osm_response(content)
 reader=csv.DictReader(io.StringIO(content.lstrip('\ufeff')))
 if not reader.fieldnames or not any(f in reader.fieldnames for f in ['name','name_ar','name_en']):raise ValueError('CSV needs name, name_ar or name_en header')
 return [dict(r,source=source, source_id=r.get('source_id') or '',license=r.get('license') or 'User-confirmed permission') for r in reader]
def safe_cell(v):
 s=str(v if v is not None else '')
 return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
def matrix(rows):
 return [FIELDS+['provenance_json']]+[[safe_cell(r.get(f)) for f in FIELDS]+[json.dumps(r.get('provenance',[]),ensure_ascii=False)] for r in rows]
def csv_bytes(rows):
 o=io.StringIO();csv.writer(o).writerows(matrix(rows));return o.getvalue().encode('utf-8-sig')
def xlsx_bytes(rows):
 def col(i):
  s=''
  while i:i,r=divmod(i-1,26);s=chr(65+r)+s
  return s
 def xml(v):return escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',v))
 data=matrix(rows);body=''.join('<row r="%d">'%i+''.join(f'<c r="{col(j)}{i}" t="inlineStr"><is><t xml:space="preserve">{xml(v)}</t></is></c>' for j,v in enumerate(row,1))+'</row>' for i,row in enumerate(data,1))
 out=io.BytesIO()
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
  z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
  z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
  z.writestr('xl/workbook.xml','<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Businesses" sheetId="1" r:id="rId1"/></sheets></workbook>')
  z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
  z.writestr('xl/worksheets/sheet1.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetData>'+body+'</sheetData></worksheet>')
 return out.getvalue()
def resolve_public(host,port):
 addresses=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
 if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Only public business website addresses are allowed')
 return addresses[0][4][0]
def check_website(url):
 try:
  for _ in range(4):
   p=urlsplit(url);port=p.port or (443 if p.scheme=='https' else 80)
   if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or port!=(443 if p.scheme=='https' else 80):raise ValueError('Unsafe or unsupported URL')
   host=p.hostname.encode('idna').decode();ip=resolve_public(host,port)
   conn=(http.client.HTTPSConnection(host,port,timeout=6,context=ssl.create_default_context()) if p.scheme=='https' else http.client.HTTPConnection(host,port,timeout=6))
   conn._create_connection=lambda address,timeout,source_address=None:socket.create_connection((ip,port),timeout,source_address)
   try:
    conn.request('GET',(p.path or '/')+('?' +p.query if p.query else ''),headers={'User-Agent':'LeadRadar/1.0 website availability check','Range':'bytes=0-1023'})
    res=conn.getresponse();status=res.status;location=res.getheader('Location')
   finally:conn.close()
   if status in (301,302,303,307,308) and location:url=urljoin(url,location);continue
   if 200<=status<300:return 'Reachable'
   if status in (401,403,429):return 'Restricted · inconclusive'
   return 'HTTP error'
  return 'Redirect limit'
 except ValueError:return 'Blocked · unsafe URL'
 except (OSError,http.client.HTTPException):return 'Unreachable'
def sheets_append(rows,spreadsheet_id,tab):
 # Optional google-auth dependency; credentials never exposed to the browser.
 from google.oauth2 import service_account
 from google.auth.transport.requests import AuthorizedSession
 from urllib.parse import quote
 if not re.fullmatch(r'[A-Za-z0-9_-]{10,200}',spreadsheet_id):raise ValueError('Invalid spreadsheet ID')
 creds=service_account.Credentials.from_service_account_file(os.environ['GOOGLE_APPLICATION_CREDENTIALS'],scopes=['https://www.googleapis.com/auth/spreadsheets'])
 range_name="'"+tab.replace("'","''")+"'!A1"
 endpoint='https://sheets.googleapis.com/v4/spreadsheets/'+spreadsheet_id+'/values/'+quote(range_name,safe='')+':append'
 with AuthorizedSession(creds) as session:
  response=session.post(endpoint,params={'valueInputOption':'RAW','insertDataOption':'INSERT_ROWS'},json={'values':matrix(rows)},timeout=35)
  if not response.ok:raise ValueError('Sheets API returned HTTP '+str(response.status_code))
 return response.json().get('updates',{}).get('updatedRows',len(rows)+1)
