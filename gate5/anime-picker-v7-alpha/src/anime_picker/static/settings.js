(()=>{'use strict';
const form=document.getElementById('settings-form');
const message=document.getElementById('settings-message');
const safeValue=(value)=>{const v=String(value??'').trim();if(/[\r\n\0]/.test(v))throw new Error('A field contains an invalid line break.');return v;};
const testButton=document.getElementById('test-providers');
const testSummary=document.getElementById('provider-test-summary');
const testResults=document.getElementById('provider-test-results');
testButton.addEventListener('click',async()=>{
 const query=document.getElementById('test-query').value.trim();
 if(query.length<2){testSummary.textContent='Enter at least two characters for the test title.';return;}
 testButton.disabled=true;testButton.textContent='Testing…';testSummary.textContent='Contacting configured providers…';testResults.replaceChildren();
 try{
  const response=await fetch('/api/providers/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query})});
  const payload=await response.json();
  if(!response.ok)throw new Error(payload.detail?.message||payload.detail||('HTTP '+response.status));
  testSummary.textContent=payload.connected+' provider(s) responded successfully out of '+payload.tested+' tested. Sources requiring a mapped anime ID are marked separately.';
  for(const item of payload.results){
   const row=document.createElement('div');row.className='provider-result';
   const name=document.createElement('strong');name.textContent=item.provider;
   const status=document.createElement('span');status.className='provider-status '+item.status.toLowerCase();status.textContent=item.status;
   const detail=document.createElement('small');detail.textContent=(item.message||'')+(item.received!==undefined?' · '+item.received+' result(s)':'');
   row.append(name,status,detail);testResults.append(row);
  }
 }catch(error){testSummary.textContent='Test request failed: '+error.message;}
 finally{testButton.disabled=false;testButton.textContent='Test provider connections';}
});
form.addEventListener('submit',async(event)=>{
 event.preventDefault();
 const submit=form.querySelector('button[type="submit"]');
 try{
  const values={};
  for(const field of form.elements){
   if(!field.name)continue;
   const value=field.type==='checkbox'?(field.checked?'1':'0'):safeValue(field.value);
   if(field.type==='password' && value==='')continue;
   if(field.name==='ANIDB_CLIENT_VERSION' && (!/^\d+$/.test(value)||Number(value)<1))throw new Error('AniDB client version must be a positive integer.');
   if(['ANIME_PICKER_RATE_LIMIT','ANIME_PICKER_RATE_WINDOW_SECONDS','ANIME_PICKER_RATE_LIMIT_MAX_CLIENTS','ANIME_PICKER_SEARCH_MAX_CONCURRENCY'].includes(field.name)&&(!/^\d+$/.test(value)||Number(value)<1))throw new Error(field.name+' must be a positive integer.');
   values[field.name]=value;
  }
  submit.disabled=true;submit.textContent='Saving…';message.textContent='Writing local .env…';
  const response=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({values})});
  const payload=await response.json();
  if(!response.ok)throw new Error(payload.detail||('HTTP '+response.status));
  message.textContent=payload.message+' Blank password fields were left unchanged.';
  message.classList.add('success');
 }catch(error){message.textContent='Could not save settings: '+error.message;message.classList.remove('success');}
 finally{submit.disabled=false;submit.textContent='Save settings to .env';}
});
})();
