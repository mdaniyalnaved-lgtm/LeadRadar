const $=id=>document.getElementById(id), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let cfg,page=1,view='overview',total=0,arabic=false,toastTimer;
let discoverPending=false, pollHandle=null;
class LocalConnectionError extends Error {}
async function request(path,data,token){
 if(location.protocol==='file:')throw new LocalConnectionError('Open LeadRadar via Start-LeadRadar.bat (http://127.0.0.1:8765), not the HTML file.');
 const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),data===undefined?12000:45000);
 let response;
 try{
  response=await fetch(path,{cache:'no-store',credentials:'same-origin',signal:controller.signal,...(data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-LeadRadar-Token':token||''},body:JSON.stringify(data)})});
  const body=await response.text();
  let x;try{x=JSON.parse(body)}catch{throw new LocalConnectionError('Local server returned an unexpected page. Reopen the address printed in the Python terminal.')}
  if(!response.ok){const e=Error(x.error||('HTTP '+response.status));e.code=x.code;e.status=response.status;throw e}
  $('connection-state').textContent='Local server online';return x;
 }catch(e){
  if(e instanceof TypeError||e.name==='AbortError'||e instanceof LocalConnectionError){
   $('connection-state').textContent='Local server disconnected';
   throw new LocalConnectionError(e instanceof LocalConnectionError?e.message:'Cannot reach the local Python server. Keep its terminal open, use the address printed there, then click Reconnect.');
  }
  throw e;
 }finally{clearTimeout(timeout)}
}
async function api(path,data){
 if(data!==undefined&&!cfg)cfg=await request('/api/config');
 try{return await request(path,data,cfg?.token)}
 catch(e){
  // A rejected token cannot have started a job; refresh only on this explicit response.
  if(data!==undefined&&e.code==='STALE_TOKEN'){cfg=await request('/api/config');return request(path,data,cfg.token)}
  throw e;
 }
}
async function discoveryState(){
 try{
  const s=await api('/api/discovery-status');
  $('discovery-state').textContent=s.running?'Discovery is running — results will appear in Run history.':s.cooldown?'Source cooldown: '+s.cooldown+' seconds.':'Connected · ready to query OpenStreetMap.';
  $('discover').disabled=discoverPending||s.running||s.cooldown>0;
 }catch(e){$('discovery-state').textContent=e.message;$('discover').disabled=true}
}
async function startDiscovery(){
 if(discoverPending)return;discoverPending=true;$('discover').disabled=true;
 const request_id=typeof crypto.randomUUID==='function'?crypto.randomUUID():String(Date.now())+'-'+Math.random().toString(36);
 try{
  const r=await api('/api/discover',{area:$('area').value,category:$('category').value,request_id});
  notify('Discovery run #'+r.id+' started. Check Run history.');
 }catch(e){
  notify(e.message,true);
  if(e instanceof LocalConnectionError)$('discovery-state').textContent='Connection lost. The request might already have started; reconnect and check Run history before retrying.';
 }finally{
  discoverPending=false;await discoveryState();try{await runs()}catch{}
 }
}
function notify(msg,error=false){$('toast').textContent=msg;$('toast').className=error?'error':'';clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.add('hidden'),6500)}
async function action(btn,fn){btn.disabled=true;try{await fn()}catch(e){notify(e.message,true)}finally{btn.disabled=false}}
function options(el,items,first){const old=el.value;el.innerHTML=(first?'<option value="">'+esc(first)+'</option>':'')+items.map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');if(items.includes(old))el.value=old}
function filters(){return {q:$('search').value,category:$('cat-filter').value,website:$('site-filter').value,stage:$('stage-filter').value,source:$('source-filter').value}}
function query(f){return new URLSearchParams(f).toString()}
function table(rows){if(!rows.length)return '<div class="empty">No businesses found. Start discovery or import a permitted dataset.</div>';return '<div class="tablewrap"><table><thead><tr><th>Business</th><th>Category</th><th>District</th><th>Website</th><th>Score</th><th>Stage</th><th>Source</th></tr></thead><tbody>'+rows.map(r=>'<tr><td><button class="rowbtn" data-id="'+r.id+'">'+esc(arabic?(r.name_ar||r.name):(r.name_en||r.name))+'</button><small>'+esc(arabic?r.name_en:r.name_ar)+'</small></td><td>'+esc(r.category||'—')+'</td><td>'+esc(r.district||'—')+'</td><td><span class="tag '+(!r.website?'warn':r.website_status==='Reachable'?'good':'')+'">'+esc(r.website_status)+'</span></td><td class="score">'+r.score+'</td><td>'+esc(r.stage)+'</td><td>'+esc(r.source)+'</td></tr>').join('')+'</tbody></table></div>'}
async function overview(){let s=await api('/api/stats');$('demo-banner').classList.toggle('hidden',!s.demo);$('metrics').innerHTML=[['Businesses',s.total,'Database records','▤'],['No listed website',s.missing,'Needs manual verification','◎'],['Priority leads',s.priority,'Score 55 or above','↗'],['Public contact',s.contact,'Phone or email listed','◇']].map(([l,v,n,i])=>'<div class="metric"><div class="label">'+l+'<span>'+i+'</span></div><strong>'+v.toLocaleString()+'</strong><small>'+n+'</small></div>').join('');let cats=Object.entries(s.categories);$('chart').innerHTML=cats.length?cats.slice(0,7).map(([k,v])=>'<div class="barrow"><span>'+esc(k)+'</span><div class="track"><div class="bar" style="width:'+100*v/cats[0][1]+'%"></div></div><b>'+v+'</b></div>').join(''):'<div class="empty">No category data yet</div>';let percent=s.total?Math.round(100*s.missing/s.total):0;$('ring').style.background='conic-gradient(var(--green) '+percent+'%,#314155 0)';$('ringnum').textContent=percent+'%';$('legend').innerHTML='<div class="legend-row"><i></i> Not listed · '+s.missing+'</div><div class="legend-row"><i></i> Listed · '+(s.total-s.missing)+'</div>';options($('cat-filter'),Object.keys(s.categories).sort(),'All categories');options($('source-filter'),s.sources,'All sources');let b=await api('/api/business');$('preview').innerHTML=table(b.rows.slice(0,5))}
async function businesses(){let r=await api('/api/business?'+query({...filters(),page}));total=r.total;$('business-table').innerHTML=table(r.rows);$('result-count').textContent=total+' matching records';$('page-label').textContent=page+' / '+Math.max(1,Math.ceil(total/25));$('prev').disabled=page<=1;$('next').disabled=page*25>=total}
async function runs(){let r=await api('/api/runs');$('runs').innerHTML=r.length?'<div class="tablewrap"><table><thead><tr><th>Area / category</th><th>Status</th><th>Result</th><th>Records</th></tr></thead><tbody>'+r.map(x=>'<tr><td>'+esc(x.area)+'<small>'+esc(x.category)+' · '+esc(x.started)+'</small></td><td><span class="tag '+(x.status==='Complete'?'good':'')+'">'+esc(x.status)+'</span></td><td>'+esc(x.detail)+'</td><td>'+x.count+'</td></tr>').join('')+'</tbody></table></div>':'<div class="empty">No discovery runs yet.</div>'}
async function switchView(v){view=v;document.querySelectorAll('.view').forEach(x=>x.classList.toggle('hidden',x.id!==v));document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('selected',x.dataset.view===v));$('crumb').textContent=({overview:'Overview',businesses:'Businesses',discovery:'Discovery',imports:'Import & export'})[v];if(v==='overview')await overview();if(v==='businesses'){await overview();await businesses()}if(v==='discovery'){await discoveryState();await runs()}}
function link(url,label){try{let u=new URL(url);if(['https:','http:'].includes(u.protocol))return '<a href="'+esc(u.href)+'" target="_blank" rel="noreferrer">'+esc(label||url)+'</a>'}catch{}return esc(label||url||'—')}
async function detail(id){let r=await api('/api/detail?id='+id);$('detail-content').innerHTML='<div class="panel-head"><div><h2>'+esc(r.name)+'</h2><p>'+esc(r.name_ar)+' · '+esc(r.category)+'</p></div><button class="secondary" id="close-detail">Close</button></div><div class="details">'+[['District',r.district],['Address',r.address],['Public phone',r.phone],['Public email',r.email],['Website status',r.website_status],['Opportunity score',r.score],['Source',r.source],['Observed',r.observed_at]].map(([k,v])=>'<div><small>'+k+'</small>'+esc(v??'—')+'</div>').join('')+'</div><hr><div>Website: '+link(r.website)+'</div><div>Source: '+link(r.source_url)+'</div><p class="note">'+esc(r.license)+' · '+r.provenance.length+' tracked source records. Score is a heuristic, not verified demand.</p><div>'+r.provenance.map(p=>'<div class="note">'+link(p.source_url,p.source)+' · '+esc(p.license)+'</div>').join('')+'</div><label>Stage<select id="detail-stage"></select></label><label>Notes<textarea id="detail-notes" rows="4">'+esc(r.notes)+'</textarea></label><button id="save-detail" class="primary">Save review</button> <button id="check-site" class="secondary" '+(!r.website||r.source==='Demo'?'disabled':'')+'>Check website</button><p class="note">Use only verified business contacts and consent-compliant outreach. No messages are sent by LeadRadar.</p>';options($('detail-stage'),cfg.stages);$('detail-stage').value=r.stage;$('close-detail').onclick=()=>$('detail').close();$('save-detail').onclick=()=>action($('save-detail'),async()=>{await api('/api/update',{id,stage:$('detail-stage').value,notes:$('detail-notes').value});$('detail').close();notify('Review saved');await switchView(view)});$('check-site').onclick=()=>action($('check-site'),async()=>{let x=await api('/api/check',{id});notify(x.website_status);await detail(id)});if(!$('detail').open)$('detail').showModal()}
document.addEventListener('click',e=>{let b=e.target.closest('button');if(!b)return;if(b.dataset.view)switchView(b.dataset.view).catch(e=>notify(e.message,true));if(b.dataset.id)detail(b.dataset.id).catch(e=>notify(e.message,true))});
function download(url){window.location.assign(url)}
async function init(){cfg=await api('/api/config');options($('area'),cfg.areas);options($('category'),cfg.categories);options($('stage-filter'),cfg.stages,'All stages');$('sheets-status').textContent=cfg.sheets?'Credentials path configured.':'Credentials not configured; use CSV import into Sheets or see README.';$('sheets').disabled=!cfg.sheets;await discoveryState();await switchView(view);if(!pollHandle)pollHandle=setInterval(()=>{if(view==='discovery'){discoveryState();runs().catch(()=>{})}},3000)}
$('load-demo').onclick=()=>action($('load-demo'),async()=>{let r=await api('/api/demo',{});notify(r.added+' demo records added');await overview()});$('clear-demo').onclick=()=>action($('clear-demo'),async()=>{await api('/api/clear-demo',{});await overview();notify('Demo removed')});$('discover').onclick=startDiscovery;$('reconnect').onclick=()=>action($('reconnect'),async()=>{await init();notify('Connected to local server')});$('download-query').onclick=()=>action($('download-query'),async()=>{let x=await api('/api/query?'+query({area:$('area').value,category:$('category').value}));let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([x.query],{type:'text/plain'}));a.download='leadradar-overpass.ql';a.click();URL.revokeObjectURL(a.href)});$('refresh-runs').onclick=()=>runs().catch(e=>notify(e.message,true));let debounce;for(let id of ['search','cat-filter','site-filter','stage-filter','source-filter'])$(id).addEventListener(id==='search'?'input':'change',()=>{clearTimeout(debounce);debounce=setTimeout(()=>{page=1;businesses().catch(e=>notify(e.message,true))},200)});$('prev').onclick=()=>{page--;businesses()};$('next').onclick=()=>{page++;businesses()};$('export-csv').onclick=()=>download('/api/export.csv?'+query(filters()));$('all-csv').onclick=()=>download('/api/export.csv');$('all-xlsx').onclick=()=>download('/api/export.xlsx');$('template').onclick=()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['name,name_ar,name_en,category,district,address,phone,email,website,latitude,longitude,source_id,source_url,license\n'],{type:'text/csv'}));a.download='leadradar-template.csv';a.click();URL.revokeObjectURL(a.href)};$('import').onclick=()=>action($('import'),async()=>{let f=$('file').files[0];if(!f)throw Error('Choose a file');if(f.size>15000000)throw Error('File must be less than 15 MB');let x=await api('/api/import',{kind:$('import-kind').value,source:$('import-source').value,content:await f.text(),permission:$('permission').checked});notify(x.added+' added · '+x.merged+' merged · '+x.skipped+' skipped');await overview()});$('sheets').onclick=()=>action($('sheets'),async()=>{let x=await api('/api/sheets',{spreadsheet:$('sheet-id').value,tab:$('sheet-tab').value,confirm:$('sheet-confirm').checked});notify(x.updatedRows+' rows appended (including header)')});$('lang').onclick=()=>{arabic=!arabic;$('lang').textContent=arabic?'English':'العربية';notify(arabic?'Arabic business names preferred':'English business names preferred');switchView(view)};init().catch(e=>notify(e.message,true));
