(()=> {
const $=id=>document.getElementById(id),show=(x,v)=>x.classList.toggle('hidden',!v);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n};
let selectedId=null;
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/json'},body:JSON.stringify(body)});const p=await r.json();if(!r.ok){const d=p.detail;throw new Error(typeof d==='string'?d:(d&&d.error)||JSON.stringify(d)||('HTTP '+r.status))}return p}
const title=c=>c.title.user_preferred||c.title.english||c.title.romaji||c.title.native||('AniList '+c.anilist_id);
$('find').addEventListener('click',async()=>{
 const query=$('query').value.trim();if(query.length<2){$('candidate-error').textContent='Enter at least two characters.';show($('candidate-error'),true);return}
 $('find').disabled=true;$('find').textContent='Searching…';show($('candidate-error'),false);$('candidates').replaceChildren();show($('search-panel'),false);
 try{
  const p=await post('/api/meta/candidates',{query,year:$('year').value?Number($('year').value):null,format:$('format').value});selectedId=null;
  if(!p.candidates.length)$('candidates').append(el('p','No candidates. Try an alternate title.'));
  for(const c of p.candidates){
   const card=el('div',null,'candidate'),info=el('div'),side=el('div');
   info.append(el('strong',title(c)),el('div',[c.title.native,c.title.romaji,c.title.english].filter(Boolean).join(' · '),'meta'),el('div',(c.format||'Unknown')+' · '+(c.season_year||'Year unknown')+' · '+(c.episodes??'Unknown')+' episodes · AniList '+c.anilist_id,'meta'));
   side.append(el('div',Math.round(c.score*100)+'%','score'));
   const b=el('button','Select');b.addEventListener('click',()=>{selectedId=c.anilist_id;$('candidates').querySelectorAll('.candidate').forEach(x=>x.classList.remove('selected'));card.classList.add('selected');$('selected').textContent=title(c)+' · AniList '+c.anilist_id;$('note').textContent='Identity selected explicitly.';show($('search-panel'),true)});
   side.append(b);card.append(info,side);$('candidates').append(card);
  }
  if(p.warnings?.length)$('candidates').append(el('div',p.warnings.join(' · '),'alert'));
 }catch(e){$('candidate-error').textContent=e.message;show($('candidate-error'),true)}
 finally{$('find').disabled=false;$('find').textContent='Find candidates'}
});
const formatSize=raw=>{const bytes=Number(raw);if(!Number.isFinite(bytes)||bytes<=0)return 'Size unavailable';const units=['B','KiB','MiB','GiB','TiB'];let value=bytes,index=0;while(value>=1024&&index<units.length-1){value/=1024;index++}return value.toFixed(index===0?0:(value<10?2:1))+' '+units[index]};
const safePage=value=>{try{const u=new URL(value);return u.protocol==='https:'&&u.hostname&&!u.username&&!u.password?u.href:''}catch(_){return ''}};
$('search').addEventListener('click',async()=>{
 if(!selectedId)return;$('search').disabled=true;$('search').textContent='Searching…';show($('search-error'),false);
 try{
  const p=await post('/api/search',{query:$('query').value.trim(),selected_anilist_id:selectedId,season_number:$('season').value?Number($('season').value):null,limit:Number($('limit').value)});
  const releases=[...(p.name_sorted_releases||[])].sort((a,b)=>(a.title||'').localeCompare(b.title||'',undefined,{sensitivity:'base'}));
  $('result-summary').textContent=(p.name_sorted_count??releases.length)+' candidates · alphabetical by release title · '+((p.provider_status||[]).length)+' provider status records.';
  const root=$('name-results');root.replaceChildren();
  if(!releases.length)root.append(el('p','No releases were returned by the providers.','empty-state'));
  for(const item of releases){
   const card=el('article',null,'name-release');
   const url=safePage(item.page_url),heading=url?el('a',item.title||'Untitled release','release-title-link'):el('strong',item.title||'Untitled release','release-title-link');
   if(url){heading.href=url;heading.target='_blank';heading.rel='noopener noreferrer';heading.title='Open original source page'}
   card.append(heading);
   const seasonLabel=item.season?'Season '+item.season:(item.season_context?'Season unknown · searched in S'+item.season_context:'Season unknown');
   card.append(el('div',[item.provider,item.release_kind,seasonLabel,item.is_batch?'Batch':'Single',formatSize(item.size_bytes)].join(' · '),'meta'));
   let statusText='Identity not verified';
   let statusClass='verification-unverified';
   if(item.verification_status==='IDENTITY_AND_EPISODE_VERIFIED'){statusText='Identity and episode verified';statusClass='verification-verified'}
   else if(item.verification_status==='IDENTITY_VERIFIED_BATCH_PARTIAL'){statusText='Identity verified · batch partially resolved';statusClass='verification-pending'}
   else if(item.verification_status==='IDENTITY_VERIFIED_EPISODE_UNRESOLVED'){statusText='Identity verified · episode unresolved';statusClass='verification-pending'}
   card.append(el('div',statusText,'verification-label '+statusClass));
   if(item.identity_verification_reason)card.append(el('p',item.identity_verification_reason,'meta'));
   if(item.episode_verification_reason)card.append(el('p',item.episode_verification_reason,'meta'));
   if(!url)card.append(el('p','Source page URL unavailable. No link was fabricated.','meta'));
   root.append(card);
  }
  show($('results'),true);
 }catch(e){$('search-error').textContent=e.message;show($('search-error'),true)}
 finally{$('search').disabled=false;$('search').textContent='Search and sort by name'}
});
})();