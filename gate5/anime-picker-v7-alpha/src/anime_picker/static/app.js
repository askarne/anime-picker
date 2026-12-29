(()=>{const $=id=>document.getElementById(id),show=(x,v)=>x.classList.toggle('hidden',!v);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n};
let selectedId=null;
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/json'},body:JSON.stringify(body)});const p=await r.json();if(!r.ok){const d=p.detail;throw new Error(typeof d==='string'?d:(d&&d.error)||JSON.stringify(d)||('HTTP '+r.status))}return p}
const title=c=>c.title.user_preferred||c.title.english||c.title.romaji||c.title.native||('AniList '+c.anilist_id);
const seasonFromCandidate=c=>{
 const names=['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth'];
 const values=[...Object.values(c.title||{}),...(c.synonyms||[])].filter(x=>typeof x==='string');
 for(const value of values){
  const patterns=[/\\bseason\\s*#?\\s*(\\d{1,2})\\b/i,/\\b(\\d{1,2})(?:st|nd|rd|th)\\s+season\\b/i,/\\bs(\\d{1,2})(?:e\\d{1,3}\\b|\\b)/i];
  for(const pattern of patterns){const match=value.match(pattern);if(match){const number=Number(match[1]||match[2]);if(number>=1&&number<=99)return number}}
  const ordinal=value.match(/\\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\\s+season\\b/i);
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
function render(p){show($('results'),true);const box=$('statuses');box.replaceChildren();for(const s of p.provider_status||[]){const c=el('div',null,'status');c.append(el('strong',s.provider),el('div',s.status,s.status==='OK'||s.status==='EMPTY'?'ok':'warn'),el('div',s.received+' releases','meta'));if(s.error)c.append(el('div',s.error,'meta'));if(s.warnings?.length)c.append(el('div',s.warnings.join(' · '),'meta'));box.append(c)}
const r=p.report||{},d=r.diagnostics||{};$('summary').replaceChildren(el('p',(d.input_candidates||0)+' candidates · '+(d.eligible_candidates||0)+' identity-verified and eligible.'));
const list=$('ranked');list.replaceChildren();
const choices=el('section');choices.className='episode-browser';choices.append(el('h3','Episode releases'));
const tabs=el('div',null,'release-tabs');const panels=el('div',null,'release-panels');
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
 n.append(el('strong',x.title||'Untitled release'));
 const kind=x.is_batch?'Batch pack':'Individual release';
 n.append(el('div',x.provider+' · '+(x.resolution?x.resolution+'p':'Resolution unknown')+' · '+formatSize(x.size_bytes)+' · '+kind,'meta'));
 if(x.file_path)n.append(el('div','File: '+x.file_path,'meta'));
 if(x.page_url){try{const u=new URL(x.page_url);if(u.protocol==='https:'){const a=el('a','Open source page');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';n.append(a)}}catch(_){}}
 return n;
};
const allVersions=ep=>[ep.smallest,...(ep.alternatives||[])].filter(Boolean);
const sizeOrder=(a,b)=>(Number(a.size_bytes)||Number.MAX_SAFE_INTEGER)-(Number(b.size_bytes)||Number.MAX_SAFE_INTEGER);
for(const category of categories){
 const rows=allChoices.filter(ep=>ep.release_kind===category.kind);
 const panel=el('div',null,'release-category');
 panel.append(el('p',category.description,'meta'));
 const content=el('div',null,'episode-list');
 let filter='ALL';
 const renderRows=()=>{
  content.replaceChildren();
  if(category.kind==='BLURAY'&&filter==='BATCH')return;
  let shown=0;
  for(const ep of rows){
   let versions=allVersions(ep);
   if(category.kind==='BLURAY'&&filter==='SINGLE')versions=versions.filter(x=>!x.is_batch);
   if(!versions.length)continue;
   versions.sort(sizeOrder);
   const primary=versions[0],alternatives=versions.slice(1);
   const card=el('article',null,'episode-card');
   const number=ep.episode??ep.absolute_number??'?';
   const heading='Episode '+number+(ep.episode_title?' — '+ep.episode_title:'');
   card.append(el('h4',heading));
   card.append(el('div',(ep.episode_type==='TV'?'Episode':ep.episode_type==='SPECIAL'?'Special':ep.episode_type)+' · Season '+(ep.season??'?'),'episode-meta'));
   card.append(el('div','Smallest in this group','small-label'));
   card.append(describe(primary));
   const details=el('details',null,'version-list');
   details.append(el('summary','Other versions ('+alternatives.length+')'));
   if(alternatives.length){for(const x of alternatives)details.append(describe(x))}
   else details.append(el('p','No other versions in this group.','meta'));
   card.append(details);content.append(card);shown++;
  }
  if(!shown)content.append(el('p',filter==='BATCH'?'No Blu-ray batch releases were found.':filter==='SINGLE'?'No individual Blu-ray episodes were found.':'No verified '+category.label+' episode releases were found.','empty-state'));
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
  batchShelf.append(card);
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
const pending=$('unverified');pending.replaceChildren();const unverified=p.unverified_releases||[],unverifiedTotal=p.unverified_count??unverified.length;if(unverifiedTotal){pending.append(el('h3',unverifiedTotal>unverified.length?'Unverified matches ('+unverified.length+' shown of '+unverifiedTotal+')':'Unverified matches ('+unverifiedTotal+')'),el('div','These releases are excluded from episode ranking until identity and episode evidence are sufficient.','alert'));for(const x of unverified){const row=el('div',x.provider+': '+x.title+' · '+x.size_bytes+' bytes','release');if(x.identity_verification_reason)row.append(el('div',(x.identity_verified?'Identity verified: ':'Identity not verified: ')+x.identity_verification_reason,'small-label'));if(x.episode_verification_reason)row.append(el('div','Episode mapping pending: '+x.episode_verification_reason,'small-label'));pending.append(row)}}
if(p.warnings?.length)list.append(el('div',p.warnings.join(' · '),'alert'))}
})();
