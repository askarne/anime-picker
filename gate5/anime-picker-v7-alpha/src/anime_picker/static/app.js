(()=>{const $=id=>document.getElementById(id),show=(x,v)=>x.classList.toggle('hidden',!v);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n};
let selectedId=null;
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/json'},body:JSON.stringify(body)});const p=await r.json();if(!r.ok){const d=p.detail;throw new Error(typeof d==='string'?d:(d&&d.error)||JSON.stringify(d)||('HTTP '+r.status))}return p}
const title=c=>c.title.user_preferred||c.title.english||c.title.romaji||c.title.native||('AniList '+c.anilist_id);
$('find').addEventListener('click',async()=>{const q=$('query').value.trim();if(q.length<2){$('candidate-error').textContent='Enter at least two characters.';show($('candidate-error'),true);return}
$('find').disabled=true;$('find').textContent='Searching…';show($('candidate-error'),false);$('candidates').replaceChildren();
try{const p=await post('/api/meta/candidates',{query:q,year:$('year').value?Number($('year').value):null,format:$('format').value});selectedId=null;show($('search-panel'),false);
if(!p.candidates.length)$('candidates').append(el('p','No candidates. Try an alternate title.'));
for(const c of p.candidates){const card=el('div',null,'candidate'),info=el('div'),side=el('div');info.append(el('strong',title(c)),el('div',[c.title.native,c.title.romaji,c.title.english].filter(Boolean).join(' · '),'meta'),el('div',(c.format||'Unknown')+' · '+(c.season_year||'Year unknown')+' · '+(c.episodes??'Unknown')+' episodes · AniList '+c.anilist_id,'meta'),el('div',(c.reasons||[]).join(' · '),'meta'));side.append(el('div',Math.round(c.score*100)+'%','score'));const b=el('button','Select');b.addEventListener('click',()=>{selectedId=c.anilist_id;$('candidates').querySelectorAll('.candidate').forEach(x=>x.classList.remove('selected'));card.classList.add('selected');$('selected').textContent=title(c)+' · AniList '+c.anilist_id;$('note').textContent='Identity selected explicitly.';show($('search-panel'),true)});side.append(b);card.append(info,side);$('candidates').append(card)}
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
const describe=(x)=>{const n=el('div',null,'release version');n.append(el('strong',x.title),el('div',x.provider+' · '+(x.resolution?x.resolution+'p':'resolution unknown')+' · '+(Number(x.size_bytes)/1073741824).toFixed(3)+' GiB · '+x.release_kind,'meta'));if(x.file_path)n.append(el('div','Batch file: '+x.file_path,'meta'));if(x.page_url){try{const u=new URL(x.page_url);if(u.protocol==='https:'){const a=el('a','Open source page');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';n.append(a)}}catch(_){}}return n};
for(const category of categories){
 const rows=allChoices.filter(ep=>ep.release_kind===category.kind);
 const panel=el('div',null,'release-category');panel.append(el('p',category.description,'meta'));
 if(!rows.length)panel.append(el('p','No verified '+category.label+' episode releases were found.','empty-state'));
 for(const ep of rows){
  const card=el('article',null,'episode-card');
  const number=ep.episode??ep.absolute_number??'?';
  card.append(el('h4','Season '+(ep.season??'?')+' · '+ep.episode_type+' '+number));
  card.append(el('div','Smallest file','small-label'));
  card.append(describe(ep.smallest));
  const details=el('details',null,'version-list');
  details.append(el('summary','Other versions ('+ep.alternatives.length+')'));
  if(ep.alternatives.length){for(const x of ep.alternatives)details.append(describe(x))}
  else details.append(el('p','No other versions for this episode.','meta'));
  card.append(details);panel.append(card);
 }
 const button=el('button',category.label+' ('+rows.length+')','tab-button');
 button.type='button';button.setAttribute('aria-pressed',String(category.kind==='WEB'));
 panel.classList.toggle('hidden',category.kind!=='WEB');
 button.addEventListener('click',()=>{for(const item of categories){const active=item.kind===category.kind;categoryPanels[item.kind].panel.classList.toggle('hidden',!active);categoryPanels[item.kind].button.setAttribute('aria-pressed',String(active))}});
 tabs.append(button);categoryPanels[category.kind]={panel,button};panels.append(panel);
}
choices.append(tabs,panels);list.append(choices);
const pending=$('unverified');const pending=$('unverified');pending.replaceChildren();const unverified=p.unverified_releases||[],unverifiedTotal=p.unverified_count??unverified.length;if(unverifiedTotal){pending.append(el('h3',unverifiedTotal>unverified.length?'Unverified matches ('+unverified.length+' shown of '+unverifiedTotal+')':'Unverified matches ('+unverifiedTotal+')'),el('div','No exact AniList ID was present; these releases are excluded from ranking.','alert'));for(const x of unverified)pending.append(el('div',x.provider+': '+x.title+' · '+x.size_bytes+' bytes','release'))}
if(p.warnings?.length)list.append(el('div',p.warnings.join(' · '),'alert'))}
})();
