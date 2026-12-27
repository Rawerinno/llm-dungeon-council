'use strict';
const $=id=>document.getElementById(id);
const el=(tag,content='',cls='')=>{const n=document.createElement(tag);if(cls)n.className=cls;n.textContent=String(content);return n;};
let catalog={},ollama=null,chosen=new Set(),activeId=null,current=null,isLoading=false,isSending=false,poll=null,historyOpen=false,selectionToken=0;
function message(id,text,error=false){const n=$(id);n.textContent=text;n.classList.toggle('error',error);}
async function api(path,method='GET',body){
 const res=await fetch(path,{method,headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
 const data=await res.json();
 if(!res.ok)throw Error(data.error||'Request failed.');
 return data;
}
function renderModels(){
 const live=$('mode').value==='live';const box=$('models');box.replaceChildren();
 for(const [id,name] of Object.entries(catalog)){
  const installed=!!ollama?.models?.[id]?.installed;
  if(live&&!installed)chosen.delete(id);
  const label=el('label','','model-toggle'),input=el('input');input.type='checkbox';input.value=id;input.checked=chosen.has(id);input.disabled=live&&!installed;
  input.addEventListener('change',()=>{if(input.checked)chosen.add(id);else chosen.delete(id);});
  label.append(input,el('span',name),el('small',installed?'Installed':live?'Missing':'Demo ready'));box.append(label);
 }
}
async function refreshStatus(initial=false){
 $('refresh-status').disabled=true;
 try{
  const x=await api('/api/status');catalog=x.catalog;ollama=x.ollama;
  $('connection').textContent=ollama.available?'Ollama connected · '+Object.values(ollama.models).filter(m=>m.installed).length+'/6 installed':'Ollama unavailable · Demo ready';
  if(initial){$('title').value=x.default_title;$('scenario').value=x.default_scenario;$('location').value=x.default_location;chosen=new Set(Object.keys(catalog).slice(0,2));}
  renderModels();document.body.classList.add('ready');
 }catch(e){$('connection').textContent='Local server unavailable';message('create-status',e.message,true);}
 finally{$('refresh-status').disabled=false;}
}
$('mode').onchange=()=>{
 if($('mode').value==='live'){
  chosen=new Set([...chosen].filter(m=>ollama?.models?.[m]?.installed));
  if(!chosen.size)chosen=new Set(Object.keys(catalog).filter(m=>ollama?.models?.[m]?.installed).slice(0,1));
 }
 renderModels();
};
$('select-all').onclick=()=>{chosen=new Set(Object.keys(catalog).filter(m=>$('mode').value==='demo'||ollama?.models?.[m]?.installed));renderModels();};
$('select-none').onclick=()=>{chosen.clear();renderModels();};
$('refresh-status').onclick=()=>refreshStatus(false);
async function listCampaigns(){
 try{
  const x=await api('/api/campaigns'),box=$('campaigns');box.replaceChildren();
  if(!x.campaigns.length)box.append(el('p','No campaigns yet.','muted'));
  for(const c of x.campaigns){
   const b=el('button','','saved'+(c.id===activeId?' active':''));b.type='button';
   b.append(el('span',c.title),el('small',c.mode.toUpperCase()+' · '+c.models.length+' GM(s) · Turn '+c.turn));b.onclick=()=>openCampaign(c.id);box.append(b);
  }
  return x.campaigns;
 }catch(e){$('campaigns').replaceChildren(el('p',e.message,'status error'));return [];}
}
$('refresh-campaigns').onclick=listCampaigns;
$('create-form').onsubmit=async ev=>{
 ev.preventDefault();if(isLoading||!chosen.size){message('create-status','Select at least one available model.',true);return;}
 isLoading=true;$('create').disabled=true;message('create-status','Creating campaign…');
 try{
  const x=await api('/api/campaigns','POST',{title:$('title').value,scenario:$('scenario').value,location:$('location').value,mode:$('mode').value,seed:Number($('seed').value),concurrency:Number($('concurrency').value),models:[...chosen]});
  message('create-status','Campaign saved.');await openCampaign(x.campaign.id);
 }catch(e){message('create-status',e.message,true);}
 finally{isLoading=false;$('create').disabled=false;}
};
function stopPoll(){if(poll!==null){clearTimeout(poll);poll=null;}}
async function openCampaign(id){
 stopPoll();activeId=id;current=null;historyOpen=false;$('toggle-history').textContent='Show full history';$('toggle-history').setAttribute('aria-pressed','false');
 const token=++selectionToken;$('send').disabled=true;message('turn-status','Loading…');
 try{localStorage.setItem('dungeon-active',id);}catch(_){}
 await loadSnapshot(token);await listCampaigns();
}
async function loadSnapshot(token=selectionToken){
 if(!activeId||token!==selectionToken)return;
 const id=activeId;
 try{
  const x=await api('/api/campaigns/'+id);
  if(token!==selectionToken||id!==activeId)return;
  current=x;render(x);
  if(x.pending){
   stopPoll();poll=setTimeout(()=>loadSnapshot(token),1000);
  }else{
   stopPoll();await listCampaigns();
  }
 }catch(e){if(token===selectionToken){message('turn-status',e.message,true);$('send').disabled=false;}}
}
function render(snapshot){
 const {campaign:c,pending,metrics}=snapshot;
 $('empty').hidden=true;$('active').hidden=false;
 $('campaign-title').textContent=c.title;$('campaign-scenario').textContent=c.scenario;
 $('campaign-mode').textContent=(c.mode==='demo'?'Scripted demo · not model output':'Live Ollama')+' · '+(c.concurrency===1?'Sequential':c.concurrency+' concurrent');
 $('turn-count').textContent=c.turn;$('model-count').textContent=c.models.length;$('campaign-seed').textContent=c.seed;
 const finished=Object.values(c.branches).every(b=>b.state.status==='ended')||c.turn>=100;
 $('send').disabled=!!pending||isSending||finished;$('action-kind').disabled=!!pending||finished;$('action-text').disabled=!!pending||finished;
 if(pending)message('turn-status','Turn '+pending.turn+' · '+pending.completed.length+'/'+pending.total+' branches completed…');
 else if(snapshot.last_error)message('turn-status',snapshot.last_error,true);
 else if(finished)message('turn-status','Campaign ended. Export results or create another.');
 else message('turn-status',c.turn?'Turn '+c.turn+' saved. Choose your next action.':'Choose an action to begin.');
 const grid=$('branches');grid.replaceChildren();
 for(const id of c.models){
  const b=c.branches[id],s=b.state,last=b.history.at(-1),card=el('article','','panel branch-card');
  const top=el('div','','section-top'),name=el('div');name.append(el('h3',catalog[id]||id),el('div',id,'model-id'));
  const label=pending?(pending.completed.includes(id)?'Completed':'Working…'):s.status==='ended'?'Ended':last?(last.status==='ok'?'Ready':last.status.replaceAll('_',' ')):'Ready';
  top.append(name,el('span',label,'status-pill'+(last&&last.status!=='ok'&&!pending?' failed':'')));
  card.append(top);
  const state=el('div','','branch-state'),nums=el('div','','state-grid');
  for(const [label,value] of [['HP',s.hp+' / '+s.max_hp],['Supplies',s.supplies]]){
   const n=el('div');n.append(el('span',label),el('strong',value));nums.append(n);
  }
  const loc=el('div');loc.append(el('span','Location','location-label'),el('div',s.location,'location'));
  state.append(nums,loc,el('div','Inventory: '+s.inventory.join(' · '),'facts'),el('div','Clues: '+(s.clues.join(' · ')||'None yet'),'facts'));card.append(state);
  const log=el('div','','turn-log');
  if(!last){log.append(el('p','Awaiting the first player action.','muted'));}
  for(const row of (historyOpen?b.history:b.history.slice(-1))){
   const entry=el('div','','turn-entry');
   entry.append(el('p','TURN '+row.turn+(row.simulated?' · DEMO':''),'turn-meta'),el('p',row.action.kind+' · '+row.action.text,'action-summary'),el('p',row.mechanics.summary,'outcome'),el('p',row.narrative,'narration'));
   if(row.accepted_event)entry.append(el('p','Accepted '+row.accepted_event.kind+': '+row.accepted_event.detail,'outcome'));
   if(row.error)entry.append(el('p',row.error,'problem'));
   if(row.latency_seconds!==null)entry.append(el('p',row.latency_seconds.toFixed(3)+' s · '+row.status.replaceAll('_',' '),'action-summary'));
   if(row===last&&row.choices.length&&!pending&&!finished){
    const choices=el('div','','choices');
    for(const choice of row.choices){const b=el('button',choice);b.type='button';b.onclick=()=>{$('action-text').value=choice;$('action-kind').focus();message('turn-status','Suggested action copied. Choose its mechanical type and submit.');};choices.append(b);}
    entry.append(choices);
   }
   log.append(entry);
  }
  card.append(log);grid.append(card);
 }
 $('diagnostic-note').textContent=c.mode==='demo'?'Scripted fixture results only. Timings do not represent LLM performance.':'Structured output, explicit event-validation failures and request timing. These are not scores of narrative quality.';
 $('metrics').replaceChildren();
 for(const r of metrics){
  const row=el('tr');for(const v of [catalog[r.model]||r.model,r.attempted,r.valid_json,r.rule_violations,r.invalid_outputs,r.inference_errors,r.accepted_events,r.mean_latency_seconds===null?'—':r.mean_latency_seconds.toFixed(3)+' s'])row.append(el('td',v));$('metrics').append(row);
 }
}
$('action-form').onsubmit=async ev=>{
 ev.preventDefault();if(!current||current.pending||isSending)return;
 const id=activeId,token=selectionToken;
 isSending=true;$('send').disabled=true;message('turn-status','Submitting shared action…');
 try{
  await api('/api/campaigns/'+id+'/turn','POST',{kind:$('action-kind').value,text:$('action-text').value,expected_turn:current.campaign.turn});
  if(token===selectionToken){$('action-text').value='';}
 }catch(e){if(token===selectionToken){message('turn-status',e.message,true);isSending=false;$('send').disabled=false;return;}}
 finally{isSending=false;}
 if(token===selectionToken)await loadSnapshot(token);
};
$('toggle-history').onclick=()=>{historyOpen=!historyOpen;$('toggle-history').textContent=historyOpen?'Show latest turn':'Show full history';$('toggle-history').setAttribute('aria-pressed',String(historyOpen));if(current)render(current);};
$('export').onclick=()=>{
 if(!current)return;
 const data={...current.campaign,metrics:current.metrics};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
 const a=el('a');a.href=url;a.download='dungeon-campaign-'+current.campaign.id+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
};
(async()=>{await refreshStatus(true);const campaigns=await listCampaigns();let last=null;try{last=localStorage.getItem('dungeon-active');}catch(_){}if(campaigns.some(c=>c.id===last))await openCampaign(last);})();
