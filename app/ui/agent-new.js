/* New research question: a conversation with the Orchestrator (docs/design/specs/multi-provider/orchestration.md,
   docs/design/specs/research/tasks.md). Title, a research preset, and the Orchestrator's provider and model
   (default from your routing, overridable), then the research default scope in the scope editor. Nothing is created
   until "Create task"; the new task opens with its scope unapproved, so the user approves it before the first
   message. Every digest the UI later sends comes from a backend reply. */
(()=>{
const Scope=window.glossatorScope,P=window.glossatorProviders;
const $=id=>document.getElementById(id);
let host=null,step=null,loading=false,formError='',stepCount=0;
const firstLine=text=>Array.from(String(text).trim().split('\n')[0].trim()).slice(0,160).join('');
const MAX_MESSAGE=6000;
// Presets only shape the first message; the Orchestrator's own research workflow does the rest.
const CHECK='Check every reference with the citation checker before answering, cite only papers you retrieved, and say which references could not be verified.';
function challengeIdea(idea,criterion){
 return [
  'Challenge my research idea: '+idea,
  'An earlier result that would make me change or drop it: '+criterion,
  'Use this criterion to look for the strongest prior work that could change the idea. Search alternative terms and follow references and citing papers within my approved scope.',
  'For each close paper, compare its setting, method, baseline and measured outcome with my criterion. Identify the material you examined: full text, abstract only, or metadata only. Quote decisive passages from text you actually read and give a location when available. Distinguish direct from partial overlap. Leave overlap undetermined when the decisive detail is inaccessible.',
  'Explain what was already tested, which comparison is still open in the sources you checked, and one next check. Describe search and access limits. An unsuccessful search cannot establish novelty. If you could not retrieve evidence, explain that in the conversation.',
  CHECK+' Ask me whether to advance, narrow, park or stop the idea. Leave that decision to me.'
 ].join('\n\n');
}
const PRESETS={
 question:{label:'Open question',ask:'Your research question',placeholder:'What do you want to find out?',compose:q=>q},
 literature_review:{label:'Literature review',ask:'Topic of the review',placeholder:'For example: retrieval-augmented generation for question answering',missingGoal:'Enter the topic of the review.',compose:q=>'Write a literature review on: '+q+'\n\nSearch the research sources, read the most relevant papers and follow their citations. Summarise the main findings, methods, open questions and disagreements. '+CHECK},
 related_work:{label:'Related work',ask:'Your topic, or your paper’s title and abstract',placeholder:'Paste a title and abstract, or describe the work',missingGoal:'Enter your topic or your paper’s title and abstract.',compose:q=>'Write a related-work section for: '+q+'\n\nFind the closest prior work in the research sources, group it by approach, and say how each group relates to this work. '+CHECK},
 idea_challenge:{label:'Challenge my research idea',ask:'Your research idea',placeholder:'What do you propose to test?',missingGoal:'Describe the research idea you want to challenge.',field:'new-criterion',missing:'Describe an earlier result that would change your idea.',compose:challengeIdea},
 verify_references:{label:'Verify my references',ask:'Notes for the check (optional)',placeholder:'Anything the check should know, for example the field',optionalGoal:true,field:'new-bib',missing:'Paste the references to check.',compose:(q,bib)=>'Check each reference below with the citation checker. Report which are verified, which differ from the published record and how, which were not found, and which are retracted. Do not add, remove or rewrite references.'+(q?'\n\nNotes: '+q:'')+'\n\nReferences:\n'+bib}
};

// The provider, model and effort the Orchestrator will use: an override, or the routing default. The routing
// effort goes with the routing's own provider and model and only when no effort is picked (the backend's rule),
// so shownEffort says what will run while effort holds only what the user picked.
function resolved(provider,model,effort){
 const route=P.routeFor('orchestrator');
 const choice=provider?{provider,model:model||null,overridden:true}:{provider:route?.provider||null,model:model||route?.model||null,overridden:!!model};
 const keeps=!effort&&!!route&&choice.provider===route.provider&&(choice.model||null)===(route.model||null);
 return {...choice,effort:effort||null,shownEffort:effort||(keeps?route.effort||null:null),keepsRoute:keeps};
}
function defaultLabel(){const r=P.routeFor('orchestrator');return r?.provider?'Your default: '+P.title(r.provider)+(r.model?' · '+r.model:''):'Your default';}
function fillProviders(value){
 const select=$('new-provider'),signature=JSON.stringify([defaultLabel(),P.list().map(p=>[p.name,p.title])]);
 if(select.dataset.signature!==signature){P.providerOptions(select,{value,defaultLabel:defaultLabel()});select.dataset.signature=signature;}
 select.value=[...select.options].some(o=>o.value===value)?value:'';
}
// The model and effort dropdowns. The model control can swap its element when the provider's list arrives, so
// both are always looked up again by id.
let built=null,lastModel='';
const modelNode=()=>$('new-model'),effortNode=()=>$('new-effort');
const pickedProvider=()=>$('new-provider').value;
function buildEffort(value,drop){
 effortNode()?.parentElement.remove();
 const route=P.routeFor('orchestrator'),choice=resolved(pickedProvider(),modelNode()?.value.trim()||'','');
 // The model the effort list belongs to: the routing's own, until another model is picked.
 P.effortSelect($('new-model-slot'),{id:'new-effort',label:'Orchestrator effort (optional)',provider:choice.provider||'',model:choice.model||'',value,
  defaultLabel:choice.keepsRoute&&route?.effort?'Default (your default: '+route.effort+')':undefined});
 effortNode().onchange=()=>{effortNode().setCustomValidity('');host.changed?.();};
 if(drop)effortNode().setModel(choice.provider||'',choice.model||'');  // Drops the effort when the new model does not offer it.
}
function buildModel(model){
 const route=P.routeFor('orchestrator'),provider=pickedProvider()||route?.provider||'';
 const node=P.modelInput($('new-model-slot'),{id:'new-model',label:'Orchestrator model (optional)',provider,value:model,
  defaultLabel:!pickedProvider()&&route?.model?'Your default: '+route.model:undefined});
 lastModel=model;
 node.onchange=node.oninput=()=>{
  const m=modelNode();m.setCustomValidity('');
  if(m.value!==lastModel){lastModel=m.value;buildEffort(effortNode()?.value||'',true);}
  host.changed?.();
 };
}
function buildControls(model,effort){
 $('new-model-slot').replaceChildren();buildModel(model);buildEffort(effort);
 const r=P.routeFor('orchestrator');built=[pickedProvider(),r?.provider,r?.model,r?.effort].join('|');
}
// Builds the controls when the form opens, or again when the routing, the provider or a restored draft differs.
function syncControls(d){
 const r=P.routeFor('orchestrator'),key=[pickedProvider(),r?.provider,r?.model,r?.effort].join('|');
 if(built!==key||modelNode()?.value!==(d.model||'')||effortNode()?.value!==(d.effort||''))buildControls(d.model||'',d.effort||'');
}
const radio=name=>document.querySelector('input[name='+name+']:checked')?.value||'';
function setRadio(name,value){for(const r of document.querySelectorAll('input[name='+name+']'))r.checked=r.value===value;}
const preset=()=>PRESETS[radio('new-preset')]?radio('new-preset'):'question';
// The first message: the preset's composition of what you typed.
function message(){const p=PRESETS[preset()];return p.compose($('new-goal').value.trim(),p.field?$(p.field).value.trim():'');}

// Draft fields, kept by app.js with the rest of the new-question draft.
function read(){return {title:$('new-title').value,provider:$('new-provider').value,model:modelNode()?.value||'',effort:effortNode()?.value||'',preset:preset(),bib:$('new-bib').value,criterion:$('new-criterion').value};}
function fill(d){
 $('new-title').value=d.title||'';fillProviders(d.provider||'');syncControls(d);
 setRadio('new-preset',PRESETS[d.preset]?d.preset:'question');$('new-bib').value=d.bib||'';$('new-criterion').value=d.criterion||'';
 sync();
}
// Shows the fields of the chosen preset.
function sync(){
 const p=PRESETS[preset()];
 for(const id of ['new-bib','new-criterion']){
  $(id+'-field').hidden=p.field!==id;
  $(id).disabled=p.field!==id;
 }
 $('new-goal-label').textContent=p.ask;$('new-goal').placeholder=p.placeholder;
 const text=message();$('new-preview').hidden=!text.trim();$('new-preview-text').textContent=text;
}
function invalid(input,text){input.setCustomValidity(text);input.reportValidity();return true;}

async function review(){
 if(loading||step)return;
 const titleInput=$('new-title'),modelInput=modelNode(),goal=$('new-goal');
 for(const i of [titleInput,modelInput,effortNode(),goal])i.setCustomValidity('');
 const selected=preset(),p=PRESETS[selected],question=goal.value.trim();
 if(!p.optionalGoal&&!question)return invalid(goal,p.missingGoal||'Enter your research question.');
 const extra=p.field?$(p.field):null;
 if(extra&&!extra.value.trim())return invalid(extra,p.missing);
 const text=message();
 if(text.length>MAX_MESSAGE)return invalid(extra||goal,'This is too long for one message ('+text.length.toLocaleString('en-US')+' of '+MAX_MESSAGE.toLocaleString('en-US')+' characters). '+(p.field==='new-bib'?'Check fewer references at a time.':'Shorten your input and try again.'));
 const fallback=selected==='question'?firstLine(question):p.label+(question?': '+firstLine(question):'');
 const title=titleInput.value.trim()||Array.from(fallback).slice(0,160).join(''),model=modelInput.value.trim(),effort=effortNode().value;
 const choice=resolved($('new-provider').value,model,effort);
 if(!title)return invalid(titleInput,'Give the task a title.');
 if(Array.from(title).length>160)return invalid(titleInput,'Use at most 160 characters.');
 const gone=modelInput.tagName==='SELECT'&&modelInput.selectedOptions[0]?.textContent.endsWith('(not available)');
 if(gone)return invalid(modelInput,model+' is not available on '+P.title(choice.provider||'')+'. Choose another model.');
 const effortGone=effortNode().selectedOptions[0]?.textContent.endsWith('(not available)');
 if(effortGone)return invalid(effortNode(),'The effort '+effort+' is not available for this model. Choose another effort.');
 const problem=P.checkModel(choice.provider,model);if(problem)return invalid(modelInput,problem);
 loading=true;formError='';host.refresh();
 try{
  // A research question takes the research default scope: research sources only (tasks.md).
  const result=await host.request('scope_default',{},{manual:true});
  if(!result?.scope)throw Error('The default scope could not be loaded.');
  step={id:++stepCount,title,...choice,preset:selected,goal:text,scope:result.scope,saving:false,error:''};
 }catch(error){formError=error.message;}
 finally{loading=false;host.refresh();}
}
async function create(doc){
 const s=step;if(!s||s.saving)return;s.saving=true;s.error='';host.refresh();
 try{
  const params={title:s.title,scope:doc};
  // The backend applies routing.orchestrator itself (role 'orchestrator'); only what the user changed is sent.
  // A model typed for the default provider names that provider too, since the model is checked against it.
  if(s.overridden){if(s.provider)params.provider=s.provider;params.model=s.model;}
  if(s.effort)params.effort=s.effort;
  const result=await host.request('agent_create',params,{manual:true});
  if(!result?.task_id)throw Error('The task could not be created.');
  if(step===s)step=null;
  await host.created({task_id:result.task_id,goal:s.goal.trim()});
 }catch(error){s.error=error.message;}
 finally{s.saving=false;host.refresh();}
}
function back(){step=null;host.refresh();}

function render(){
 const s=step,box=$('new-agent-scope'),editor=$('new-agent-scope-host');
 $('new-task-form').hidden=!!s;box.hidden=!s;
 $('propose-task').disabled=loading;
 $('new-sources').hidden=!formError;$('new-sources').textContent=formError;
 if(!s){editor.replaceChildren();delete editor.dataset.step;$('new-agent-error').textContent='';sync();return;}
 const note=$('new-agent-scope-note');note.replaceChildren();
 note.append('“'+s.title+'” · '+(PRESETS[s.preset]?.label||'Research question')+' · Orchestrator on ');
 if(s.provider)P.badge(s.provider,note);else note.append('your default provider');
 note.append((s.model?' · '+s.model:' · default model')+(s.shownEffort?' · '+s.shownEffort+' effort':'')+(s.overridden||s.effort?'':' (from your defaults)')+'. This is the starting scope: research sources only, with no files, commands or network. Subagents the Orchestrator proposes only read, inside it. Change it here; after Create task, approve it on the task before the first message.');
 $('new-agent-error').textContent=s.error;
 if(editor.dataset.step!==String(s.id)){editor.dataset.step=String(s.id);Scope.editor(editor,{scope:s.scope},{heading:'Review scope',note:'Nothing is created until you choose Create task.',submitLabel:'Create task',closeLabel:'Back',saving:s.saving,onSave:create,onClose:back});}
 const submit=editor.querySelector('button[type=submit]');if(submit)submit.disabled=s.saving;
}
window.glossatorAgentNew={challengeIdea,init(options){host=options;$('new-provider').addEventListener('change',()=>{buildControls('','');host.changed?.();});
 function questionChanged(){
  for(const id of ['new-goal','new-bib','new-criterion'])$(id).setCustomValidity('');
  host.changed?.();sync();
 }
 for(const r of document.querySelectorAll('input[name=new-preset]'))r.addEventListener('change',()=>{questionChanged();host.refresh();});
 for(const id of ['new-goal','new-bib','new-criterion'])$(id).addEventListener('input',questionChanged);},
 render,review,read,fill,sync,reviewing:()=>!!step};
})();
