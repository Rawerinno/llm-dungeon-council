'use strict';
const $=id=>document.getElementById(id);
const el=(tag,content='',cls='')=>{const n=document.createElement(tag);if(cls)n.className=cls;n.textContent=String(content);return n;};
let deleteCandidate=null,deleting=false,diceKey=null,diceIsRolling=false,diceCancelling=false,diceAudio=null,diceMuted=false;
try{diceMuted=localStorage.getItem("dungeon-dice-muted")==="true";}catch(_){}
let imageSettingsKey=null,screen="new",researchView="evaluation",benchmarkChosen=new Set();
const worldPanels=new Map();
let sceneBackdrop='',sceneBackdropCampaign='',galleryExpanded=false,backdropEnabled=true;
try{backdropEnabled=localStorage.getItem('dungeon-scene-backdrop')!=='false';}catch(_){}
$('page-backdrop-toggle').checked=backdropEnabled;
function updateBackdropVisibility(){
 const visible=screen==='play'&&!!sceneBackdrop&&sceneBackdropCampaign===activeId;
 $('world-backdrop').hidden=!visible||!backdropEnabled;
 $('scene-visual').classList.toggle('has-backdrop',visible);
}
function setSceneBackdrop(c,url){
 // Ignore stale callbacks and reject anything except this campaign's local art.
 if(!c||c.id!==activeId)return;
 const valid=typeof url==='string'&&url.startsWith('/api/campaigns/'+c.id+'/art/')?url:'';
 if(sceneBackdrop!==valid||sceneBackdropCampaign!==c.id){
  sceneBackdrop=valid;sceneBackdropCampaign=c.id;
  const css=document.documentElement.style;
  if(valid)css.setProperty('--scene-image','url('+JSON.stringify(valid)+')');
  else css.removeProperty('--scene-image');
  $('world-backdrop').dataset.artUrl=valid;
 }
 updateBackdropVisibility();
}
function resetSceneBackdrop(){
 sceneBackdrop='';sceneBackdropCampaign='';
 document.documentElement.style.removeProperty('--scene-image');delete $('world-backdrop').dataset.artUrl;
 updateBackdropVisibility();
}
function syncGallery(){
 const hasArt=!!sceneBackdrop&&sceneBackdropCampaign===activeId;
 const toggle=$('toggle-artwork');toggle.hidden=!hasArt;
 $('scene-visual').classList.toggle('artwork-open',hasArt&&galleryExpanded);
 toggle.setAttribute('aria-pressed',String(hasArt&&galleryExpanded));
 toggle.setAttribute('aria-label',galleryExpanded?'Hide original artwork':'Show original artwork');
 toggle.title=galleryExpanded?'Hide original artwork':'Show original artwork';
 $('artwork-toggle-label').textContent=galleryExpanded?'Hide artwork':'Artwork';
}
$('toggle-artwork').onclick=()=>{galleryExpanded=!galleryExpanded;syncGallery();};
$('page-backdrop-toggle').onchange=()=>{
 backdropEnabled=$('page-backdrop-toggle').checked;
 try{localStorage.setItem('dungeon-scene-backdrop',String(backdropEnabled));}catch(_){}
 updateBackdropVisibility();
};
function symbol(value,cls='ui-symbol'){const icon=el('span',value,cls);icon.setAttribute('aria-hidden','true');return icon;}

const FIGHTER='srd-fighter-v1',EXPEDITION='duskbound-expedition-v1';
const isFighter=rules=>rules===FIGHTER||rules===EXPEDITION;
const legacyActions=Array.from($('action-kind').options).map(o=>[o.value,o.textContent]);
const fighterActions=[['auto','Automatic · GM decides'],['check','Ability / skill check'],['save','Saving throw'],['initiative','Roll initiative'],['attack','Attack'],['dodge','Dodge'],['second_wind','Second Wind'],['short_rest','Short rest'],['long_rest','Long rest'],['death_save','Death saving throw'],['recover','Wait to recover'],['move','Move · no roll'],['prepare','Prepare weapon'],['routine','Routine · no roll']];
let expeditionScenarios=[],expeditionRoles=[],tacticalAction=null,tacticalTarget=null,tacticalCampaign=null,expeditionCouncilOpen=false;
let fighterScenarios=[],fighterCharacter={},fighterWeapons={},fighterSkills={},legacyStarter={},lastScenario=-1,actionRules=null;
const signed=v=>v<0?String(v):'+'+v;
function randomScenario(){
 const scenarios=$('ruleset').value===EXPEDITION?expeditionScenarios:fighterScenarios;
 if(!scenarios.length)return;
 let index=Math.floor(Math.random()*scenarios.length);
 if(index===lastScenario&&scenarios.length>1)index=(index+1)%scenarios.length;
 lastScenario=index;const a=scenarios[index];$('title').value=a.title;$('location').value=a.location;$('scenario').value=a.scenario;$('seed').value=String(crypto.getRandomValues(new Uint32Array(1))[0]>>>1);
}
function setupRules(){
 const fighter=isFighter($('ruleset').value), expedition=$('ruleset').value===EXPEDITION;
 $('expedition-intro').hidden=!expedition;
 $('selection-count').textContent=expedition?'Six specialists':'Choose one';
 $('fighter-help').hidden=!fighter||expedition;$('expedition-help').hidden=!expedition;$('legacy-help').hidden=fighter;
 $('fighter-preview').hidden=!fighter;$('random-scenario').hidden=!fighter;$('legacy-archetype').hidden=fighter;$('legacy-difficulty').hidden=fighter;
 if(fighter){$('appearance').value=fighterCharacter.appearance||'';randomScenario();}
 else{if(legacyStarter.title){$('title').value=legacyStarter.title;$('location').value=legacyStarter.location;$('scenario').value=legacyStarter.scenario;$('seed').value='42';}$('appearance').value=defaultCharacter.appearance||'';}
 renderModels();
}
$('ruleset').onchange=setupRules;$('random-scenario').onclick=randomScenario;
$('fighter-weapon').onchange=()=>{$('fighter-preview').querySelector('span').textContent='HP 14 · AC '+(fighterWeapons[$('fighter-weapon').value]?.ac||19)+' · Proficiency +2';};
function fillOptions(id,items){const select=$(id);select.replaceChildren();for(const [v,label] of items){const o=el('option',label);o.value=v;select.append(o);}}
function fighterFields(){
 const active=isFighter(current?.campaign?.rules),k=$('action-kind').value;
 $('fighter-action-fields').hidden=!active||!['check','save','attack','prepare'].includes(k);
 $('fighter-check-fields').hidden=!['check','save'].includes(k);$('fighter-skill-wrap').hidden=k!=='check';
 $('fighter-advantage-wrap').hidden=!['check','save','attack'].includes(k);$('fighter-prepare-wrap').hidden=k!=='prepare';$('fighter-bonus-wrap').hidden=k!=='attack';
}
function fighterActionData(){
 const kind=$('action-kind').value;
 if(kind==='check'||kind==='save')return {ability:$('fighter-ability').value,skill:kind==='check'?$('fighter-skill').value:'',dc:Number($('fighter-dc').value),advantage:$('fighter-advantage').value};
 if(kind==='prepare')return {weapon:$('fighter-prepare').value};
 if(kind==='attack')return {advantage:$('fighter-advantage').value,second_wind:$('fighter-bonus').checked};
 return {};
}

let benchmarkCatalog=null,benchmarkActive=null,benchmarkData=null,benchmarkPoll=null,benchmarkToken=0,imageReady=false,equipment={},branchFocus="",catalog={},archetypes={},defaultScenario="",defaultCharacter={},ollama=null,chosen=new Set(),activeId=null,current=null,isLoading=false,isSending=false,isArtSending=false,poll=null,historyOpen=false,selectionToken=0;
function message(id,text,error=false){const n=$(id);n.textContent=text;n.classList.toggle('error',error);}
async function api(path,method='GET',body){
 const res=await fetch(path,{method,headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
 const data=await res.json();
 if(!res.ok)throw Error(data.error||'Request failed.');
 return data;
}
function selectionChanged(){
 const expedition=$('ruleset').value===EXPEDITION;
 $('model-heading').textContent=expedition?'The council':'Game Master';
 $('selection-count').textContent=expedition?chosen.size+'/6 ready':chosen.size?'1 selected':'Choose one';
 $('create').disabled=isLoading||chosen.size!==(expedition?6:1);
 updateBenchmarkEstimate();
}
function renderModels(){
 const expedition=$('ruleset').value===EXPEDITION, installedModels=Object.keys(catalog).filter(m=>ollama?.models?.[m]?.installed);
 if(expedition){chosen.clear();for(const m of installedModels)chosen.add(m);}else if(chosen.size!==1){chosen.clear();if(installedModels.length)chosen.add(installedModels[0]);}
 for(const [container,selection] of [['models',chosen],['benchmark-models',benchmarkChosen]]){
  const box=$(container);box.replaceChildren();
  for(const [id,name] of Object.entries(catalog)){
   const installed=!!ollama?.models?.[id]?.installed;
   if(!installed)selection.delete(id);
   const label=el('label','','model-toggle'),input=el('input');input.type=container==='models'&&!expedition?'radio':'checkbox';if(container==='models')input.name='story-model';input.value=id;input.checked=selection.has(id);input.disabled=!installed||(container==='models'&&expedition);
   input.addEventListener('change',()=>{if(container==='models')selection.clear();if(input.checked)selection.add(id);else selection.delete(id);selectionChanged();});
   label.append(input,el('span',name),el('small',!installed?'Not installed':container==='models'&&expedition?(expeditionRoles[Object.keys(catalog).indexOf(id)]||'Council'):''));box.append(label);
  }
 }
 selectionChanged();
}
function selectResearchView(next){
 researchView=next;
 $('evaluation-view').hidden=next!=='evaluation';$('bench-view').hidden=next!=='benchmark';
 for(const id of ['evaluation','benchmark']){const button=$('tab-'+id);button.classList.toggle('selected',id===next);button.setAttribute('aria-pressed',String(id===next));}
 if(next==='benchmark'&&!$('review-panel').hidden){$('review-panel').hidden=true;$('review-toggle').textContent='Open blind review';setBlindUI(false);}
}
function showScreen(next,scroll=false){
 if(next==='play'&&!activeId)next='new';
 if(next==='play'&&!$('review-panel').hidden){$('review-panel').hidden=true;$('review-toggle').textContent='Open blind review';setBlindUI(false);}
 screen=next;document.body.dataset.view=next;updateBackdropVisibility();
 const helpRules=next==='new'?$('ruleset').value:current?.campaign?.rules;const helpFighter=isFighter(helpRules);$('fighter-help').hidden=helpRules!==FIGHTER;$('expedition-help').hidden=helpRules!==EXPEDITION;$('legacy-help').hidden=helpFighter;
 $('empty').hidden=next!=='new';$('active').hidden=next!=='play';$('research-workspace').hidden=next!=='research';
 $('nav-play').disabled=!activeId;
 for(const id of ['new','play','research']){const n=$('nav-'+id);n.classList.toggle('selected',id===next);if(id===next)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current');}
 $('campaign-research').hidden=!current;$('research-no-campaign').hidden=!!current;
 if(current)$('research-campaign-name').textContent=current.campaign.title;
 if(scroll)window.scrollTo(0,0);
}
$('nav-new').onclick=()=>{if(screen!=='new'&&isFighter($('ruleset').value))randomScenario();showScreen('new',true);};
$('nav-play').onclick=()=>showScreen('play',true);
$('nav-research').onclick=()=>{selectResearchView(current?'evaluation':'benchmark');showScreen('research',true);};
$('tab-evaluation').onclick=()=>selectResearchView('evaluation');
$('tab-benchmark').onclick=()=>selectResearchView('benchmark');
$('benchmark-select-all').onclick=()=>{benchmarkChosen=new Set(Object.keys(catalog).filter(m=>ollama?.models?.[m]?.installed));renderModels();};
$('benchmark-select-none').onclick=()=>{benchmarkChosen.clear();renderModels();};
async function refreshStatus(initial=false){
 $('refresh-status').disabled=true;
 try{
  const x=await api('/api/status');catalog=x.catalog;ollama=x.ollama;archetypes=x.archetypes||{};equipment=x.equipment||{};defaultScenario=x.default_scenario;defaultCharacter=x.default_character||{};
  $('connection').textContent=ollama.available?'Ollama · '+Object.values(ollama.models).filter(m=>m.installed).length+'/6 ready':'Start Ollama';
  if(initial){$('title').value=x.default_title;$('scenario').value=x.default_scenario;$('location').value=x.default_location;chosen=new Set(Object.keys(catalog).filter(m=>ollama?.models?.[m]?.installed).slice(0,1));benchmarkChosen=new Set(chosen);$('trade-item').replaceChildren();for(const [id,item] of Object.entries(equipment)){const o=el('option',item.name+' · '+item.price+' coins');o.value=id;$('trade-item').append(o);}$('character-name').value=defaultCharacter.name||'Rowan';$('appearance').value=defaultCharacter.appearance||'';$('archetype').replaceChildren();for(const [id,a] of Object.entries(archetypes)){const o=el('option',a.label);o.value=id;$('archetype').append(o);}}
  expeditionScenarios=x.expedition_scenarios||[];expeditionRoles=x.expedition_roles||[];fighterScenarios=x.fighter_scenarios||[];fighterCharacter=x.fighter_character||{};fighterSkills=x.fighter_skills||{};fighterWeapons=x.fighter_weapons||{};
  legacyStarter={title:x.default_title,scenario:x.default_scenario,location:x.default_location};
  if(initial){fillOptions('fighter-ability',Object.keys(fighterCharacter.scores||{}).map(a=>[a,a]));fillOptions('fighter-skill',[['','None'],...Object.entries(fighterSkills).map(([skill,ability])=>[skill,skill+' · '+ability])]);fillOptions('fighter-prepare',Object.entries(fighterWeapons).map(([id,w])=>[id,w.name+' · '+w.mastery]));setupRules();}
  renderModels();document.body.classList.add('ready');
 }catch(e){$('connection').textContent='Local server unavailable';message('create-status',e.message,true);}
 finally{$('refresh-status').disabled=false;}
}
$('mode').onchange=()=>{
 $('refine-art').disabled=$('mode').value!=='live';
 if($('mode').value==='live'){
  chosen=new Set([...chosen].filter(m=>ollama?.models?.[m]?.installed));
  if(!chosen.size)chosen=new Set(Object.keys(catalog).filter(m=>ollama?.models?.[m]?.installed).slice(0,1));
 }
 renderModels();
};
$('refresh-status').onclick=()=>{refreshStatus(false);refreshImageStatus();};
async function refreshImageStatus(){
 $('check-image').disabled=true;$('image-connection').textContent='Checking…';
 try{
  const x=await api('/api/art/status?backend='+$('art-backend').value);imageReady=x.ready;
  $('image-connection').textContent=x.ready?'Connected'+(x.device?' · '+x.device:''):x.available?'No checkpoint':'Offline';
  $('image-connection').classList.toggle('connected',x.ready);
  message('image-setup-status',x.message,!x.ready);
  if(x.ready&&x.backend==='intel'&&x.protocol!==2)$('image-setup').open=true;
 }catch(e){imageReady=false;$('image-connection').textContent='Offline';message('image-setup-status',e.message,true);}
 finally{$('check-image').disabled=false;}
}
function qualityOptions(select,backend,selected){
 const profiles=backend==='intel'?[['ultra','Ultra Fast · 384² / 2 steps'],['turbo','Turbo · 512² / 4 steps'],['cinematic','Cinematic · 640² / 8 steps']]:[['fast','Fast · 14 steps'],['balanced','Balanced · 20 steps']];
 select.replaceChildren();for(const [id,title] of profiles){const o=el('option',title);o.value=id;select.append(o);}
 select.value=profiles.some(p=>p[0]===selected)?selected:backend==='intel'?'turbo':'fast';
}
$('art-backend').onchange=()=>{
 const engine=$('art-backend').value;qualityOptions($('art-quality'),engine);
 $('intel-setup-guide').hidden=engine!=='intel';$('webui-setup-guide').hidden=engine!=='webui';refreshImageStatus();
};
$('check-image').onclick=refreshImageStatus;
async function listCampaigns(){
 try{
  const x=await api('/api/campaigns'),box=$('campaigns');box.replaceChildren();
  if(!x.campaigns.length)box.append(el('p','No campaigns yet.','muted'));
  for(const c of x.campaigns){
   const b=el('button','','saved'+(c.id===activeId?' active':''));b.type='button';
   b.append(el('span',c.title),el('small',c.models.length+' GM · Turn '+c.turn));b.onclick=()=>openCampaign(c.id);
   const item=el('div','','saved-row');item.append(b);
   if(!c.benchmark){const remove=el('button','×','delete-saved');remove.type='button';remove.title='Delete campaign';remove.setAttribute('aria-label','Delete '+c.title);remove.onclick=()=>confirmCampaignDeletion(c);item.append(remove);}
   box.append(item);
  }
  return x.campaigns;
 }catch(e){$('campaigns').replaceChildren(el('p',e.message,'status error'));return [];}
}
function confirmCampaignDeletion(c){
 if(deleting)return;deleteCandidate=c;
 $('delete-campaign-name').textContent=c.title+' · Turn '+c.turn;
 $('delete-error').hidden=true;$('delete-error').textContent='';
 $('delete-campaign-dialog').showModal();$('cancel-delete').focus();
}
function cancelDeletion(){if(!deleting){deleteCandidate=null;$('delete-campaign-dialog').close();}}
$('cancel-delete').onclick=cancelDeletion;
$('delete-campaign-dialog').addEventListener('cancel',e=>{e.preventDefault();cancelDeletion();});
$('confirm-delete').onclick=async()=>{
 if(!deleteCandidate||deleting)return;const c=deleteCandidate;
 deleting=true;$('confirm-delete').disabled=true;$('cancel-delete').disabled=true;
 $('delete-error').hidden=true;$('confirm-delete').textContent='Deleting…';
 try{
  const result=await api('/api/campaigns/'+c.id+'/delete','POST',{confirm:true,expected_turn:c.turn});
  if(activeId===c.id){stopPoll();selectionToken++;activeId=null;current=null;galleryExpanded=false;resetSceneBackdrop();syncGallery();worldPanels.clear();resetDice();$('review-panel').hidden=true;$('research-summary').hidden=true;setBlindUI(false);try{localStorage.removeItem('dungeon-active');}catch(_){}showScreen('new',true);}
  deleteCandidate=null;$('delete-campaign-dialog').close();await listCampaigns();
  $('campaign-list-status').hidden=false;message('campaign-list-status',result.warning||'Campaign deleted.',!!result.warning);
 }catch(e){$('delete-error').hidden=false;message('delete-error',e.message,true);}
 finally{deleting=false;$('confirm-delete').disabled=false;$('cancel-delete').disabled=false;$('confirm-delete').textContent='Delete campaign';}
};
$('refresh-campaigns').onclick=listCampaigns;
$('create-form').onsubmit=async ev=>{
 ev.preventDefault();if(isLoading||chosen.size!==($('ruleset').value===EXPEDITION?6:1)){message('create-status',$('ruleset').value===EXPEDITION?'Install all six council models.':'Choose one installed Game Master.',true);return;}
 isLoading=true;$('create').disabled=true;message('create-status','Creating campaign…');
 try{
  const x=await api('/api/campaigns','POST',{title:$('title').value,scenario:$('scenario').value,location:$('location').value,mode:$('mode').value,ruleset:$('ruleset').value,weapon:$('fighter-weapon').value,seed:Number($('seed').value),concurrency:Number($('concurrency').value),models:[...chosen],character_name:$('character-name').value,archetype:$('archetype').value,appearance:$('appearance').value,quest_title:$('quest-title').value,quest_objective:$('quest-objective').value,npc_name:$('npc-name').value,npc_description:$('npc-description').value,difficulty:$('difficulty').value,narration:$('narration-style').value,illustrations:{mode:$('art-mode').value,refine:$('refine-art').checked,quality:$('art-quality').value,backend:$('art-backend').value,scope:$('art-scope').value,background:$('background-art').checked,reuse:$('reuse-art').checked,turn_images:$('art-turn-images').value}});
  message('create-status','Campaign saved.');await openCampaign(x.campaign.id);
 }catch(e){message('create-status',e.message,true);}
 finally{isLoading=false;selectionChanged();}
};
function updateBenchmarkEstimate(){
 const suite=benchmarkCatalog?.suites?.[$('benchmark-suite').value];
 const n=Number($('benchmark-seeds').value);const turns=suite?suite.reduce((sum,c)=>sum+c.actions.length,0)*n:0;
 $('benchmark-estimate').textContent=turns?turns+' shared turns · up to '+(turns*benchmarkChosen.size)+' model requests · '+$('mode').value.toUpperCase():'Loading suite…';
 $('benchmark-start').disabled=!benchmarkChosen.size||!!benchmarkData?.busy||!benchmarkCatalog;
}
$('benchmark-suite').onchange=updateBenchmarkEstimate;$('benchmark-seeds').onchange=updateBenchmarkEstimate;
async function listBenchmarks(){
 try{const x=await api('/api/benchmarks'),select=$('benchmark-saved');select.replaceChildren();const blank=el('option','Select a benchmark');blank.value='';select.append(blank);
  for(const b of x.benchmarks){const o=el('option',b.suite.toUpperCase()+' · '+b.mode.toUpperCase()+' · '+b.status+' · '+b.id.slice(0,6));o.value=b.id;select.append(o);}
  if(benchmarkActive)select.value=benchmarkActive;return x.benchmarks;
 }catch(e){message('benchmark-status',e.message,true);return [];}
}
async function loadBenchmark(token=benchmarkToken){
 if(!benchmarkActive||token!==benchmarkToken)return;
 const id=benchmarkActive;
 try{
  const b=await api('/api/benchmarks/'+id);if(token!==benchmarkToken)return;benchmarkData=b;
  const completed=b.cases.filter(c=>c.status==='completed').length,turns=b.report.cases.reduce((v,c)=>v+c.turns,0);
  $('benchmark-progress').hidden=false;$('benchmark-progress').max=b.max_turns;$('benchmark-progress').value=turns;
  message('benchmark-status',b.status.toUpperCase()+' · '+completed+'/'+b.cases.length+' campaigns · '+turns+'/'+b.max_turns+' turns'+(b.error?' · '+b.error:''),!!b.error);
  $('benchmark-pause').hidden=!b.active||b.status==='pausing';$('benchmark-resume').hidden=b.active||b.status==='completed'||b.mode!=='live';$('benchmark-resume').disabled=b.busy;
  $('benchmark-report').hidden=false;updateBenchmarkEstimate();
  if(!$('benchmark-results').hidden)renderBenchmark(b);
  if(benchmarkPoll)clearTimeout(benchmarkPoll);
  if(b.active||b.busy)benchmarkPoll=setTimeout(()=>loadBenchmark(token),1000);
  else {await listBenchmarks();await listCampaigns();if(activeId)await loadSnapshot();}
 }catch(e){message('benchmark-status',e.message,true);}
}
function openBenchmark(id){
 if(benchmarkPoll)clearTimeout(benchmarkPoll);benchmarkActive=id;benchmarkData=null;const token=++benchmarkToken;
 if(id){try{localStorage.setItem('dungeon-benchmark',id);}catch(_){}loadBenchmark(token);}
 else{$('benchmark-progress').hidden=true;$('benchmark-pause').hidden=true;$('benchmark-resume').hidden=true;$('benchmark-report').hidden=true;message('benchmark-status','');updateBenchmarkEstimate();}
}
$('benchmark-saved').onchange=e=>openBenchmark(e.target.value);
$('benchmark-start').onclick=async()=>{
 if(!benchmarkChosen.size||!benchmarkCatalog)return;
 const requestedMode=$('mode').value;
 if(requestedMode==='live'&&!window.confirm('Run the selected local models through the scripted suite? This may take a long time. Images are disabled. Pause after any shared turn.'))return;
 $('benchmark-start').disabled=true;message('benchmark-status','Creating benchmark…');
 try{const r=await api('/api/benchmarks','POST',{suite:$('benchmark-suite').value,seed_count:Number($('benchmark-seeds').value),mode:requestedMode,models:[...benchmarkChosen],concurrency:Number($('benchmark-concurrency').value)});openBenchmark(r.id);await listBenchmarks();}
 catch(e){message('benchmark-status',e.message,true);updateBenchmarkEstimate();}
};
async function benchmarkCommand(command){
 if(!benchmarkActive)return;
 try{await api('/api/benchmarks/'+benchmarkActive+'/'+command,'POST',{});await loadBenchmark();}
 catch(e){message('benchmark-status',e.message,true);}
}
$('benchmark-pause').onclick=()=>benchmarkCommand('pause');$('benchmark-resume').onclick=()=>benchmarkCommand('resume');
function renderBenchmark(b){
 $('benchmark-title').textContent=b.suite.toUpperCase()+' · '+b.mode.toUpperCase()+' · '+b.status;
 $('benchmark-cases').textContent=b.cases.filter(c=>c.status==='completed').length+' / '+b.cases.length;
 $('benchmark-turns').textContent=b.report.cases.reduce((v,c)=>v+c.turns,0)+' / '+b.max_turns;
 $('benchmark-requests').textContent=b.report.rows.reduce((v,r)=>v+r.attempted,0)+' / '+b.max_requests;
 $('benchmark-notice').textContent=b.report.notice;
 const table=el('table'),head=el('thead'),tr=el('tr');for(const h of ['Model','Requests','Valid JSON','Accepted events','Rejected events','Invalid / errors','Mean latency','Human mean'])tr.append(el('th',h));head.append(tr);table.append(head);
 const body=el('tbody');for(const r of b.report.rows){const row=el('tr');for(const v of [catalog[r.model]||r.model,r.attempted,r.json_validity_rate===null?'—':(r.json_validity_rate*100).toFixed(1)+'%',r.accepted_events,r.rejected_events,r.invalid_outputs+' / '+r.inference_errors,r.mean_latency_seconds===null?'—':r.mean_latency_seconds.toFixed(3)+' s',r.mean_human_rating===null?'—':r.mean_human_rating.toFixed(2)])row.append(el('td',v));body.append(row);}table.append(body);$('benchmark-table').replaceChildren(table);
 const list=$('benchmark-case-list');list.replaceChildren();for(const c of b.cases){const card=el('div','','benchmark-case');const text=el('div');text.append(el('strong',c.scenario.title+' · seed '+c.seed),el('p',c.status+' · '+c.completed_turns+'/'+c.scenario.actions.length+' turns','muted'));card.append(text);if(b.report.cases.some(r=>r.campaign_id===c.campaign_id)){const button=el('button','Open campaign','quiet');button.type='button';button.onclick=()=>{$('benchmark-results').hidden=true;openCampaign(c.campaign_id);};card.append(button);}list.append(card);}
}
$('benchmark-report').onclick=()=>{if(benchmarkData){$('benchmark-results').hidden=false;renderBenchmark(benchmarkData);$('benchmark-results').scrollIntoView({block:'start'});}};
$('benchmark-close').onclick=()=>{$('benchmark-results').hidden=true;};
$('benchmark-csv').onclick=()=>{if(!benchmarkActive)return;const a=el('a');a.href='/api/benchmarks/'+benchmarkActive+'/report.csv';a.download='dungeon-benchmark-'+benchmarkActive+'.csv';document.body.append(a);a.click();a.remove();};
$('benchmark-json').onclick=()=>{if(!benchmarkData)return;const a=el('a');const url=URL.createObjectURL(new Blob([JSON.stringify(benchmarkData,null,2)],{type:'application/json'}));a.href=url;a.download='dungeon-benchmark-'+benchmarkActive+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);};
async function initializeBenchmarks(){
 try{benchmarkCatalog=await api('/api/benchmark-suites');updateBenchmarkEstimate();const rows=await listBenchmarks();let last=null;try{last=localStorage.getItem('dungeon-benchmark');}catch(_){}const running=rows.find(b=>b.status==='running'||b.status==='pausing');if(running)openBenchmark(running.id);else if(rows.some(b=>b.id===last))openBenchmark(last);}
 catch(e){message('benchmark-status',e.message,true);}
}
function stopPoll(){if(poll!==null){clearTimeout(poll);poll=null;}}
async function openCampaign(id){
 stopPoll();resetDice();activeId=id;current=null;galleryExpanded=false;resetSceneBackdrop();syncGallery();worldPanels.clear();historyOpen=false;screen='play';$('toggle-history').textContent='History';$('toggle-history').setAttribute('aria-pressed','false');
 const token=++selectionToken;branchFocus='';$('action-kind').value='auto';$('manual-action-controls').open=false;$('send').disabled=true;
 $('review-panel').hidden=true;$('research-summary').hidden=true;setBlindUI(false);$('review-toggle').textContent='Open blind review';$('reveal-research').textContent='Show model comparison';$('review-cards').replaceChildren();message('review-status','');message('turn-status','Loading…');
 try{localStorage.setItem('dungeon-active',id);}catch(_){}
 await loadSnapshot(token);await listCampaigns();if(token===selectionToken&&screen==='play'&&current?.pending?.phase!=='awaiting_roll')window.scrollTo(0,0);
}
async function loadSnapshot(token=selectionToken){
 if(!activeId||token!==selectionToken)return;
 const id=activeId;
 try{
  const x=await api('/api/campaigns/'+id);
  if(token!==selectionToken||id!==activeId)return;
  current=x;render(x);
  if(x.pending||x.art?.busy||x.memory?.pending){
   stopPoll();poll=setTimeout(()=>loadSnapshot(token),1000);
  }else{
   stopPoll();await listCampaigns();
  }
 }catch(e){if(token===selectionToken){message('turn-status',e.message,true);$('send').disabled=false;}}
}

function bar(value,max,cls=''){const p=el('progress','',cls);p.max=max;p.value=value;p.setAttribute('aria-label',cls||'Progress');return p;}
function artRatio(frame,size){
 const w=size?.[0],h=size?.[1];
 if(Number.isFinite(w)&&Number.isFinite(h)&&w>0&&h>0){frame.style.setProperty('--art-ratio',String(w/h));}
 else frame.style.removeProperty('--art-ratio');
}
function fitArtwork(frame,img,size){
 artRatio(frame,size);
 // The decoded image is authoritative, including old archives without size metadata.
 img.onload=()=>artRatio(frame,[img.naturalWidth,img.naturalHeight]);
 if(img.complete&&img.naturalWidth>0)artRatio(frame,[img.naturalWidth,img.naturalHeight]);
}
function artwork(id,url,size){
 const img=$(id),frame=$(id+'-frame');img.hidden=!url;frame.hidden=!url;
 if(url){if(img.getAttribute('src')!==url){img.src=url;fitArtwork(frame,img,size);}}
 else{img.removeAttribute('src');artRatio(frame,null);}
}
function eventArtUrl(c,e){
 const role=e.role||'outcome';return '/api/campaigns/'+c.id+'/art/event/'+e.index+'/'+e.turn+(role==='outcome'?'':'/'+role);
}
function shotOrder(a,b){return (a.shot||(a.role==='action'?0:1))-(b.shot||(b.role==='action'?0:1));}
function eventFigure(c,e,eager=false){
 const fig=el('figure','','event-art'),img=el('img');
 fig.dataset.artUrl=eventArtUrl(c,e);img.loading=eager?'eager':'lazy';img.src=fig.dataset.artUrl;
 fitArtwork(fig,img,e.size);img.alt=e.caption||(e.role==='action'?'Your action':'GM response');
 fig.append(img,el('figcaption',e.shot?e.shot+'. '+img.alt:img.alt));return fig;
}
let storyboardKey='',storyboardSelection='',storyboardFollow=true;
function renderStoryboard(c,images){
 const gallery=$('cinematic-gallery'),strip=$('cinematic-strip'),ordered=[...images].sort(shotOrder);
 const key=ordered.length?c.id+':'+ordered[0].index+':'+ordered[0].turn:'';
 if(key!==storyboardKey){
  storyboardKey=key;storyboardSelection='';storyboardFollow=true;
 }
 gallery.hidden=!ordered.length;
 if(!ordered.length){
  artwork('cinematic-main',null);strip.replaceChildren();strip.hidden=true;$('scene-follow').hidden=true;return;
 }
 const keys=ordered.map(e=>eventArtUrl(c,e));
 const previousSelection=storyboardSelection;
 if(storyboardFollow||!keys.includes(storyboardSelection))storyboardSelection=keys.at(-1);
 function selectShot(url,scroll=false){
  if(!keys.includes(url))return;
  storyboardSelection=url;
  const index=keys.indexOf(url),shot=ordered[index];
  artwork('cinematic-main',url,shot.size);setSceneBackdrop(c,url);syncGallery();
  $('cinematic-main').alt=shot.caption||'Illustrated moment';
  const caption=shot.shot+' / '+(shot.shot_count||ordered.length)+' · '+(shot.caption||'Illustrated moment');
  if($('cinematic-main-caption').textContent!==caption)$('cinematic-main-caption').textContent=caption;
  for(const button of strip.children)button.setAttribute('aria-pressed',String(button.dataset.artUrl===url));
  $('scene-prev').disabled=index===0;$('scene-next').disabled=index===keys.length-1;
  $('scene-prev').hidden=keys.length<2;$('scene-next').hidden=keys.length<2;
  $('scene-follow').hidden=storyboardFollow||keys.length<2;
  if(scroll&&!strip.hidden){
   const active=[...strip.children].find(button=>button.dataset.artUrl===url);
   if(active){
    const bounds=strip.getBoundingClientRect(),item=active.getBoundingClientRect();
    if(item.right>bounds.right)strip.scrollLeft+=item.right-bounds.right+5;
    else if(item.left<bounds.left)strip.scrollLeft-=bounds.left-item.left+5;
   }
  }
 }
 const old=new Map([...strip.children].map(node=>[node.dataset.artUrl,node]));
 if(keys.join('|')!==[...old.keys()].join('|')){
  const wanted=new Set(keys);
  for(const [url,node] of old)if(!wanted.has(url))node.remove();
  for(const shot of ordered){
   const url=eventArtUrl(c,shot);
   const button=old.get(url)||el('button','','scene-thumbnail');
   if(!old.has(url)){
    button.type='button';button.dataset.artUrl=url;
    button.title=shot.caption||'Scene '+shot.shot;button.setAttribute('aria-label','Scene '+shot.shot+': '+button.title);
    const image=el('img');image.src=url;image.alt='';image.loading='eager';
    const number=el('span',String(shot.shot),'shot-number');
    button.append(image,number);
   }
   strip.append(button);
  }
 }
 for(const button of strip.children){
  button.onclick=()=>{storyboardFollow=false;selectShot(button.dataset.artUrl,true);};
 }
 strip.hidden=ordered.length<2;
 function step(offset){
  const next=keys.indexOf(storyboardSelection)+offset;
  if(next<0||next>=keys.length)return;
  storyboardFollow=false;selectShot(keys[next],true);
 }
 $('scene-prev').onclick=()=>step(-1);$('scene-next').onclick=()=>step(1);
 $('scene-follow').onclick=()=>{storyboardFollow=true;selectShot(keys.at(-1),true);};
 selectShot(storyboardSelection,previousSelection!==storyboardSelection);
}

const stats=[['wits','✧','Wits','investigate'],['presence','♧','Presence','talk'],['agility','➶','Agility','travel'],['might','⚔','Might','challenge']];
function formatDuration(seconds){
 if(!Number.isFinite(seconds)||seconds<0)return '—';
 const sec=Math.floor(seconds),m=Math.floor(sec/60),h=Math.floor(m/60);
 return h?h+'h '+m%60+'m '+sec%60+'s':m?m+'m '+sec%60+'s':sec+'s';
}
function renderArtMonitor(art){
 const job=art?.pending;
 $('art-monitor').hidden=!job;
 if(!job)return;
 const t=job.telemetry;
 const phaseNames={checking:'Checking image service',refining:'Preparing image prompts',compiling:'Compiling model for this device',preparing:'Preparing image request',denoising:'Denoising / generating image',finalizing:'Decoding and saving final image',completed:'Image generated',failed:'Image generation failed'};
 $('art-monitor-title').textContent=job.current_label||'Preparing illustrations';
 $('art-monitor-phase').textContent=(job.stop?'Stopping after current image · ':'')+(phaseNames[t?.phase]||phaseNames[job.phase]||'Waiting for generation telemetry');
 $('art-device').textContent=t?.device||(job.backend==='intel'?'OpenVINO':'WebUI');
 const steps=Number.isInteger(t?.steps)&&t.steps>0?t.steps:job.step_total;
 const step=Number.isInteger(t?.step)&&Number.isInteger(steps)&&t.step>=0&&t.step<=steps?t.step:null;
 const pct=step!==null?Math.round(step*100/steps):null;
 $('art-step-label').textContent=step!==null?'Step '+step+'/'+steps:steps?steps+' steps scheduled':'Denoising steps';
 $('art-percent').textContent=pct===null?'—':pct+'%';
 if(pct===null)$('art-step-progress').removeAttribute('value');else $('art-step-progress').value=pct;
 $('art-elapsed').textContent=formatDuration(job.image_elapsed_seconds??job.elapsed_seconds);
 $('art-eta').textContent=Number.isFinite(t?.eta_seconds)&&t.eta_seconds>=0&&t.phase==='denoising'?'~'+formatDuration(t.eta_seconds):'—';
 const gpu=Number.isFinite(t?.gpu_percent)&&t.gpu_percent>=0&&t.gpu_percent<=100?t.gpu_percent:null;
 $('art-gpu').textContent=gpu===null?'Unavailable':Math.round(gpu)+'%';
 $('art-gpu-meter').hidden=gpu===null;if(gpu!==null)$('art-gpu-meter').value=gpu;
 const ram=Number.isFinite(t?.ram_percent)&&t.ram_percent>=0&&t.ram_percent<=100?t.ram_percent:null;
 $('art-ram').textContent=ram===null?'Unavailable':(Number.isFinite(t.ram_used_gib)&&Number.isFinite(t.ram_total_gib)?t.ram_used_gib.toFixed(1)+' / '+t.ram_total_gib.toFixed(1)+' GiB':ram+'%');
 $('art-ram-meter').hidden=ram===null;if(ram!==null)$('art-ram-meter').value=ram;
 $('art-monitor-note').textContent=t?(job.backend==='intel'?'GPU = image process’s busiest engine. ETA covers remaining denoising steps only.':'Step progress is reported by the WebUI service. GPU and RAM are not reported by that API.'):
  'Waiting for step data. Restart the old Intel companion if needed.';
 const queue=$('art-queue');queue.replaceChildren();
 if(job.current_label){const item=el('li','','queue-current');item.append(el('span',job.current_label),el('small','Running'));queue.append(item);}
 for(const label of job.remaining||[]){const item=el('li');item.append(el('span',label),el('small','Waiting'));queue.append(item);}
 for(const label of art.queued||[]){const item=el('li');item.append(el('span',label),el('small','Next batch'));queue.append(item);}
 if(!queue.children.length)queue.append(el('li','No waiting images.'));
 $('art-queue-count').textContent=((job.remaining||[]).length+(art.queued||[]).length)+' waiting · '+job.completed+'/'+job.total+' completed';
}
function renderHero(c,art,pending){
 const s=c.branches[c.models[0]].state,hero=s.character||c.character||defaultCharacter, attributes=hero.attributes||{wits:2,presence:1,agility:1,might:2};
 const fighter=isFighter(c.rules);
 if(actionRules!==c.rules){fillOptions('action-kind',fighter?fighterActions:legacyActions);$('action-kind').value='auto';actionRules=c.rules;}
 $('fighter-vitals').hidden=!fighter;$('fighter-sheet').hidden=!fighter;$('fighter-quick-actions').hidden=!fighter;
 if(fighter){
  const vitals=$('fighter-vitals');vitals.replaceChildren();
  const hp=el('div','','fighter-stat fighter-hp');hp.append(symbol('♥'),el('span','HP'),el('strong',s.hp+' / '+s.max_hp));
  const health=bar(s.hp,s.max_hp,'health');health.classList.add('fighter-hp-meter');health.setAttribute('aria-label','Hit points');hp.append(health);vitals.append(hp);
  for(const [icon,label,value,short] of [['⛨','AC',s.ac,'Armor class'],['ϟ','Initiative',signed(hero.attributes.DEX),'Initiative'],['✦','Proficiency',signed(hero.proficiency),'Proficiency bonus']]){
   const tile=el('div','','fighter-stat fighter-mini-stat');tile.title=short;tile.append(symbol(icon),el('span',label),el('strong',value));vitals.append(tile);
  }
  const gear=el('div','','fighter-resource fighter-gear');gear.append(symbol('⚔'),el('strong',fighterWeapons[s.weapon]?.name||s.weapon),el('span',fighterWeapons[s.weapon]?.mastery||''));gear.title='Equipped weapon · Defense fighting style';vitals.append(gear);
  const resources=el('div','','fighter-resource fighter-resources');
  for(const [icon,label,value,max] of [['✧','Second Wind',s.second_wind,2],['⬡','Hit Die',s.hit_dice,1]]){
   const group=el('div','','fighter-resource-group');group.title=label+' '+value+' / '+max;group.append(symbol(icon),el('span',label),el('strong',value+' / '+max));resources.append(group);
  }
  vitals.append(resources);
  const features=$('fighter-features');features.replaceChildren(el('p','Saving throws: '+hero.saving_throws.join(', ')),el('p','Skills: '+hero.skills.join(', ')),el('p','Defense · '+hero.feats.join(' · ')),el('p','Masteries: '+hero.weapon_masteries.map(w=>fighterWeapons[w]?.name||w).join(', ')));
 }

 $('hero-name').textContent=c.character?hero.name:'Adventurer (legacy rules)';
 $('hero-class').textContent=fighter?'Level '+(hero.level||1)+' Fighter · Human Soldier':archetypes[hero.archetype]?.label||'Investigator';
 $('hero-appearance').textContent=c.character?hero.appearance:'';
 $('hero-attributes').replaceChildren();
 if(fighter){
  for(const [key,label,icon] of [['STR','Strength','⚔'],['DEX','Dexterity','➹'],['CON','Constitution','♥'],['INT','Intelligence','▤'],['WIS','Wisdom','◉'],['CHA','Charisma','✧']]){
   const tile=el('div','','attribute fighter-ability');tile.title=label+' '+hero.scores[key]+' ('+signed(attributes[key])+')';
   tile.setAttribute('aria-label',tile.title);tile.append(symbol(icon),el('div',key,'attribute-label'),el('strong',signed(attributes[key]),'ability-modifier'),el('span',hero.scores[key],'ability-score'));$('hero-attributes').append(tile);
  }
 }else for(const [key,glyph,label,action] of stats){
  const v=attributes[key], tile=el('div','','attribute'), head=el('div','','attribute-head');
  head.append(el('span',glyph,'stat-icon'),el('strong','+'+v));tile.append(head,el('div',label,'attribute-label'),bar(v,3,'attribute-meter'));$('hero-attributes').append(tile);
  const option=[...$('action-kind').options].find(o=>o.value===action);if(option)option.textContent=action[0].toUpperCase()+action.slice(1)+' · +'+v;
 }
 if(!fighter){
 const combatRules=['lantern-rules-v3','lantern-rules-v4'].includes(c.rules),advanced=c.rules==='lantern-rules-v4';
 for(const option of $('action-kind').options){if(['fight','guard','flee','heal'].includes(option.value))option.hidden=option.disabled=!combatRules;else if(['buy','sell','equip','routine'].includes(option.value))option.hidden=option.disabled=!advanced;else if(option.value==='auto')option.hidden=option.disabled=!(advanced&&c.mode==='live'&&c.models.length===1);}
 if($('action-kind').selectedOptions[0]?.disabled){$('action-kind').value='investigate';$('manual-action-controls').open=true;}
 }
 fighterFields();
 const cfg=c.illustrations||{};const mode=cfg.mode||(cfg.auto_events?'balanced':'performance');
 $('active-art-mode').value=mode;$('active-art-mode').disabled=!!pending||!!art?.busy||c.mode!=='live';
 const settingsKey=c.id+JSON.stringify(cfg);
 if(imageSettingsKey!==settingsKey){
  imageSettingsKey=settingsKey;$('active-art-backend').value=cfg.backend||'webui';qualityOptions($('active-art-quality'),cfg.backend||'webui',cfg.quality);
  $('active-art-turn-images').value=cfg.turn_images||'scene';$('active-art-scope').value=cfg.scope||'all';$('active-art-background').checked=!!cfg.background;$('active-art-reuse').checked=!!cfg.reuse;
 }
 $('save-art-settings').disabled=!!art?.busy||c.mode!=='live';
 updateTrade();
 const local=art?.source==='local-generated'&&art.manifest;
 const base='/api/campaigns/'+c.id+'/art/';
 const sceneModel=c.models.length===1?c.models[0]:branchFocus;
 const branchArt=sceneModel?(art?.events||[]).filter(e=>e.model===sceneModel):[];
 const latest=branchArt.length?Math.max(...branchArt.map(e=>e.turn)):0;
 const latestImages=branchArt.filter(e=>e.turn===latest);
 const shots=latestImages.filter(e=>Number.isInteger(e.shot)).sort(shotOrder);
 const actionArt=latestImages.find(e=>e.role==='action');
 const currentScene=latestImages.find(e=>!e.shot&&e.role!=='action');
 artwork('action-art',!shots.length&&actionArt?eventArtUrl(c,actionArt):null,actionArt?.size);
 artwork('scene-art',shots.length?null:currentScene?eventArtUrl(c,currentScene):!latest&&local?base+'world?generation='+art.manifest.generation:null,currentScene?.size||art?.manifest?.world_size);
 $('scene-art-label').textContent=currentScene?'GM response':'World';
 renderStoryboard(c,shots);
 if(!shots.length){
  const worldUrl=local?base+'world?generation='+art.manifest.generation:null;
  setSceneBackdrop(c,currentScene?eventArtUrl(c,currentScene):actionArt?eventArtUrl(c,actionArt):worldUrl);
  syncGallery();
 }
 artwork('portrait-art',local?base+'portrait?generation='+art.manifest.generation:null,art?.manifest?.portrait_size);
 const legacyGallery=$('scene-art-frame').parentElement;
 legacyGallery.hidden=$('scene-art-frame').hidden&&$('action-art-frame').hidden;
 $('scene-art-frame').closest('.scene-visual').classList.toggle('no-art',legacyGallery.hidden&&!shots.length);
 $('portrait-art-frame').closest('.hero-panel').classList.toggle('no-art',!local);
 $('art-caption').textContent=local?'Generated locally · '+(art.manifest.provider==='local-openvino'?'OpenVINO':'WebUI')+(art.manifest.generation_seconds?' · '+(art.manifest.generation_seconds.world+art.manifest.generation_seconds.portrait).toFixed(1)+' s':''):art?.pending?'Creating artwork…':mode==='performance'?'Automatic art off':'No artwork yet';
 if(latest)$('art-caption').textContent='Turn '+latest+' · '+(shots.at(-1)||currentScene||actionArt).location+(latest<c.turn?' · previous scene':shots.length?'':!currentScene?' · response image pending':'');
 const activeRow=sceneModel?c.branches[sceneModel].history.at(-1):null;
 if(Array.isArray(activeRow?.image_plan)){
  const count=activeRow.image_plan.length,ready=branchArt.filter(e=>e.turn===c.turn&&e.shot).length;
  const planned=activeRow.image_plan_source==='fallback'?'Fallback':'GM plan';
  const label=planned+': '+count+' image'+(count===1?'':'s')+(count?' · '+ready+'/'+count+' ready':'');
  if(latest<c.turn&&latest)$('art-caption').textContent=label+' · showing turn '+latest;
  else if(latest===0&&local&&c.turn>0)$('art-caption').textContent=label+' · showing opening scene';
  else $('art-caption').textContent=label;
 }
 $('generate-art').disabled=!!pending||!!art?.busy||isArtSending||isSending||c.mode!=='live';
 $('stop-art').hidden=!art?.pending;$('stop-art').disabled=!!art?.pending?.stop;
 $('art-job-progress').hidden=!art?.pending;
 if(art?.pending){
  const job=art.pending;const phases={checking:'Checking local image API',refining:'Preparing visual prompts with local LLM',world:'Generating world illustration',portrait:'Generating character portrait',event:'Illustrating branch event'};
  $('art-job-progress').max=job.total;$('art-job-progress').value=job.completed;
  message('art-status',(job.stop?'Stopping after the current request':phases[job.phase]||'Generating artwork')+' · '+job.completed+'/'+job.total+' images…');
 }else message('art-status',art?.error||'',!!art?.error);
 renderArtMonitor(art);
 if(art?.error&&!imageReady)$('image-setup').open=true;
}
function worldJournal(s){
 const journal=el('div','','world-journal');
 function section(label,open){const d=el('details','','journal-section');d.open=open;d.append(el('summary',label));journal.append(d);return d;}
 const q=section('Quests · '+(s.quests||[]).length,true);
 for(const quest of s.quests||[]){
  const tile=el('div','','journal-card'),header=el('div','','journal-heading');header.append(el('strong',quest.title),el('span',quest.status==='completed'?'Complete':quest.progress+'/'+quest.target,'quest-pill'));tile.append(header,el('p',quest.objective),bar(quest.progress,quest.target,'quest-meter'));for(const e of quest.evidence||[])tile.append(el('div','✓ '+e,'journal-note'));q.append(tile);
 }if(!(s.quests||[]).length)q.append(el('p','No quests yet.','muted'));
 const n=section('Characters · '+(s.npcs||[]).length,true);
 for(const npc of s.npcs||[]){
  const tile=el('div','','npc-card'),avatar=el('div',npc.name.slice(0,1).toUpperCase(),'npc-avatar'),body=el('div','','npc-body');body.append(el('strong',npc.name),el('p',npc.description),el('div',npc.location+' · Trust '+npc.trust+'/3','journal-note'),bar(npc.trust,3,'trust-meter'));if(npc.goal){body.append(el('div',npc.personality+' · '+npc.mood,'journal-note'),el('p','Goal: '+npc.goal,'journal-note'),el('p',npc.activity,'journal-note'),bar(npc.goal_progress,3,'quest-meter'));}for(const note of npc.notes||[])body.append(el('div',note,'journal-note'));tile.append(avatar,body);n.append(tile);
 }if(!(s.npcs||[]).length)n.append(el('p','No characters encountered.','muted'));
 const w=section('World journal · '+(s.places||[]).length+' places',false);
 const places=el('div','','place-chips');for(const place of s.places||[])places.append(el('span',place,'place-chip'));w.append(places);for(const fact of s.world_facts||[])w.append(el('div',fact,'journal-note'));
 return journal;
}
$('stop-art').onclick=async()=>{
 if(!current?.art?.pending)return;
 try{$('stop-art').disabled=true;await api('/api/campaigns/'+activeId+'/art/stop','POST',{});await loadSnapshot();}
 catch(e){message('art-status',e.message,true);$('stop-art').disabled=false;}
};
async function illustrateEvent(model,turn){
 if(!current||current.pending||current.art?.busy||isArtSending)return;
 const token=selectionToken,id=activeId;isArtSending=true;render(current);message('art-status','Requesting event illustration…');
 try{await api('/api/campaigns/'+id+'/art/event','POST',{model,turn});}
 catch(e){if(token===selectionToken){isArtSending=false;render(current);message('art-status',e.message,true);}return;}
 finally{isArtSending=false;}
 if(token===selectionToken)await loadSnapshot(token);
}
$('generate-art').onclick=async()=>{
 if(!current||current.pending||current.art?.busy||isArtSending||isSending||diceIsRolling||diceCancelling)return;
 const token=selectionToken,id=activeId;isArtSending=true;$('generate-art').disabled=true;$('send').disabled=true;message('art-status','Requesting local image generation…');
 try{await api('/api/campaigns/'+id+'/art','POST',{});}
 catch(e){if(token===selectionToken){message('art-status',e.message,true);$('send').disabled=false;$('generate-art').disabled=false;}return;}
 finally{isArtSending=false;}
 if(token===selectionToken)await loadSnapshot(token);
};


function updateTrade(){
 fighterFields();
 const kind=$('action-kind').value,trade=['buy','sell','equip'].includes(kind);$('trade-fields').hidden=!trade;
 const item=equipment[$('trade-item').value];$('trade-info').textContent=item?item.rarity+' · '+item.slot+' · '+item.price+' coins'+(item.power?' · power +'+item.power:''):'';
}
$('action-kind').addEventListener('change',()=>{updateTrade();if(['buy','sell','equip'].includes($('action-kind').value)&&!$('action-text').value)$('action-text').value=$('action-kind').value+' '+(equipment[$('trade-item').value]?.name||'item');});
$('trade-item').onchange=()=>{updateTrade();if(['buy','sell','equip'].includes($('action-kind').value))$('action-text').value=$('action-kind').value+' '+(equipment[$('trade-item').value]?.name||'item');};
$('branch-focus').onchange=()=>{branchFocus=$('branch-focus').value;if(current)render(current);};
$('active-art-mode').onchange=async()=>{
 if(!current)return;const id=activeId;
 try{await api('/api/campaigns/'+id+'/art/settings','POST',{...current.campaign.illustrations,mode:$('active-art-mode').value});await loadSnapshot();}
 catch(e){message('art-status',e.message,true);}
};
$('active-art-backend').onchange=()=>qualityOptions($('active-art-quality'),$('active-art-backend').value);
$('save-art-settings').onclick=async()=>{
 if(!current)return;
 try{await api('/api/campaigns/'+activeId+'/art/settings','POST',{...current.campaign.illustrations,mode:$('active-art-mode').value,backend:$('active-art-backend').value,quality:$('active-art-quality').value,scope:$('active-art-scope').value,background:$('active-art-background').checked,reuse:$('active-art-reuse').checked,turn_images:$('active-art-turn-images').value});imageSettingsKey=null;await loadSnapshot();}
 catch(e){message('art-status',e.message,true);}
};
function advancedPanel(s){
 const panel=el('section','','advanced-panel');const heading=el('div','','section-top');heading.append(el('h3','World & equipment'),el('span','◈ '+s.coins+' coins','coin-pill'));panel.append(heading);
 const clock=['Dawn','Daylight','Dusk','Night'][Math.floor(s.clock/3)%4];
 panel.append(el('div',clock+' · Day '+(1+Math.floor(s.clock/12))+' · Reputation '+s.reputation+' · Check target '+(s.difficulty==='fixed'?11:Math.max(9,Math.min(14,11+Math.min(3,s.level-1)-(s.hp*3<=s.max_hp?1:0)))),'journal-note'));
 const gear=el('div','','gear-grid');
 for(const id of s.gear){const item=equipment[id];if(!item)continue;const equipped=Object.values(s.equipped).includes(id);const tile=el('div','','gear-item '+item.rarity.toLowerCase());tile.append(el('strong',item.name),el('div',item.rarity+' · '+item.slot+(item.power?' +'+item.power:''),'journal-note'),el('span',equipped?'Equipped':'Owned','quest-pill'));gear.append(tile);}
 panel.append(gear);const merchant=s.merchants.find(m=>m.location===s.location);panel.append(el('p',merchant?'Supply exchange: '+merchant.name:'No merchant at this location.','journal-note'));
 const map=el('details','','journal-section map-panel');map.open=true;map.append(el('summary','Discovered map · '+s.places.length+' places'));
 const routes=el('div','','route-map'),details=el('div','','route-details');
 function select(place){for(const b of routes.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.textContent===place));details.replaceChildren(el('strong',place),el('p',s.npcs.filter(n=>n.location===place).map(n=>n.name).join(' · ')||'No known NPCs','journal-note'));for(const route of s.routes.filter(r=>r.from===place||r.to===place).slice(-5))details.append(el('p',route.from+' → '+route.to+' · Turn '+route.turn,'journal-note'));}
 for(const place of s.places){const b=el('button',place,'map-node'+(place===s.location?' current-place':''));b.type='button';b.onclick=()=>select(place);routes.append(b);}
 map.append(routes,details);select(s.location);panel.append(map);
 const journal=el('details','','journal-section');journal.append(el('summary','World consequences · '+s.journal.length));for(const row of s.journal.slice(-12).reverse())journal.append(el('p','T'+row.turn+' · '+(row.target?row.target+': ':'')+row.detail,'journal-note'));panel.append(journal);
 return panel;
}
function renderMemory(snapshot){
 const c=snapshot.campaign,m=snapshot.memory||{},pending=m.pending;
 $('memory-check').disabled=c.mode!=='live'||c.rules!=='lantern-rules-v4'||!c.turn||!!snapshot.art?.busy||!!snapshot.pending||!!pending;
 message('memory-status',pending?'Memory checks · '+pending.completed+'/'+pending.total+' models…':m.results?.length?'Archived exact-match checks · '+m.results.filter(r=>r.exact_match===true).length+'/'+m.results.filter(r=>r.status==='ok').length+' correct':'');
 const box=$('memory-results');box.replaceChildren();if(!m.results?.length)return;
 const table=el('table'),head=el('thead'),tr=el('tr');for(const h of ['Model','Turn','Question','Expected','Answer','Result'])tr.append(el('th',h));head.append(tr);table.append(head);const body=el('tbody');
 for(const r of m.results.slice(-36).reverse()){const row=el('tr');for(const v of [catalog[r.model]||r.model,r.turn,r.question,r.expected,r.answer||'—',r.status==='error'?'Error':r.exact_match?'Exact match':'Different'])row.append(el('td',v));body.append(row);}table.append(body);box.append(table);
}
$('memory-check').onclick=async()=>{if(!current)return;try{$('memory-check').disabled=true;await api('/api/campaigns/'+activeId+'/memory','POST',{});await loadSnapshot();}catch(e){message('memory-status',e.message,true);$('memory-check').disabled=false;}};

function updateDiceSound(){
 const button=$('dice-sound');button.textContent=diceMuted?'Sound off':'Sound on';button.setAttribute('aria-pressed',String(!diceMuted));button.setAttribute('aria-label',diceMuted?'Enable dice sound':'Mute dice sound');
}
function unlockDiceAudio(){
 if(diceMuted)return;
 try{const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)return;if(!diceAudio)diceAudio=new Audio();if(diceAudio.state==='suspended')diceAudio.resume().catch(()=>{});}catch(_){}
}
$('dice-sound').onclick=()=>{diceMuted=!diceMuted;try{localStorage.setItem('dungeon-dice-muted',String(diceMuted));}catch(_){}updateDiceSound();if(!diceMuted)unlockDiceAudio();};
updateDiceSound();
function playDiceSound(){
 if(diceMuted||!diceAudio||diceAudio.state!=='running')return;
 try{
  const audio=diceAudio,now=audio.currentTime;
  // Three light polyhedral impacts, followed by a low wooden settling tap.
  // Filtered noise, not music; each envelope lasts under 100ms.
  const taps=[{at:0.02,vol:.09,frequency:2300},{at:.13,vol:.075,frequency:1800},{at:.27,vol:.065,frequency:2700},{at:.43,vol:.11,frequency:1050},{at:.64,vol:.07,frequency:850}];
  for(const tap of taps){
   const duration=.085,n=Math.ceil(audio.sampleRate*duration),buffer=audio.createBuffer(1,n,audio.sampleRate),samples=buffer.getChannelData(0);
   for(let j=0;j<n;j++)samples[j]=(Math.random()*2-1)*Math.exp(-j/n*7);
   const source=audio.createBufferSource(),filter=audio.createBiquadFilter(),gain=audio.createGain();source.buffer=buffer;filter.type='bandpass';filter.frequency.value=tap.frequency;filter.Q.value=1.1;gain.gain.value=tap.vol;
   source.connect(filter);filter.connect(gain);gain.connect(audio.destination);source.start(now+tap.at);source.onended=()=>{source.disconnect();filter.disconnect();gain.disconnect();};
  }
 }catch(_){} // Audio is optional; the committed result always remains visible.
}
function resetDice(){
 diceKey=null;diceIsRolling=false;diceCancelling=false;$('dice-result').hidden=true;$('dice-poly').classList.remove('rolling','landed');$('dice-announce').textContent='';$('dice-roll').disabled=true;$('cancel-roll').hidden=true;
}
function renderDice(c,pending){
 if(diceIsRolling||diceCancelling)return; // Polls must never interrupt a clicked animation.
 const panel=$('dice-result'),die=$('dice-poly'),button=$('dice-roll');
 const awaiting=pending?.phase==='awaiting_roll';
 const waitingLabel=awaiting?(pending.roll_label||'Your action is waiting for the dice.')+(pending.prediction==='ready'?' · GM ready':pending.prediction==='preparing'?' · GM preparing…':''):'';
 const activeRoll=Number.isInteger(pending?.roll);
 const model=c.models.length===1?c.models[0]:branchFocus;
 const row=model?c.branches[model]?.history.at(-1):c.models.map(m=>c.branches[m].history.at(-1)).find(r=>Number.isInteger(r?.mechanics?.roll));
 const m=row?.mechanics;
 const key=awaiting?'wait:'+pending.roll_id:activeRoll?'rolling-result:'+pending.roll_id:pending?'pending:'+pending.turn:row?c.id+':'+(model||'shared')+':'+row.turn:null;
 if(diceKey===key){if(awaiting)$('dice-math').textContent=waitingLabel;return;}
 diceKey=key;die.classList.remove('rolling','landed');panel.classList.remove('success','failed','awaiting');button.disabled=true;$('cancel-roll').hidden=true;
 $('dice-announce').textContent='';
 if(awaiting){
  panel.hidden=false;panel.classList.add('awaiting');button.disabled=false;
  $('cancel-roll').hidden=false;$('cancel-roll').disabled=false;
  $('dice-turn').textContent='Turn '+pending.turn;$('dice-face').textContent='D20';$('dice-outcome').textContent='Click to roll';$('dice-math').textContent=waitingLabel;$('dice-announce').textContent='Roll D20 to continue.';
  if(screen==='play'){button.focus({preventScroll:true});panel.scrollIntoView({block:'nearest',behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});}
  return;
 }
 if(activeRoll){
  panel.hidden=false;die.classList.add('landed');$('dice-turn').textContent='Turn '+pending.turn;
  $('dice-face').textContent=String(pending.roll);$('dice-outcome').textContent='Rolled '+pending.roll;$('dice-math').textContent='Game Master is responding…';$('dice-announce').textContent='D20 rolled '+pending.roll+'.';
  return;
 }
 // Do not display a prior roll as if it belongs to a newly submitted action.
 panel.hidden=!!pending||!Number.isInteger(m?.roll)||m.roll<1||m.roll>20;
 if(panel.hidden)return;
 const modifier=Number.isInteger(m.modifier)?m.modifier:0;
 const selected=m.selected_roll??m.roll,total=m.total??selected+modifier,expression=(m.rolls?.length>1?m.rolls.join(' / ')+' → ':'')+selected+(modifier<0?' − '+Math.abs(modifier):' + '+modifier)+' = '+total+(Number.isInteger(m.target)?' · '+(['attack','shoot'].includes(m.kind)?'AC ':'DC ')+m.target:'');
 const shared=c.models.length>1&&!model;
 const result=shared?'Shared roll':m.kind==='initiative'?'Initiative':m.kind==='attack'?(m.success?'Hit':'Miss'):m.success?'Success':'Failed';
 $('dice-turn').textContent='Turn '+row.turn;
 panel.classList.toggle('success',!shared&&!!m.success);panel.classList.toggle('failed',!shared&&!m.success);
 die.classList.add('landed');$('dice-face').textContent=String(selected);$('dice-outcome').textContent=result;$('dice-math').textContent=shared?'See each Game Master for the outcome.':expression;$('dice-announce').textContent='D20 rolled '+m.roll+'. '+(shared?'':expression+'. '+result+'.');
}
$('dice-roll').onclick=async()=>{
 const p=current?.pending;if(!p||p.phase!=='awaiting_roll'||diceIsRolling||diceCancelling)return;
 const id=activeId,token=selectionToken;diceIsRolling=true;stopPoll();
 const panel=$('dice-result'),die=$('dice-poly'),button=$('dice-roll');
 button.disabled=true;$('cancel-roll').hidden=true;panel.classList.remove('awaiting');
 $('dice-face').textContent='';$('dice-outcome').textContent='Rolling…';$('dice-math').textContent='';$('dice-announce').textContent='Rolling D20.';
 unlockDiceAudio();
 const animate=!window.matchMedia('(prefers-reduced-motion: reduce)').matches;
 if(animate){void die.offsetWidth;die.classList.add('rolling');}
 if(diceAudio?.state==='running')playDiceSound();else if(!diceMuted&&diceAudio)diceAudio.resume().then(()=>{if(token===selectionToken&&diceIsRolling)playDiceSound();}).catch(()=>{});
 const minimum=new Promise(resolve=>setTimeout(resolve,animate?840:0));
 let problem=null;
 try{await Promise.all([api('/api/campaigns/'+id+'/roll','POST',{turn:p.turn,roll_id:p.roll_id}),minimum]);}
 catch(e){problem=e.message;await minimum;}
 if(token!==selectionToken)return;
 diceIsRolling=false;diceKey=null;await loadSnapshot(token);
 if(problem&&token===selectionToken&&current?.pending?.phase==='awaiting_roll')$('dice-math').textContent=problem;
};
$('cancel-roll').onclick=async()=>{
 const p=current?.pending;if(!p||p.phase!=='awaiting_roll'||diceIsRolling||diceCancelling)return;
 const id=activeId,token=selectionToken;diceCancelling=true;stopPoll();$('dice-roll').disabled=true;$('cancel-roll').disabled=true;
 let problem=null;
 try{await api('/api/campaigns/'+id+'/cancel-roll','POST',{turn:p.turn,roll_id:p.roll_id});if(token===selectionToken)$('action-text').value=p.action_text||'';}
 catch(e){problem=e.message;}
 if(token!==selectionToken)return;
 diceCancelling=false;diceKey=null;await loadSnapshot(token);
 if(problem&&token===selectionToken)message('turn-status',problem,true);
};



function submitTactical(kind,text,extra={}){
 if(!current||$('send').disabled||isSending)return;
 tacticalAction={kind,text,...extra};$('action-text').value=text;
 $('action-form').requestSubmit();
}
function renderExpedition(c,locked){
 const panel=$('expedition-panel'),enabled=c.rules===EXPEDITION;
 panel.hidden=!enabled;$('active').classList.toggle('expedition-mode',enabled);
 if(!enabled)return;
 if(tacticalCampaign!==c.id){tacticalCampaign=c.id;tacticalTarget=null;expeditionCouncilOpen=false;}
 const branch=c.branches[c.models[0]],s=branch.state,ex=s.expedition,b=ex.battle;
 // Only rebuild when the actual state changes or the input lock changes.
 const key=[c.id,c.turn,locked,tacticalTarget,branch.history.at(-1)?.status].join('|');
 if(panel.dataset.key===key)return;panel.dataset.key=key;panel.replaceChildren();
 const heading=el('div','','expedition-heading');
 heading.append(el('div',b?'Tactical encounter':'Expedition party','expedition-eyebrow'),el('strong',b?'Round '+b.round:'Level '+ex.level));
 panel.append(heading);
 const party=el('div','','exp-party');
 const roster=[{id:'hero',name:s.character.name,role:'Fighter',hp:s.hp,max_hp:s.max_hp},...ex.party];
 for(const person of roster){
  const card=el('div','','exp-party-card'+(person.hp===0?' down':''));
  const crest=el('span',person.id==='hero'?'⚔':person.id==='mara'?'⛨':'➶','exp-crest');
  const body=el('div','','exp-party-info');body.append(el('strong',person.name),el('small',person.role),bar(person.hp,person.max_hp,'health'));
  card.append(crest,body,el('span',person.hp+'/'+person.max_hp,'exp-hp'));party.append(card);
 }
 panel.append(party);
 const progress=el('div','','exp-progression');progress.append(el('span','✦ '+ex.xp+' XP'),bar(ex.level===5?100:ex.xp%100,100,'exp-xp'),el('span','◈ '+ex.coins+' coin'),el('span',ex.victories+' victories'));panel.append(progress);
 if(b){
  const resources=el('div','','exp-resources');
  for(const [icon,label,n,max] of [['➜','Movement',b.movement,3],['⚔','Action',b.action,1],['✧','Bonus',b.bonus,1]]){
   const meter=el('div','','exp-resource');meter.append(el('span',icon+' '+label),el('strong','●'.repeat(n)+'○'.repeat(max-n)));resources.append(meter);
  }panel.append(resources);
  const p=b.units[0],distance=(a,t)=>Math.abs(a.x-t.x)+Math.abs(a.y-t.y),live=b.units.filter(u=>u.hp>0&&u.side==='enemy');
  let chosen=live.find(u=>u.id===tacticalTarget)||live.slice().sort((a,t)=>distance(p,a)-distance(p,t))[0];tacticalTarget=chosen?.id||null;
  const board=el('div','','exp-board');board.setAttribute('aria-label','Tactical battlefield, eight columns and five rows');
  for(let y=0;y<b.height;y++)for(let x=0;x<b.width;x++){
   const u=b.units.find(u=>u.x===x&&u.y===y&&u.hp>0),wall=b.walls.some(w=>w[0]===x&&w[1]===y);
   const adjacent=!wall&&!u&&distance(p,{x,y})===1&&b.movement>0;
   const cell=el('button','','exp-tile'+(wall?' wall':u?' unit '+u.side+(u.id===tacticalTarget?' targeted':''):adjacent?' walkable':''));
   cell.type='button';cell.dataset.x=x;cell.dataset.y=y;
   cell.disabled=locked||(!adjacent&&u?.side!=='enemy');
   if(u){cell.append(el('span',u.id==='hero'?'⚔':u.id==='mara'?'⛨':u.id==='sable'?'➶':'✦','exp-token'),el('small',u.name.split(' ')[0]),el('span',u.hp+'/'+u.max_hp,'exp-unit-hp'));cell.dataset.unit=u.id;cell.setAttribute('aria-label',u.name+', '+u.hp+' hit points'+(u.id===tacticalTarget?', selected target':''));if(u.side==='enemy'){cell.setAttribute('aria-pressed',String(u.id===tacticalTarget));cell.onclick=()=>{tacticalTarget=u.id;renderExpedition(c,locked);};}}
   else{cell.setAttribute('aria-label',(wall?'Wall':adjacent?'Move to':'Tile')+' '+(x+1)+', '+(y+1));if(adjacent){cell.append(el('span','·','exp-step'));cell.onclick=()=>submitTactical('step','Move across the battlefield.',{x,y});}}
   board.append(cell);
  }
  panel.append(board);
  const targetLine=el('div','Target: '+(chosen?chosen.name+' · '+distance(p,chosen)+' tiles · AC '+chosen.ac:'None'),'exp-target');panel.append(targetLine);
  const actions=el('div','','exp-actions');
  const add=(icon,label,kind,text,disabled,extra={})=>{const btn=el('button',icon+' '+label,kind==='end_round'?'primary':'secondary');btn.type='button';btn.dataset.tactical=kind;btn.disabled=locked||disabled;btn.onclick=()=>submitTactical(kind,text,extra);actions.append(btn);};
  const canSee=t=>{const dx=t.x-p.x,dy=t.y-p.y,n=Math.max(Math.abs(dx),Math.abs(dy))*2;for(let i=1;i<n;i++)if(b.walls.some(w=>w[0]===Math.floor(p.x+dx*i/n+.5)&&w[1]===Math.floor(p.y+dy*i/n+.5)))return false;return true;};
  add('⚔','Strike','attack','Strike '+(chosen?.name||'enemy')+'.',!b.action||!chosen||distance(p,chosen)>1,{target_id:chosen?.id,second_wind:false,advantage:'normal'});
  add('➶','Bow shot','shoot','Shoot '+(chosen?.name||'enemy')+'.',!b.action||!chosen||distance(p,chosen)>4||!canSee(chosen),{target_id:chosen?.id});
  add('⛨','Guard','dodge','Take a defensive stance.',!b.action);
  add('♥','Second Wind','second_wind','Use Second Wind.',!b.bonus||!s.second_wind);
  add('»','End round','end_round','End my round. Companions and enemies take their turns.',false);
  panel.append(actions);
  const log=el('details','','exp-log');log.append(el('summary','Combat log'));for(const line of b.log||[])log.append(el('p',line));panel.append(log);
 }else{
  const path=el('div','','exp-explore');path.append(el('span','✷  Explore, negotiate, or prepare for battle.'),el('span','Companions act autonomously in encounters.'));panel.append(path);
 }
 const council=el('details','','exp-council');council.open=expeditionCouncilOpen;council.addEventListener('toggle',()=>{if(council.isConnected)expeditionCouncilOpen=council.open;});
 const reviewed=[...branch.history].reverse().find(row=>row.council_advice?.length);
 council.append(el('summary','Six-model council'+(reviewed?' · turn '+reviewed.turn:'')));
 const reports=reviewed?.council_advice||[];
 for(const member of c.council||[]){
  const report=reports.find(r=>r.model===member.model);const item=el('div','','exp-council-row');
  item.append(el('strong',member.role),el('span',catalog[member.model]||member.model),el('small',report?report.status==='ok'?report.advice:'Adviser unavailable':member.model===reviewed?.director?'Narrated the outcome':'Ready for the next major turn'));council.append(item);
 }panel.append(council);
}

function render(snapshot){
 const {campaign:c,pending,metrics}=snapshot;const artBusy=!!snapshot.art?.busy||isArtSending;const artBlocking=!!(snapshot.art?.blocking??snapshot.art?.busy)||isArtSending;const memoryBusy=!!snapshot.memory?.pending;
 showScreen(screen);
 $('campaign-title').textContent=c.title;$('campaign-scenario').textContent=c.scenario;
 const shownModel=c.models.length===1?c.models[0]:branchFocus;
 $('scene-location').textContent=shownModel?c.branches[shownModel].state.location:(c.location||'Parallel adventures');
 $('campaign-mode').textContent=(c.rules===EXPEDITION?'Duskbound Expedition · Six-member council':c.rules===FIGHTER?'Fighter · Level 1':c.mode==='demo'?'Archived simulation':'Live Ollama')+(shownModel?' · '+(catalog[shownModel]||shownModel):' · '+c.models.length+' GMs');
 renderHero(c,snapshot.art,pending);
 renderDice(c,pending);
 $('review-toggle').disabled=!c.turn;$('export-research').disabled=!c.turn;$('reveal-research').disabled=!c.turn;
 const oldReview=$('review-turn').value;if($('review-turn').options.length!==c.turn){$('review-turn').replaceChildren();for(let t=c.turn;t>=1;t--){const o=el('option','Turn '+t);o.value=String(t);$('review-turn').append(o);}if(oldReview&&Number(oldReview)<=c.turn)$('review-turn').value=oldReview;}
 $('turn-count').textContent=c.turn;$('model-count').textContent=c.council?.length||c.models.length;$('campaign-seed').textContent=c.seed;
 const finished=c.mode!=='live'||Object.values(c.branches).every(b=>b.state.status==='ended')||c.turn>=100;
 $('send').disabled=!!pending||artBlocking||memoryBusy||isSending||diceIsRolling||diceCancelling||finished;$('action-kind').disabled=!!pending||artBlocking||memoryBusy||finished;$('action-text').disabled=!!pending||artBlocking||memoryBusy||finished;
 if(pending)message('turn-status',pending.phase==='interpreting'?'Interpreting action…':pending.phase==='awaiting_roll'?(pending.prediction==='ready'?'GM ready · roll the D20.':pending.prediction==='preparing'?'GM preparing · roll whenever you’re ready.':'Roll the D20 below to continue.'):pending.phase==='cancelled'?'Cancelling action…':'Game Master is responding…');
 else if(artBusy)message('turn-status',snapshot.art?.pending?(artBlocking?'Generating artwork · please wait':'Artwork generating · keep playing'):'Another campaign is processing.');
 else if(memoryBusy)message('turn-status','Memory checks running.');
 else if(snapshot.last_error)message('turn-status',snapshot.last_error,true);
 else if(finished)message('turn-status',c.mode!=='live'?'Archived simulation · read-only.':'Campaign ended. Export results or create another.');
 else message('turn-status',c.turn?'Turn '+c.turn+' saved.':'Describe your action.');
 renderMemory(snapshot);
 const focus=$('branch-focus');if(focus.options.length!==c.models.length+1||[...focus.options].slice(1).some((o,i)=>o.value!==c.models[i])){focus.replaceChildren();const all=el('option','All Game Masters');all.value='';focus.append(all);for(const id of c.models){const o=el('option',catalog[id]||id);o.value=id;focus.append(o);}}if(branchFocus&&!c.models.includes(branchFocus))branchFocus='';focus.value=branchFocus;focus.hidden=c.models.length===1;$('story-heading').textContent=c.models.length===1?'Story':'Parallel adventures'; 
 const fighter=isFighter(c.rules);
 if(fighter){
  const s=c.branches[c.models[0]].state;const box=$('fighter-quick-actions');box.replaceChildren();
  let actions=s.hp===0?(s.stable?[['recover','Recover','I wait until I regain consciousness.']]:[['death_save','Death save','I make a death saving throw.']]):s.encounter?[['attack','Attack','I attack with my equipped weapon.'],['dodge','Dodge','I dodge the opponent’s attacks.']]:[['initiative','Start combat','I prepare to fight the opponent.'],['short_rest','Short rest','I take a short rest.'],['long_rest','Long rest','I take a long rest.']];
  if(c.rules===EXPEDITION&&s.expedition.battle)actions=[];
  if(s.hp>0&&s.second_wind>0&&!(c.rules===EXPEDITION&&s.expedition.battle))actions.push(['second_wind','Second Wind','I use Second Wind.']);
  for(const [kind,label,action] of actions){const button=el('button',label,'secondary');button.type='button';button.dataset.kind=kind;button.disabled=$('send').disabled;button.onclick=()=>{$('action-kind').value=kind;$('action-text').value=action;fighterFields();$('action-text').focus();};box.append(button);}
  $('action-kind').disabled=$('send').disabled;
  for(const input of $('fighter-action-fields').querySelectorAll('input,select'))input.disabled=$('send').disabled;
 }
 renderExpedition(c,$('send').disabled);
 const grid=$('branches');grid.replaceChildren();grid.classList.toggle('focused',!!branchFocus||c.models.length===1);
 for(const id of c.models){
  if(branchFocus&&id!==branchFocus)continue;
  const b=c.branches[id],s=b.state,last=b.history.at(-1),card=el('article','','panel branch-card'+(c.models.length===1?' single-story':''));
  const top=el('div','','section-top'),name=el('div');name.append(el('h3',catalog[id]||id));name.title=id;
  const label=pending?(pending.completed.includes(id)?'Completed':'Working…'):s.status==='ended'?'Ended':last?(last.status==='ok'?'Ready':last.status.replaceAll('_',' ')):'Ready';
  top.append(name,el('span',label,'status-pill'+(last&&last.status!=='ok'&&!pending?' failed':'')));
  if(c.models.length>1||pending||last?.status&&last.status!=='ok')card.append(top);
  const recentArt=(snapshot.art?.events||[]).filter(e=>e.model===id&&e.role!=='action').sort((a,b)=>b.turn-a.turn)[0];
  const picture=recentArt?eventArtUrl(c,recentArt):(snapshot.art?.manifest?'/api/campaigns/'+c.id+'/art/world?generation='+snapshot.art.manifest.generation:null);
  if(picture&&c.models.length>1){
   const artFrame=el('figure','','branch-scene'),image=el('img');image.loading='lazy';image.src=picture;fitArtwork(artFrame,image,recentArt?.size||snapshot.art?.manifest?.world_size);image.alt=recentArt?'Illustrated scene, turn '+recentArt.turn:'Opening scene';
   artFrame.append(image,el('figcaption',recentArt?'Turn '+recentArt.turn+' · '+recentArt.location+(recentArt.turn<c.turn?' · previous illustration':'')+(typeof recentArt.generation_seconds==='number'?' · '+recentArt.generation_seconds.toFixed(1)+' s':''):'Opening world illustration'));card.append(artFrame);
  }
  const state=el('div','','branch-state'),nums=el('div','','state-grid');
  const worldDetails=el('details','','branch-details');worldDetails.open=worldPanels.get(id)||false;worldDetails.append(el('summary','Character, quests & world'));worldDetails.addEventListener('toggle',()=>{if(worldDetails.isConnected)worldPanels.set(id,worldDetails.open);});
  for(const [label,value] of (fighter?[]:[['HP',s.hp+' / '+s.max_hp],['Supplies',s.supplies]])){
   const n=el('div');n.append(el('span',label),el('strong',value),bar(label==='HP'?s.hp:s.supplies,label==='HP'?s.max_hp:3,label==='HP'?'health':'supplies'));nums.append(n);
  }
  const loc=el('div');loc.append(el('span','Location','location-label'),el('div',s.location,'location'));
  if(!fighter)state.append(nums);if(c.models.length>1)state.append(loc);if(!fighter||c.models.length>1)card.append(state);worldDetails.append(el('div','Inventory: '+s.inventory.join(' · '),'facts'),el('div','Clues: '+(s.clues.join(' · ')||'None yet'),'facts'));
  if(fighter){
   if(s.encounter){const foe=el('div','','fighter-enemy');foe.append(el('strong',s.encounter.name),el('span','AC '+s.encounter.ac+' · HP '+s.encounter.hp+' / '+s.encounter.max_hp+' · Round '+s.encounter.round),bar(s.encounter.hp,s.encounter.max_hp,'health'));card.append(foe);}
   if(s.hp===0){card.append(el('div',s.status==='ended'?'Character died':s.stable?'Stable · unconscious':'Death saves: '+s.death_successes+'/3 successes · '+s.death_failures+'/3 failures','encounter-alert'));}
  }
  if(s.level&&!fighter){
   const progression=el('div','','combat-panel'),header=el('div','','journal-heading');header.append(el('strong','Level '+s.level),el('span',s.xp+' XP','quest-pill'));progression.append(header,bar(s.level>=5?4:s.xp%4,4,'level-meter'));
   const stamina=el('div','','state-grid');const st=el('div');st.append(el('span','Stamina'),el('strong',s.stamina+' / '+s.max_stamina),bar(s.stamina,s.max_stamina,'stamina-meter'));const healing=el('div');healing.append(el('span','Healing draughts'),el('strong',s.healing_draughts));stamina.append(st,healing);progression.append(stamina);
   if(s.encounter){const foe=el('div','','enemy-card');foe.append(el('div','⚔ Active encounter','enemy-label'),el('strong',s.encounter.name),el('div',s.encounter.description,'journal-note'),el('div','Opponent HP '+s.encounter.hp+' / '+s.encounter.max_hp,'journal-note'),bar(s.encounter.hp,s.encounter.max_hp,'health'));progression.append(foe);}
   if(s.defeated?.length)progression.append(el('div','Encounters won: '+s.defeated.length,'journal-note'));
   if(s.encounter){const alert=el('div','','encounter-alert');alert.append(el('strong','⚔ '+s.encounter.name),el('span','HP '+s.encounter.hp+'/'+s.encounter.max_hp));card.append(alert);}
   worldDetails.append(progression);
  }
  if(s.quests||s.npcs)worldDetails.append(worldJournal(s));if(s.gear)worldDetails.append(advancedPanel(s));
  const log=el('div','','turn-log');
  if(!last){log.append(el('p',fighter?c.scenario:'Awaiting the first player action.',fighter?'narration':'muted'));}
  for(const row of (historyOpen?b.history:b.history.slice(-1))){
   const entry=el('div','','turn-entry');
   entry.append(el('p','TURN '+row.turn+(row.simulated?' · DEMO':''),'turn-meta'),el('p',row.action.text,'action-summary'),el('p',row.display_narrative||row.narrative,'narration'));
   if(Number.isInteger(row.mechanics.roll)&&(row!==last||c.models.length>1)){const result=el('p',(row.mechanics.success?'Success':'Failed')+' · d20 '+row.mechanics.roll+(Number.isInteger(row.mechanics.modifier)?' + '+row.mechanics.modifier:''),'roll-result');entry.insertBefore(result,entry.lastChild);}else if(row.action.kind==='routine'){entry.insertBefore(el('p',row.mechanics.success?'No roll needed':'Action blocked','roll-result'),entry.lastChild);}
   const turnDetails=el('details','','turn-details');turnDetails.append(el('summary','Turn details'),el('p',row.action.kind+' · '+row.mechanics.summary,'outcome'));if(row.display_narrative&&row.display_narrative!==row.narrative)turnDetails.append(el('p',row.narrative,'narration'));
   if(fighter){entry.append(el('p',row.mechanics.summary,'fighter-mechanics'));}
   if(row.accepted_event)turnDetails.append(el('p','Accepted '+row.accepted_event.kind+': '+(row.accepted_event.target?row.accepted_event.target+' — ':'')+row.accepted_event.detail,'outcome'));
   if(row.error)entry.append(el('p',row.error,'problem'));
   if(['ok','rule_violation'].includes(row.status)&&c.mode==='live'){
    const generated=(snapshot.art?.events||[]).filter(e=>e.model===id&&e.turn===row.turn);
    const latestArt=Math.max(0,...(snapshot.art?.events||[]).filter(e=>e.model===id).map(e=>e.turn));
    if(generated.length&&(c.models.length>1||row.turn!==latestArt)){const pictures=el('div','','scene-pictures');for(const e of [...generated].sort(shotOrder))pictures.append(eventFigure(c,e));entry.append(pictures);}
    const expected=Array.isArray(row.image_plan)?row.image_plan.length:(c.illustrations?.turn_images==='pair'?2:1);
    if(Array.isArray(row.image_plan)&&(c.models.length>1||row!==last))entry.append(el('p',(row.image_plan_source==='fallback'?'Fallback':'GM plan')+': '+expected+' image'+(expected===1?'':'s')+(expected?' · '+generated.length+'/'+expected+' ready':''),'image-plan-count'));
    if(generated.length<expected&&(snapshot.art?.events?.length||0)<(snapshot.art?.event_limit||600)){const button=el('button',generated.length?'Illustrate missing image':'Illustrate this turn','quiet event-art-button');button.type='button';button.disabled=!!pending||artBusy;button.onclick=()=>illustrateEvent(id,row.turn);entry.append(button);}

   }
   if(row.latency_seconds!==null)turnDetails.append(el('p',row.latency_seconds.toFixed(3)+' s · '+row.status.replaceAll('_',' '),'action-summary'));
   if(turnDetails.children.length>1)entry.append(turnDetails);
   if(row===last&&row.choices.length&&!pending&&!finished){
    const choices=el('div','','choices');
    for(const [i,choice] of row.choices.entries()){const b=el('button',row.choice_labels?.[i]||choice);b.title=choice;b.type='button';b.onclick=()=>{if(fighter){$('action-kind').value='auto';fighterFields();}$('action-text').value=choice;$('action-text').focus();message('turn-status','Ready to act.');};choices.append(b);}
    entry.append(choices);
   }
   log.append(entry);
  }
  card.append(log,worldDetails);grid.append(card);
 }
 $('diagnostic-note').textContent=c.mode==='demo'?'Scripted fixture results only. Timings do not represent LLM performance.':'Output validity and request timing, not narrative quality.';
 $('metrics').replaceChildren();
 for(const r of metrics){
  const row=el('tr');for(const v of [catalog[r.model]||r.model,r.attempted,r.valid_json,r.rule_violations,r.invalid_outputs,r.inference_errors,r.accepted_events,r.mean_latency_seconds===null?'—':r.mean_latency_seconds.toFixed(3)+' s'])row.append(el('td',v));$('metrics').append(row);
 }
}
$('action-form').onsubmit=async ev=>{
 ev.preventDefault();if(!current||current.pending||(current.art?.blocking??current.art?.busy)||isArtSending||isSending||diceIsRolling||diceCancelling)return;
 const id=activeId,token=selectionToken,explicit=tacticalAction;tacticalAction=null;
 unlockDiceAudio();
 isSending=true;$('send').disabled=true;message('turn-status','Submitting action…');
 try{
  await api('/api/campaigns/'+id+'/turn','POST',{kind:$('action-kind').value,text:$('action-text').value,expected_turn:current.campaign.turn,manual_roll:true,art_model:branchFocus||current.campaign.models[0],...(isFighter(current.campaign.rules)?fighterActionData():['buy','sell','equip'].includes($('action-kind').value)?{item_id:$('trade-item').value}:{}),...explicit});
  if(token===selectionToken){$('action-text').value='';if(isFighter(current?.campaign.rules)){$('action-kind').value='auto';$('fighter-bonus').checked=false;fighterFields();}}
 }catch(e){if(token===selectionToken){message('turn-status',e.message,true);isSending=false;$('send').disabled=false;return;}}
 finally{isSending=false;}
 if(token===selectionToken)await loadSnapshot(token);
};
$('toggle-history').onclick=()=>{historyOpen=!historyOpen;$('toggle-history').textContent=historyOpen?'Latest turn':'History';$('toggle-history').setAttribute('aria-pressed',String(historyOpen));if(current)render(current);};
$('export').onclick=async()=>{
 if(!current)return;
 const snapshot=current,id=snapshot.campaign.id;
 let evaluation=null;try{evaluation=await api('/api/campaigns/'+id+'/research');}catch(e){message('review-status','Research export unavailable: '+e.message,true);return;}
 const data={...snapshot.campaign,metrics:snapshot.metrics,art:snapshot.art?.manifest||null,event_art:snapshot.art?.events||[],human_evaluation:evaluation,memory_checks:snapshot.memory?.results||[]};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
 const a=el('a');a.href=url;a.download='dungeon-campaign-'+id+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
};
async function loadReview(){
 if(!current?.campaign.turn)return;
 const id=activeId,token=selectionToken,turn=Number($('review-turn').value);message('review-status','Loading review…');
 try{
  const x=await api('/api/campaigns/'+id+'/review?turn='+turn);if(token!==selectionToken)return;
  $('review-action').textContent='Shared action · '+x.action.kind+': '+x.action.text;
  $('review-notice').textContent=x.notice+(x.mode==='demo'?' Demo responses are scripted, not actual model outputs.':'');
  const box=$('review-cards');box.replaceChildren();
  for(const row of x.rows){
   const card=el('article','','review-card'),form=el('form');card.append(el('h3','Response '+row.code),el('p',row.outcome,'outcome'),el('p',row.narrative,'narration'));
   if(row.accepted_event)card.append(el('p','Accepted '+row.accepted_event.kind+': '+(row.accepted_event.target||'')+' '+row.accepted_event.detail,'journal-note'));
   const details=el('details','','journal-section');details.append(el('summary','Recent context & engine state'));
   for(const r of row.recent_context)details.append(el('p','Turn '+r.turn+': '+r.narrative,'journal-note'));
   for(const [label,state] of [['Before',row.prior_state],['After',row.after_state]])if(state){details.append(el('strong',label),el('p','Location: '+state.location+' | HP: '+state.hp+' | Clues: '+state.clues.join(', '),'journal-note'),el('p','NPCs: '+(state.npcs||[]).map(n=>n.name+': '+n.description).join('; '),'journal-note'),el('p','Quests: '+(state.quests||[]).map(q=>q.title+' '+q.progress+'/'+q.target).join('; '),'journal-note'));}
   card.append(details);
   if(row.rateable){
    const choices={};
    for(const [key,r] of Object.entries(x.rubric)){
     const label=el('label',r.label);label.title=r.description;const select=el('select');select.required=true;
     const empty=el('option','Select 1–5');empty.value='';select.append(empty);
     for(let v=1;v<=5;v++){const opt=el('option',v===1?'1 · Poor':v===5?'5 · Excellent':String(v));opt.value=String(v);select.append(opt);}
     select.value=row.rating?String(row.rating.scores[key]):'';choices[key]=select;label.append(select);form.append(label);
    }
    const label=el('label','Notes (optional)'),notes=el('textarea');notes.maxLength=500;notes.rows=2;notes.value=row.rating?.notes||'';label.append(notes);form.append(label);
    const save=el('button',row.rating?'Update rating':'Save rating','primary wide');save.type='submit';form.append(save);form.onsubmit=async ev=>{ev.preventDefault();save.disabled=true;try{await api('/api/campaigns/'+id+'/review','POST',{turn,code:row.code,scores:Object.fromEntries(Object.entries(choices).map(([k,v])=>[k,Number(v.value)])),notes:notes.value});save.textContent='Update rating';if(token===selectionToken){message('review-status','Rating saved for response '+row.code+'.');if(!$('research-summary').hidden)await loadResearch();}}catch(e){message('review-status',e.message,true);}finally{save.disabled=false;}};
    card.append(form);
   }else card.append(el('p','Not rateable: '+row.status.replaceAll('_',' '),'muted'));
   box.append(card);
  }
  message('review-status','');
 }catch(e){if(token===selectionToken)message('review-status',e.message,true);}
}
function setBlindUI(open){$('branches').hidden=open;document.querySelector('.branch-heading').hidden=open;document.querySelector('.metrics').hidden=open;document.querySelector('.memory-panel').hidden=open;$('action-form').hidden=open;}
$('review-toggle').onclick=()=>{const opening=$('review-panel').hidden;setBlindUI(opening);$('review-panel').hidden=!opening;$('review-toggle').textContent=opening?'Close review':'Open blind review';if(opening){$('research-summary').hidden=true;$('reveal-research').textContent='Show model comparison';loadReview();}};
$('review-load').onclick=loadReview;
async function loadResearch(){
 const id=activeId,token=selectionToken;if(!id)return;
 try{const x=await api('/api/campaigns/'+id+'/research');if(token!==selectionToken)return;
  const box=$('research-summary');box.replaceChildren(el('p',x.summary.notice,'muted'));const table=el('table'),head=el('thead'),tr=el('tr');
  for(const h of ['Model','Rated / available','Mean (1–5)','JSON valid','Event accepted','Mean latency',...Object.values(x.summary.rubric).map(r=>r.label)])tr.append(el('th',h));head.append(tr);table.append(head);
  const body=el('tbody'),pct=v=>v==null?'—':(100*v).toFixed(1)+'%',num=v=>v==null?'—':v.toFixed(2);
  for(const r of x.summary.rows){const row=el('tr');for(const v of [catalog[r.model]||r.model,r.rated_turns+'/'+r.rateable_turns,num(r.mean_human_rating),pct(r.json_validity_rate),pct(r.event_acceptance_rate),r.mean_latency_seconds==null?'—':r.mean_latency_seconds.toFixed(3)+' s',...Object.values(r.dimension_means).map(num)])row.append(el('td',v));body.append(row);}
  table.append(body);box.append(table);
 }catch(e){message('review-status',e.message,true);}
}
$('reveal-research').onclick=()=>{const opening=$('research-summary').hidden;$('research-summary').hidden=!opening;$('reveal-research').textContent=opening?'Hide model comparison':'Show model comparison';if(opening){if(!$('review-panel').hidden){$('review-panel').hidden=true;$('review-toggle').textContent='Open blind review';setBlindUI(false);}loadResearch();}};
$('export-research').onclick=()=>{if(!activeId)return;const a=el('a');a.href='/api/campaigns/'+activeId+'/research.csv';a.download='dungeon-research-'+activeId+'.csv';document.body.append(a);a.click();a.remove();};
(async()=>{refreshImageStatus();await refreshStatus(true);await initializeBenchmarks();const campaigns=await listCampaigns();let last=null;try{last=localStorage.getItem('dungeon-active');}catch(_){}if(campaigns.some(c=>c.id===last))await openCampaign(last);})();

