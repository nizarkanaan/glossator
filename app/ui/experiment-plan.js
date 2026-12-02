/* A brief owns a working plan and an immutable history. The researcher chooses when to adopt
   assistant suggestions, save a partial draft, and freeze a complete protocol. */
(()=>{
const fields=[
 ['baseline','Fair baseline','Name the strongest feasible alternative and explain why it is a fair comparison.'],
 ['comparison','Comparison and controls','Name the unit you will compare, what changes, and what stays the same across conditions.'],
 ['prediction','Prediction and rival explanation','State what you expect and what result would favor the rival explanation.'],
 ['measurement','Measurement and success criterion','Choose a metric, its units, and the threshold that would support your prediction.'],
 ['stopping_rule','Stopping rule','Specify when you will stop, including what ends the test with a negative or inconclusive result.'],
 ['resources','Data and resource budget','Identify accessible data, any held-out observations, and a limit on time, samples or compute.']
];
const copy=values=>Object.fromEntries(fields.map(([key])=>[key,values?.[key]||'']));
const differs=(left,right)=>fields.some(([key])=>left[key]!==right[key]);
function create({add,button,evidenceEntry,request,work,changed,reload,notify}){
 let plan=null,suggestion=null,values=copy(),base=copy(),editing=false,idea='',conflict=false;
 let evidenceOpen=false,remoteOpen=false,rebased=false;
 const expanded=new Set();
 const runs=window.glossatorExperimentRuns.create({add,button,request,work,changed});
 function adopt(incoming,b){
  const draft=incoming.draft;
  values=copy(draft?.fields);base=copy(values);
  idea=draft?.idea??b.notes;editing=!!draft||!incoming.versions.length;
  conflict=false;rebased=false;
 }
 function receive(result,b,force=false){
  const next=result.plan;
  if(!plan||force)adopt(next,b);
  else if(next.revision!==plan.revision){
   if(differs(values,base)||rebased)conflict=true;
   else adopt(next,b);
  }else if(!next.draft&&!differs(values,base)&&!rebased&&idea.trim()!==b.notes.trim())adopt(next,b);
  plan=next;
  if(result.suggestion)suggestion=result.suggestion;
 }
 function history(section,briefId,busy){
  if(!plan.versions.length)return;
  const list=add(section,'section',null,'idea-section');list.id='plan-history';
  add(list,'h3','Frozen versions');
  const latest=plan.versions[plan.versions.length-1];
  for(const version of [...plan.versions].reverse()){
   const details=add(list,'details',null,'plan-version');
   const defaultOpen=!editing&&latest.number===version.number;
   const stateKey=String(version.number);
   details.open=expanded.has(stateKey)||defaultOpen&&!expanded.has('-'+stateKey);
   details.ontoggle=()=>{
    if(!details.isConnected)return;
    expanded.delete(details.open?'-'+stateKey:stateKey);expanded.add(details.open?stateKey:'-'+stateKey);
   };
   add(details,'summary','Version '+version.number);
   const frozen=add(details,'p','Frozen ','footnote');
   const date=new Date(version.created_at);
   const timestamp=add(frozen,'time',date.toLocaleString([],{dateStyle:'medium',timeStyle:'short'}));
   timestamp.dateTime=version.created_at;
   add(details,'p',version.idea,'idea-text');
   displayFields(details,version.fields);
   runs.render(details,briefId,version.number,busy);
  }
 }
 function displayFields(section,snapshot){
  const dl=add(section,'dl',null,'plan-values');
  for(const [key,label] of fields){
   add(dl,'dt',label);add(dl,'dd',snapshot[key]||'Unfilled','idea-text');
  }
 }
 function assistant(section,b,blocked,busy,stale){
  const box=add(section,'section',null,'idea-section');
  add(box,'h3','Assistant draft');
  const state=suggestion?.status||'idle',current=suggestion?.brief_revision===b.revision;
  if(state==='completed'&&current){
   displayFields(box,suggestion.fields);
   const apply=button(box,'plan-apply','Fill empty fields',()=>{
    for(const [key] of fields)if(!values[key].trim())values[key]=suggestion.fields[key];
    notify('Suggestions added to your draft.');changed();
   });
   apply.disabled=busy||stale||conflict||fields.every(([key])=>values[key].trim());
   return;
  }
  if(state==='running'){
   add(box,'p','Drafting suggestions in this task. Check the conversation for approval requests.','footnote').setAttribute('role','status');return;
  }
  if(state==='completed')add(box,'p','The previous suggestions refer to an earlier idea revision.','footnote');
  if(state==='failed'&&suggestion.error)add(box,'p',suggestion.error,'error-text');
  const draft=button(box,'plan-suggest',state==='failed'?'Retry assistant draft':'Draft with assistant',()=>{
   work('plan-suggest',async()=>{
    const response=await request('experiment_plan_suggest',{brief_id:b.id,brief_revision:b.revision});
    suggestion=response.suggestion;
    return request('experiment_plan_get',{brief_id:b.id});
   },r=>receive(r,b));
  });
  draft.disabled=busy||!b.notes.trim()||stale||conflict||!!blocked;
  if(blocked)add(box,'p',blocked,'footnote');
 }
 function render(view,b,operation,blocked){
  const busy=!!operation,chosen=b.notes.trim();
  const source=add(view,'section');
  add(source,'h3','Chosen idea');
  add(source,'p',editing&&idea?idea:chosen||'Save a chosen idea in the brief to start a new plan.','idea-text');
  if(b.evidence.length){
   const details=add(source,'details',null,'plan-sources');details.open=evidenceOpen;
   details.ontoggle=()=>{if(details.isConnected)evidenceOpen=details.open;};
   add(details,'summary','Evidence from the brief ('+b.evidence.length+')');
   for(const item of b.evidence)evidenceEntry(details,item);
  }
  const stale=editing&&idea.trim()!==chosen;
  if(stale){
   add(view,'p','This draft belongs to an earlier chosen idea.','notice');
   if(chosen){
    add(view,'p','Current chosen idea: '+b.notes,'idea-text');
    const rebase=button(view,'plan-rebase','Use current chosen idea',()=>{
     idea=b.notes;rebased=true;notify('Review the fields before saving for this idea.');changed();
    });
    rebase.disabled=busy||conflict;
   }
  }
  if(conflict){
   add(view,'p','The saved plan changed while you were editing. Review the saved version and choose which edits to keep.','notice');
   if(plan.draft){
    const other=add(view,'details');other.open=remoteOpen;
    other.ontoggle=()=>{if(other.isConnected)remoteOpen=other.open;};
    add(other,'summary','View saved draft');add(other,'p',plan.draft.idea,'idea-text');displayFields(other,plan.draft.fields);
   }
   button(view,'plan-use-saved','Use saved plan',()=>{adopt(plan,b);changed();}).disabled=busy;
   button(view,'plan-keep','Keep my edits',()=>{
    conflict=false;base=copy(plan.draft?.fields);rebased=idea.trim()===chosen&&!!plan.draft&&plan.draft.idea.trim()!==chosen;
    changed();
   }).disabled=busy;
  }
  if(editing&&(chosen||plan.draft||differs(values,base))){
   assistant(view,b,blocked,busy,stale);
   const form=add(view,'section',null,'idea-form');
   add(form,'h3','Working draft');
   for(const [key,label,hint] of fields){
    const group=add(form,'div',null,'plan-field');
    const name=add(group,'label',label);name.htmlFor='plan-'+key;
    const help=add(group,'p',hint,'footnote');help.id='plan-hint-'+key;
    const input=add(group,'textarea');input.id=name.htmlFor;input.maxLength=3000;input.value=values[key];
    input.setAttribute('aria-describedby',help.id);input.disabled=operation==='plan-save';
    input.oninput=()=>{values[key]=input.value;update();};
   }
   const actions=add(form,'div',null,'actions');
   function save(freeze){
    const params={brief_id:b.id,brief_revision:b.revision,revision:plan.revision,fields:copy(values),freeze};
    if(rebased&&plan.draft&&plan.draft.idea.trim()!==chosen)params.rebase=true;
    work('plan-save',()=>request('experiment_plan_save',params),r=>{
     receive(r,b,true);notify(freeze?'Version '+plan.versions[plan.versions.length-1].number+' frozen.':'Draft saved.');
    });
   }
   const saveDraft=button(actions,'plan-save','Save draft',()=>save(false));
   const freeze=button(actions,'plan-freeze','Freeze version',()=>save(true),'primary');
   function update(){
    const ready=!!chosen&&!busy&&!stale&&!conflict;
    const edited=rebased||differs(values,base);
    saveDraft.disabled=!ready||!edited;
    freeze.disabled=!ready||fields.some(([key])=>!values[key].trim())||(!plan.draft&&!edited);
    const apply=view.querySelector('#plan-apply');
    if(apply)apply.disabled=!ready||fields.every(([key])=>values[key].trim());
   }
   update();
  }else if(!editing&&chosen){
   const latest=plan.versions[plan.versions.length-1],same=latest.idea.trim()===chosen;
   button(view,'plan-revise',same?'Revise version':'Start a new draft',()=>{
    editing=true;idea=b.notes;values=copy(same?latest.fields:null);base=copy(values);rebased=false;changed();
    document.getElementById('plan-baseline')?.focus();
   }).disabled=busy;
  }
  history(view,b.id,busy);
  button(view,'plan-refresh','Reload plan',reload,'quiet').disabled=busy;
 }
 return {receive,render,running:()=>suggestion?.status==='running'};
}
window.glossatorExperimentPlan={create};
})();
