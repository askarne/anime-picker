(()=>{'use strict';
const form=document.getElementById('settings-form');
const message=document.getElementById('settings-message');
const safeValue=(value)=>{const v=String(value??'').trim();if(/[\\r\\n\\0]/.test(v))throw new Error('A field contains an invalid line break.');return v;};
form.addEventListener('submit',(event)=>{
 event.preventDefault();
 try{
  const lines=['# Anime Picker local configuration','# Generated in your browser. Keep this file private.',''];
  for(const field of form.elements){
   if(!field.name)continue;
   let value;
   if(field.type==='checkbox')value=field.checked?'1':'0';
   else value=safeValue(field.value);
   if(field.name==='ANIDB_CLIENT_VERSION' && (!/^\\d+$/.test(value)||Number(value)<1))throw new Error('AniDB client version must be a positive integer.');
   if(['ANIME_PICKER_RATE_LIMIT','ANIME_PICKER_RATE_WINDOW_SECONDS','ANIME_PICKER_RATE_LIMIT_MAX_CLIENTS','ANIME_PICKER_SEARCH_MAX_CONCURRENCY'].includes(field.name)&&(!/^\\d+$/.test(value)||Number(value)<1))throw new Error(field.name+' must be a positive integer.');
   if(value!=='')lines.push(field.name+'='+value);
  }
  const blob=new Blob([lines.join('\\n')+'\\n'],{type:'text/plain;charset=utf-8'});
  const url=URL.createObjectURL(blob),link=document.createElement('a');
  link.href=url;link.download='.env';link.style.display='none';document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
  message.textContent='The .env file was generated in your browser. Move it into gate5/anime-picker-v7-alpha/ beside pyproject.toml, then restart Anime Picker.';
  message.classList.add('success');
 }catch(error){message.textContent=error.message;message.classList.remove('success');}
});
})();