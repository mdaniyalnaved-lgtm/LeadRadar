"""Optional manual bridge: export website targets and import reviewed availability.
No dependency on a particular SiteDoctor release or automatic site scanning.
"""
import argparse,csv
from core import DB,ROOT,website
p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['export','import']);p.add_argument('file');p.add_argument('--db',default=str(ROOT/'data/leadradar.sqlite'));a=p.parse_args();db=DB(a.db)
if a.mode=='export':
 with open(a.file,'w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['business_id','website','website_status','notes'])
  for r in db.rows():
   if r['website'] and r['source']!='Demo' and r['stage']!='Do not contact':w.writerow([r['id'],r['website'],'',''])
 print('Website review list exported. Only audit authorized public websites.')
else:
 n=0
 with open(a.file,encoding='utf-8-sig',newline='') as f:
  for row in csv.DictReader(f):
   r=db.get(int(row['business_id']))
   if r['source']=='Demo' or website(row['website'])!=r['website']:continue
   state=row.get('website_status','')
   if state not in ('Reachable','Unreachable','HTTP error','Restricted · inconclusive','Redirect limit','Listed · unverified','Blocked · unsafe URL'):continue
   db.update(r['id'],{'website_status':state,'notes':(r['notes']+'\nSiteDoctor review: '+row.get('notes','')).strip()});n+=1
 print(f'{n} matching reviewed results imported.')
