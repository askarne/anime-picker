(()=>{const $=id=>document.getElementById(id),show=(x,v)=>x.classList.toggle('hidden',!v);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n};
let selectedId=null;
const selectedReleases=new Map();
const copyText=async(value)=>{if(!value)return false;try{await navigator.clipboard.writeText(value);return true}catch(_){const area=el('textarea');area.value=value;document.body.append(area);area.select();const ok=document.execCommand('copy');area.remove();return ok}};
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/json'},body:JSON.stringify(body)});const p=await r.json();if(!r.ok){const d=p.detail;throw new Error(typeof d==='string'?d:(d&&d.error)||JSON.stringify(d)||('HTTP '+r.status))}return p}
const title=c=>c.title.user_preferred||c.title.english||c.title.romaji||c.title.native||('AniList '+c.anilist_id);
const seasonFromCandidate=c=>{
 const names=['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth'];
 const values=[...Object.values(c.title||{}),...(c.synonyms||[])].filter(x=>typeof x==='string');
 for(const value of values){
  const patterns=[/\bseason\s*#?\s*(\d{1,2})\b/i,/\b(\d{1,2})(?:st|nd|rd|th)\s+season\b/i,/\bs(\d{1,2})(?:e\d{1,3}\b|\b)/i];
  for(const pattern of patterns){const match=value.match(pattern);if(match){const number=Number(match[1]||match[2]);if(number>=1&&number<=99)return number}}
  const ordinal=value.match(/\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+season\b/i);
  if(ordinal)return names.indexOf(ordinal[1].toLowerCase())+1;
 }
 return null;
};
$('find').addEventListener('click',async()=>{const q=$('query').value.trim();if(q.length<2){$('candidate-error').textContent='Enter at least two characters.';show($('candidate-error'),true);return}
$('find').disabled=true;$('find').textContent='Searching…';show($('candidate-error'),false);$('candidates').replaceChildren();
try{const p=await post('/api/meta/candidates',{query:q,year:$('year').value?Number($('year').value):null,format:$('format').value});selectedId=null;show($('search-panel'),false);
if(!p.candidates.length)$('candidates').append(el('p','No candidates. Try an alternate title.'));
for(const c of p.candidates){const card=el('div',null,'candidate'),info=el('div'),side=el('div');info.append(el('strong',title(c)),el('div',[c.title.native,c.title.romaji,c.title.english].filter(Boolean).join(' · '),'meta'),el('div',(c.format||'Unknown')+' · '+(c.season_year||'Year unknown')+' · '+(c.episodes??'Unknown')+' episodes · AniList '+c.anilist_id,'meta'),el('div',(c.reasons||[]).join(' · '),'meta'));side.append(el('div',Math.round(c.score*100)+'%','score'));const b=el('button','Select');b.addEventListener('click',()=>{selectedId=c.anilist_id;$('candidates').querySelectorAll('.candidate').forEach(x=>x.classList.remove('selected'));card.classList.add('selected');const inferredSeason=seasonFromCandidate(c);$('season').value=inferredSeason?String(inferredSeason):'';$('selected').textContent=title(c)+' · AniList '+c.anilist_id;$('note').textContent='Identity selected explicitly.'+(inferredSeason?' Season '+inferredSeason+' detected from the selected title; change the filter if needed.':'');show($('search-panel'),true)});side.append(b);card.append(info,side);$('candidates').append(card)}
if(p.warnings?.length)$('candidates').append(el('div',p.warnings.join(' · '),'alert'));
}catch(e){$('candidate-error').textContent=e.message;show($('candidate-error'),true)}finally{$('find').disabled=false;$('find').textContent='Find candidates'}});
$('search').addEventListener('click',async()=>{if(!selectedId)return;$('search').disabled=true;$('search').textContent='Searching…';show($('search-error'),false);
try{render(await post('/api/search',{query:$('query').value.trim(),selected_anilist_id:selectedId,season_number:$('season').value?Number($('season').value):null,limit:Number($('limit').value)}))}
catch(e){$('search-error').textContent=e.message;show($('search-error'),true)}finally{$('search').disabled=false;$('search').textContent='Search providers'}});
function render(p){selectedReleases.clear();show($('results'),true);const box=$('statuses');box.replaceChildren();for(const s of p.provider_status||[]){const c=el('div',null,'status');c.append(el('strong',s.provider),el('div',s.status,s.status==='OK'||s.status==='EMPTY'?'ok':'warn'),el('div',s.received+' releases','meta'));if(s.error)c.append(el('div',s.error,'meta'));if(s.warnings?.length){const details=el('details',null,'diagnostic-details');details.append(el('summary','Warnings ('+s.warnings.length+')'));details.append(el('div',s.warnings.join(' · '),'meta'));c.append(details)}box.append(c)}
const r=p.report||{},d=r.diagnostics||{};$('summary').replaceChildren(el('p',(d.input_candidates||0)+' candidates · '+(d.eligible_candidates||0)+' identity-verified and eligible.'));
const kindDiag=el('details',null,'diagnostic-details global-diagnostics');
kindDiag.append(el('summary','Release classification & Blu-ray diagnostics'));
const kindCounts=d.release_kind_counts||{},eligibleKinds=d.eligible_release_kind_counts||{};
kindDiag.append(el('div','After deduplication — WEB: '+(kindCounts.WEB||0)+' · BLU-RAY: '+(kindCounts.BLURAY||0)+' · OTHER: '+(kindCounts.OTHER||0),'meta'));
kindDiag.append(el('div','Identity/metadata eligible — WEB: '+(eligibleKinds.WEB||0)+' · BLU-RAY: '+(eligibleKinds.BLURAY||0)+' · OTHER: '+(eligibleKinds.OTHER||0),'meta'));
const bd=d.bluray_diagnostics||{};
kindDiag.append(el('div','Blu-ray: '+(bd.received_after_deduplication||0)+' received · '+(bd.eligible_identity_and_metadata||0)+' eligible · '+(bd.eligible_non_batch_releases||0)+' individual · '+(bd.batch_candidates||0)+' batch candidates · '+(bd.accepted_batch_candidates||0)+' accepted packs','meta'));
const bdReasons=bd.batch_rejections||{};
if(Object.keys(bdReasons).length)kindDiag.append(el('div','Blu-ray pack exclusions: '+Object.entries(bdReasons).map(([k,v])=>k+' ('+v+')').join(' · '),'alert'));
const sourceKinds=d.provider_release_kind_counts||{};
for(const [provider,counts] of Object.entries(sourceKinds)){
 kindDiag.append(el('div',provider+' — WEB '+(counts.WEB||0)+' · BLU-RAY '+(counts.BLURAY||0)+' · OTHER '+(counts.OTHER||0),'meta'));
}
$('summary').append(kindDiag);
const list=$('ranked');list.replaceChildren();
const choices=el('section');choices.className='episode-browser';choices.append(el('h3','Episode releases'));
const tabs=el('div',null,'release-tabs');
const actionBar=el('div',null,'bulk-actions');
const magnetButton=el('button','Copy selected magnets','bulk-button');const torrentButton=el('button','Copy selected .torrent links','bulk-button secondary');const count=el('span','0 selected','meta');
const updateCopyButtons=()=>{const values=[...selectedReleases.values()];count.textContent=values.length+' selected';magnetButton.disabled=!values.some(v=>typeof v.release.magnet==='string'&&v.release.magnet.startsWith('magnet:?'));torrentButton.disabled=!values.some(v=>typeof v.release.torrent_file_url==='string'&&v.release.torrent_file_url.length>0)};
magnetButton.addEventListener('click',async()=>{const urls=[...new Set([...selectedReleases.values()].map(v=>v.release.magnet).filter(x=>typeof x==='string'&&x.startsWith('magnet:?')))];if(urls.length)magnetButton.textContent=await copyText(urls.join('\n'))?'Magnets copied ('+urls.length+')':'Copy failed'});
torrentButton.addEventListener('click',async()=>{const urls=[...new Set([...selectedReleases.values()].map(v=>v.release.torrent_file_url).filter(Boolean))];if(urls.length)torrentButton.textContent=await copyText(urls.join('\n'))?'.torrent links copied ('+urls.length+')':'Copy failed'});
actionBar.append(magnetButton,torrentButton,count);updateCopyButtons();choices.append(actionBar);
const panels=el('div',null,'release-panels');
const allChoices=r.episode_choices||[];
const categories=[{kind:'WEB',label:'WEB',description:'Web releases, sorted by episode.'},{kind:'BLURAY',label:'BLU-RAY',description:'Blu-ray releases, sorted by episode.'}];
const categoryPanels={};
const formatSize=(raw)=>{
 const bytes=Number(raw);
 if(!Number.isFinite(bytes)||bytes<=0)return 'Size unavailable';
 const units=['B','KiB','MiB','GiB','TiB'];let value=bytes,index=0;
 while(value>=1024&&index<units.length-1){value/=1024;index++}
 const digits=index===0?0:(value<10?2:1);
 return value.toFixed(digits)+' '+units[index];
};
const describe=(x)=>{
 const n=el('div',null,'release version');
 const validHttp=(value)=>{try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)&&!!u.hostname&&!u.username&&!u.password?u.href:''}catch(_){return ''}};
 const torrentUrl=validHttp(x.torrent_file_url);
 // A release title must lead to the provider's release page, never to the .torrent download.
 const page=[x.page_url,...(x.source_urls||[])].map(validHttp).find(link=>link&&link!==torrentUrl&&!/\.torrent(?:$|[?#])/i.test(link));
 const title=el(page?'a':'strong',x.title||'Untitled release','release-title-link');
 if(page){title.href=page;title.target='_blank';title.rel='noopener noreferrer';title.title='Open original release page'}
 n.append(title);
 const kind=x.is_batch?'Batch pack':'Individual release';
 n.append(el('div',x.provider+' · '+(x.resolution?x.resolution+'p':'Resolution unknown')+' · '+formatSize(x.size_bytes)+' · '+kind,'meta'));
 if(x.file_path){
  const file=el('div',null,'meta');
  file.append(document.createTextNode('File: '));
  if(page){
   const fileLink=el('a',x.file_path,'release-title-link file-source-link');
   fileLink.href=page;fileLink.target='_blank';fileLink.rel='noopener noreferrer';
   fileLink.title='Open original release page';
   file.append(fileLink);
  }else file.append(document.createTextNode(x.file_path));
  n.append(file);
 }
 const actions=el('div',null,'release-link-actions');
 if(typeof x.magnet==='string'&&x.magnet.startsWith('magnet:?')){const copy=el('button','Copy magnet','mini-button');copy.type='button';copy.addEventListener('click',async()=>{copy.textContent=await copyText(x.magnet)?'Magnet copied':'Copy failed'});actions.append(copy)}
 if(torrentUrl){const a=el('a','Download torrent','mini-button torrent-download');a.href=torrentUrl;a.target='_blank';a.rel='noopener noreferrer';a.title='Download the .torrent file';actions.append(a)}
 if(actions.childNodes.length)n.append(actions);
 return n;
};
const allVersions=ep=>[ep.smallest,...(ep.alternatives||[])].filter(Boolean);
const sizeOrder=(a,b)=>(Number(a.size_bytes)||Number.MAX_SAFE_INTEGER)-(Number(b.size_bytes)||Number.MAX_SAFE_INTEGER);
for(const category of categories){
 const rows=allChoices.filter(ep=>ep.release_kind===category.kind);
 const panel=el('div',null,'release-category');
 panel.append(el('p',category.description,'meta'));
 const table=el('table',null,'episode-table');const head=el('thead');const headerRow=el('tr');for(const label of ['EP','VERSION','SELECT'])headerRow.append(el('th',label));head.append(headerRow);table.append(head);const body=el('tbody');table.append(body);const content=table;
 let filter='ALL';
 const renderRows=()=>{
  body.replaceChildren();
  if(category.kind==='BLURAY'&&filter==='BATCH')return;
  let shown=0;
  const overflow=el('details',null,'overflow-list');
  for(const ep of rows){
   let versions=allVersions(ep);
   if(category.kind==='BLURAY'&&filter==='SINGLE')versions=versions.filter(x=>!x.is_batch);
   if(!versions.length)continue;
   versions.sort(sizeOrder);
   const primary=versions[0],alternatives=versions.slice(1);
   const card=el('tr',null,'episode-row');
   const number=ep.episode??ep.absolute_number??'?';
   const heading=String(number).padStart(2,'0');
   const episodeCell=el('td',heading,'episode-number');const versionCell=el('td');const selectCell=el('td');card.append(episodeCell,versionCell,selectCell);
   const key=category.kind+':'+(ep.season??'')+':'+(ep.episode_type||'')+':'+(ep.episode??ep.absolute_number??'?');
   const picker=el('select',null,'version-picker');
   versions.forEach((version,index)=>{const option=el('option',(index===0?'Smallest · ':'')+(version.provider||'')+' · '+(version.resolution?version.resolution+'p':'?')+' · '+formatSize(version.size_bytes));option.value=String(index);picker.append(option)});
   const chosen=el('div',null,'chosen-version');chosen.append(describe(primary));
   const selectRow=el('div',null,'episode-select-row');const check=el('input');check.type='checkbox';check.setAttribute('aria-label','Select episode '+number);
   const prior=selectedReleases.get(key);if(prior&&prior.kind==='episode'){const priorIndex=versions.indexOf(prior.release);if(priorIndex>=0){picker.value=String(priorIndex);check.checked=true;chosen.replaceChildren(describe(prior.release))}}
   const checkLabel=el('label','Include episode '+number);checkLabel.className='compact-check';checkLabel.prepend(check);
   check.addEventListener('change',()=>{if(check.checked)selectedReleases.set(key,{kind:'episode',release:versions[Number(picker.value)],episode:number});else selectedReleases.delete(key);updateCopyButtons()});
   picker.addEventListener('change',()=>{chosen.replaceChildren(describe(versions[Number(picker.value)]));if(check.checked){selectedReleases.set(key,{kind:'episode',release:versions[Number(picker.value)],episode:number});updateCopyButtons()}});
   selectRow.append(checkLabel,picker);versionCell.append(picker,chosen);selectCell.append(checkLabel);
   const details=el('details',null,'version-list');details.append(el('summary','Compare all versions ('+versions.length+')'));
   for(const version of versions)details.append(describe(version));
   versionCell.append(details);if(shown<12)body.append(card);else overflow.append(card);shown++;
  }
  if(shown>12){const more=el('tr',null,'episode-overflow-row');const cell=el('td');cell.colSpan=3;overflow.prepend(el('summary','Show '+(shown-12)+' more episodes'));cell.append(overflow);more.append(cell);body.append(more)}
  if(!shown){const row=el('tr');const cell=el('td',filter==='BATCH'?'No Blu-ray batch releases were found.':filter==='SINGLE'?'No individual Blu-ray episodes were found.':'No verified '+category.label+' episode releases were found.','empty-state');cell.colSpan=3;row.append(cell);body.append(row)}
 };
 if(category.kind==='BLURAY'){
  const filters=el('div',null,'format-filters');
  const options=[['ALL','Both · packs + episodes'],['BATCH','Batch packs'],['SINGLE','Individual episodes']];
  for(const [value,label] of options){
   const b=el('button',label,'filter-button'+(value==='ALL'?' active':''));
   b.type='button';b.setAttribute('aria-pressed',String(value==='ALL'));
   b.addEventListener('click',()=>{
    filter=value;
    for(const other of filters.querySelectorAll('button')){const active=other===b;other.classList.toggle('active',active);other.setAttribute('aria-pressed',String(active))}
    renderRows();
   });
   filters.append(b);
  }
  panel.append(filters);
 }
 const batchPacks=r.bluray_batches||[];
 const batchShelf=el('section',null,'batch-shelf');
 batchShelf.append(el('h4','Verified complete Blu-ray batch packs ('+batchPacks.length+')'));
 if(!batchPacks.length)batchShelf.append(el('p','No verified complete Blu-ray batch packs for this selected season.','empty-state'));
 for(const batch of batchPacks){
  const card=el('article',null,'episode-card');
  card.append(el('div','Season '+(batch.season??'?')+' · Complete batch · '+(batch.files?.length||0)+' files','small-label'));
  card.append(describe({...batch,is_batch:true}));
  const include=el('input');include.type='checkbox';const label=el('label','Select complete batch');label.className='compact-check';label.prepend(include);
  include.addEventListener('change',()=>{const key='batch:'+batch.provider+':'+batch.title;if(include.checked)selectedReleases.set(key,{kind:'batch',release:batch});else selectedReleases.delete(key);updateCopyButtons()});
  card.append(label);batchShelf.append(card);
 }
 if(category.kind==='BLURAY'&&filter!=='SINGLE')panel.append(batchShelf);
 const unverifiedBd=(p.unverified_releases||[]).filter(x=>x.release_kind==='BLURAY');
 if(category.kind==='BLURAY'&&unverifiedBd.length){
  const shelf=el('section',null,'unverified-shelf');
  shelf.append(el('h4','Unverified Blu-ray candidates ('+unverifiedBd.length+')'));
  shelf.append(el('p','These releases are not included in episode ranking because the selected anime identity or episode mapping is not confirmed. They are shown separately, not treated as verified results.','alert'));
  const groups=[['Batch packs',unverifiedBd.filter(x=>x.is_batch)],['Individual releases',unverifiedBd.filter(x=>!x.is_batch)]];
  for(const [label,items] of groups){
   if(!items.length)continue;
   shelf.append(el('h5',label+' ('+items.length+')'));
   for(const item of items){
    const card=el('article',null,'episode-card');
    card.append(el('div',(item.season?'Season '+item.season:'Season not resolved')+' · '+(item.is_batch?'Batch pack':'Individual release'),'small-label'));
    card.append(describe({...item,is_batch:Boolean(item.is_batch)}));
    if(item.identity_verification_reason)card.append(el('p',(item.identity_verified?'Identity verified: ':'Identity not verified: ')+item.identity_verification_reason,'small-label'));
    if(item.episode_verification_reason)card.append(el('p','Episode mapping pending: '+item.episode_verification_reason,'alert'));
    shelf.append(card);
   }
  }
  panel.append(shelf);
 }
 renderRows();
 panel.append(content);
 const button=el('button',category.label+' ('+rows.length+')','tab-button');
 button.type='button';button.setAttribute('aria-pressed',String(category.kind==='WEB'));
 panel.classList.toggle('hidden',category.kind!=='WEB');
 button.addEventListener('click',()=>{for(const item of categories){const active=item.kind===category.kind;categoryPanels[item.kind].panel.classList.toggle('hidden',!active);categoryPanels[item.kind].button.setAttribute('aria-pressed',String(active))}});
 tabs.append(button);categoryPanels[category.kind]={panel,button};panels.append(panel);
}
choices.append(tabs,panels);list.append(choices);
const pending=$('unverified');pending.replaceChildren();const unverified=p.unverified_releases||[],unverifiedTotal=p.unverified_count??unverified.length;if(unverifiedTotal){const details=el('details',null,'overflow-list');details.append(el('summary',unverifiedTotal>unverified.length?'Show unverified matches ('+unverified.length+' of '+unverifiedTotal+')':'Show unverified matches ('+unverifiedTotal+')'));details.append(el('div','These releases are excluded from episode ranking until identity and episode evidence are sufficient.','alert'));for(const x of unverified){const row=el('div',x.provider+': '+x.title+' · '+x.size_bytes+' bytes','release');if(x.identity_verification_reason)row.append(el('div',(x.identity_verified?'Identity verified: ':'Identity not verified: ')+x.identity_verification_reason,'small-label'));if(x.episode_verification_reason)row.append(el('div','Episode mapping pending: '+x.episode_verification_reason,'alert'));details.append(row)}pending.append(details)}
if(p.warnings?.length){const details=el('details',null,'diagnostic-details global-diagnostics');details.append(el('summary','Other diagnostics and skipped releases ('+p.warnings.length+')'));details.append(el('div',p.warnings.join(' · '),'alert'));list.append(details)}}
})();
