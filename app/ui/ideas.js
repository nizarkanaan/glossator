/* Research ideas belong to a task. Source excerpts, assistant suggestions and the researcher's
   decision are rendered separately. Opening and saving a brief are local operations. */
(()=>{
function add(parent,tag,text,cls){
 const node=document.createElement(tag);
 if(text!=null)node.textContent=text;
 if(cls)node.className=cls;
 parent.append(node);return node;
}
function button(parent,id,label,click,cls){
 const node=add(parent,'button',label,cls);
 node.type='button';if(id)node.id=id;node.onclick=click;return node;
}
function field(parent,id,label,tag='textarea'){
 const name=add(parent,'label',label);
 name.htmlFor=id;const node=add(parent,tag);node.id=id;return node;
}
function evidenceEntry(parent,entry){
 const item=add(parent,'article',null,'idea-source');
 add(item,'h4',entry.ref+' · '+entry.title+' · '+entry.column);
 add(item,'p',[entry.paper_id||'Paper ID unavailable','Source used for this paper: '+(entry.source_type||'unknown'),entry.year].filter(Boolean).join(' · '),'footnote');
 const current=entry.current_retraction||'unknown',reviewed=entry.retraction||'unknown';
 add(item,'p','Retraction at review: '+reviewed+' · Current retraction status: '+current,
  [current,reviewed].includes('retracted')?'notice error':'footnote');
 if(entry.status)add(item,'p','Cell status: '+entry.status.replaceAll('_',' '),'footnote');
 if(entry.resolved!=null)add(item,'p','Your reviewed value: '+entry.resolved);
 if(!entry.values?.length)add(item,'p','No extracted value or source quote was recorded.','footnote');
 for(const v of entry.values||[]){
  add(item,'p',v.provider+' · '+(v.value||'Not reported'),'ev-who');
  add(item,v.quote?'blockquote':'p',v.quote||'No source quote recorded.',v.quote?'ev-quote-line':'footnote');
 }
 add(item,'p',entry.sources?.length?'Sources: '+entry.sources.join(', '):'Source record unavailable.','footnote');
 const history=entry.found||[];
 if(history.length){
  const traces=add(item,'ul',null,'idea-provenance');
  for(const f of history)add(traces,'li',[f.tool,f.query,f.at].filter(Boolean).join(' · '));
 }else add(item,'p','Search history unavailable.','footnote');
}

function create({request,changed,challenge,tableLoaded}){
 let mode='',operation='',sequence=0,error='',notice='',items=null,brief=null;
 let question='',chosen=new Map(),tableRevision=null,focusNext='',lastStatus,lastCorpus;
 // Keep edits across live task events and moving between briefs in this task.
 const edits=new Map();
 function editor(b){
  let e=edits.get(b.id);
  if(!e){e={criterion:'',challengeOpen:false};edits.set(b.id,e);reset(e,b);}
  return e;
 }
 function reset(e,b){Object.assign(e,{notes:b.notes,decision:b.decision,baseNotes:b.notes,baseDecision:b.decision,revision:b.revision,conflict:false});}
 function dirty(e){return e.notes!==e.baseNotes||e.decision!==e.baseDecision;}
 function receive(b){
  if(!b?.id)throw Error('The idea brief could not be loaded.');
  const e=editor(b);
  if(!dirty(e))reset(e,b);
  else if(e.baseNotes===b.notes&&e.baseDecision===b.decision){e.revision=b.revision;e.conflict=false;}
  else e.conflict=true;
  brief=b;
 }
 function run(name,method,params,success,recover){
  return work(name,()=>request(method,params),success,recover);
 }
 async function work(name,action,success,recover){
  if(operation)return;
  const ticket=++sequence;operation=name;error='';notice='';changed();
  try{
   const result=await action();
   if(sequence===ticket)success(result);
  }catch(e){
   if(sequence===ticket){
    error=e.message||'The request failed. Try again.';
    if(recover)try{await recover();}catch{error+=' The current table could not be loaded.';}
   }
  }
  finally{if(sequence===ticket){operation='';changed();}}
 }
 function close(){mode='';operation='';sequence++;error='';notice='';}
 function list(){
  mode='list';brief=null;items=null;focusNext='idea-title';
  run('list','idea_briefs',{},r=>{items=r.briefs;});
 }
 function open(table){
  if(!chosen.size)tableRevision=table?.revision;
  list();
 }
 function show(b){receive(b);mode='detail';focusNext='idea-title';}
 function refreshBrief(){
  run('refresh','idea_brief_get',{brief_id:brief.id},r=>receive(r.brief));
 }
 function loadPlan(){
  const id=brief.id;
  work('plan-load',()=>Promise.all([request('idea_brief_get',{brief_id:id}),request('experiment_plan_get',{brief_id:id})]),([source,result])=>{
   receive(source.brief);
   const e=editor(brief);
   if(!e.plan)e.plan=window.glossatorExperimentPlan.create({add,button,evidenceEntry,request,work,changed,reload:loadPlan,notify:text=>{notice=text;error='';}});
   e.plan.receive(result,brief);
   if(mode!=='plan')focusNext='idea-title';
   mode='plan';
  });
 }
 function sync(status,corpus){
  if(operation)return;
  const changedStatus=status!==lastStatus,changedCorpus=corpus!==lastCorpus;
  lastStatus=status;lastCorpus=corpus;
  if(mode==='detail'&&(changedCorpus||(changedStatus&&brief.generation==='running')))refreshBrief();
  if(mode==='plan'&&(changedCorpus||(changedStatus&&editor(brief).plan.running())))loadPlan();
 }
 function entryForm(view,table){
  const saved=add(view,'section');
  add(saved,'h3','Saved idea briefs');
  const ul=add(saved,'ul',null,'idea-saved');ul.id='idea-briefs-list';
  for(const summary of items||[]){
   const b=button(add(ul,'li'),null,summary.question,()=>run('open','idea_brief_get',{brief_id:summary.id},r=>show(r.brief)),'link-button');
   b.dataset.briefId=summary.id;b.disabled=!!operation;
  }
  if(operation==='list')add(saved,'p','Loading idea briefs…','footnote');
  else if(items?.length===0)add(saved,'p','No saved briefs yet.','footnote');
  else if(!items&&error)button(saved,null,'Reload idea briefs',list);
  const form=add(view,'section',null,'idea-form');add(form,'h3','New idea brief');
  const q=field(form,'idea-question','Research question');q.maxLength=1000;q.value=question;
  const cells=add(form,'fieldset',null,'idea-choices');cells.id='idea-cells';
  add(cells,'legend','Choose 1–4 evidence cells');
  const boxes=[];let available=0;
  const stale=chosen.size>0&&tableRevision!==table?.revision;
  for(const row of table?.rows||[]){
   const eligible=(table.columns||[]).filter(col=>{
    const cell=row.cells?.[col.id];return cell&&(cell.resolved!=null||Object.keys(cell.values||{}).length);
   });
   if(!eligible.length)continue;
   const group=add(cells,'fieldset');add(group,'legend',row.paper?.title||'Untitled paper');
   if(row.source_kind)add(group,'p',row.source_kind,'footnote');
   for(const col of eligible){
    const cell=row.cells[col.id],key=JSON.stringify([row.id,col.id]);
    const label=add(group,'label',null,'idea-choice'),input=add(label,'input');
    input.type='checkbox';input.id='idea-cell-'+available++;input.dataset.row=row.id;input.dataset.column=col.id;input.checked=chosen.has(key);
    const text=add(label,'span');add(text,'strong',col.name);
    const value=cell.resolved!=null?'Your reviewed value: '+cell.resolved.value:
     Object.entries(cell.values).map(([provider,v])=>provider+' · '+(v?.value||'Not reported')).join(' / ');
    add(text,'span',value,'footnote');
    boxes.push(input);input.onchange=()=>{
     if(!chosen.size)tableRevision=table.revision;
     if(input.checked)chosen.set(key,{row:row.id,column:col.id});else chosen.delete(key);
     update();
    };
   }
  }
  if(!available)add(cells,'p','Record a value or review a cell in the evidence table to start a brief.','footnote');
  if(stale){
   add(form,'p','The evidence table changed. Review the updated cells and select them again.','notice');
   button(form,null,'Review updated comparison',()=>{chosen.clear();tableRevision=table?.revision;error='';changed();});
  }
  const count=add(form,'p',null,'footnote');count.setAttribute('role','status');
  const store=button(form,'idea-create','Save idea brief',()=>{
   run('create','idea_brief_create',{question:question.trim(),cells:[...chosen.values()],table_revision:tableRevision},r=>{
    show(r.brief);question='';chosen.clear();
   },async()=>tableLoaded(await request('task_table')));
  },'primary');
  function update(){
   count.textContent=chosen.size+' of 4 cells selected';
   store.disabled=!!operation||!question.trim()||!chosen.size||stale||!table?.revision;
   for(const box of boxes)box.disabled=!!operation||stale||(!box.checked&&chosen.size>=4);
  }
  q.disabled=operation==='create';q.oninput=()=>{question=q.value;update();};update();
 }
 function detailView(view,blocked){
  const e=editor(brief),busy=!!operation;
  const evidence=add(view,'section');add(evidence,'h3','Selected evidence');
  for(const entry of brief.evidence)evidenceEntry(evidence,entry);
  const suggestions=add(view,'section',null,'idea-section');add(suggestions,'h3','Assistant suggestions');
  if(brief.suggestions)add(suggestions,'div',brief.suggestions,'idea-text');
  else add(suggestions,'p',({ready:'Generate candidate ideas from these evidence cells.',running:'Generating ideas in this task. Check the conversation for approval requests.',failed:'Generation did not finish. Check the conversation before trying again.',completed:'No suggestions were recorded.'})[brief.generation],'footnote');
  if(brief.generation==='failed'&&brief.generation_error)add(suggestions,'p',brief.generation_error,'error-text');
  if(brief.generation==='ready'||brief.generation==='failed'){
   const generate=button(suggestions,'idea-generate',brief.generation==='failed'?'Retry generation':'Generate ideas',()=>{
    run('generate','idea_brief_generate',{brief_id:brief.id},r=>receive(r.brief));
   });
   generate.disabled=busy||!!blocked;if(blocked)add(suggestions,'p',blocked,'footnote');
  }
  const decision=add(view,'section',null,'idea-form idea-section');add(decision,'h3','Researcher decision');
  const notes=field(decision,'idea-notes','Your chosen idea and notes');notes.maxLength=10000;notes.value=e.notes;
  const sel=field(decision,'idea-decision','Your decision','select');
  for(const d of ['undecided','advance','narrow','park','stop'])add(sel,'option',d[0].toUpperCase()+d.slice(1)).value=d;
  sel.value=e.decision;notes.disabled=sel.disabled=operation==='save';
  if(e.conflict){
   add(decision,'p','The saved decision changed while you were editing. Choose which version to keep.','notice');
   add(decision,'p','Saved decision: '+brief.decision+' · '+(brief.notes||'No notes'),'idea-text');
   button(decision,null,'Use saved decision',()=>{reset(e,brief);changed();});
   button(decision,null,'Keep my edits',()=>{e.baseNotes=brief.notes;e.baseDecision=brief.decision;e.revision=brief.revision;e.conflict=false;changed();});
  }
  const save=button(decision,'idea-save','Save decision',()=>{
   run('save','idea_brief_save',{brief_id:brief.id,revision:e.revision,decision:e.decision,notes:e.notes},r=>{
    reset(e,r.brief);receive(r.brief);notice='Decision saved.';
   });
  },'primary');
  const reload=button(decision,'idea-refresh','Refresh brief',refreshBrief,'quiet');reload.disabled=busy;
  const plan=button(decision,'idea-plan','Plan experiment',loadPlan);
  const planHint=add(decision,'p','Save your chosen idea before planning its experiment.','footnote');
  const handoff=add(view,'details',null,'idea-section');handoff.open=e.challengeOpen;
  handoff.ontoggle=()=>{if(handoff.isConnected)e.challengeOpen=handoff.open;};
  add(handoff,'summary','Challenge chosen idea');
  add(handoff,'p','Use your chosen idea and notes above to look for earlier work in this task’s approved sources.','footnote');
  const criterion=field(handoff,'idea-criterion','What earlier result would change your idea?');criterion.value=e.criterion;
  criterion.disabled=operation==='challenge';
  const send=button(handoff,'idea-challenge','Send challenge',()=>{
   work('challenge',()=>challenge(brief.id,e.notes.trim(),e.criterion.trim()),()=>{e.criterion='';e.challengeOpen=false;notice='Challenge sent to the conversation.';});
  });
  if(blocked)add(handoff,'p',blocked,'footnote');
  function update(){
   save.disabled=busy||e.conflict||!dirty(e);
   plan.disabled=busy||e.conflict||dirty(e);planHint.hidden=!dirty(e);
   send.disabled=busy||!!blocked||!e.notes.trim()||!e.criterion.trim();
  }
  notes.oninput=()=>{e.notes=notes.value;update();};sel.onchange=()=>{e.decision=sel.value;update();};
  criterion.oninput=()=>{e.criterion=criterion.value;update();};update();
 }
 function render(box,table,blocked){
  const active=document.activeElement,keep=box.contains(active)?active:null;
  const selection=keep?.tagName==='TEXTAREA'?[keep.selectionStart,keep.selectionEnd]:null;
  box.replaceChildren();
  const view=add(box,'div',null,'idea-view');
  const back=mode==='plan'?button(view,'plan-back','Back to idea brief',()=>{mode='detail';notice='';error='';focusNext='idea-plan';changed();},'quiet'):
   mode==='list'?button(view,'idea-evidence-back','Back to evidence',()=>{close();changed();document.getElementById('ev-ideas')?.focus();},'quiet'):
   button(view,'idea-briefs-back','Back to idea briefs',list,'quiet');
  back.disabled=!!operation;
  const title=add(view,'h2',mode==='plan'?'Experiment plan':mode==='list'?'Develop research ideas':brief.question);title.id='idea-title';title.tabIndex=-1;
  if(error)add(view,'p',error,'error-text').setAttribute('role','alert');
  if(notice)add(view,'p',notice,'footnote').setAttribute('role','status');
  if(mode==='list')entryForm(view,table);
  else if(mode==='plan')editor(brief).plan.render(view,brief,operation,blocked);
  else detailView(view,blocked);
  const target=document.getElementById(focusNext||keep?.id);focusNext='';
  if(target){target.focus({preventScroll:true});if(selection&&target.tagName==='TEXTAREA')target.setSelectionRange(...selection);}
 }
 return {open,close,sync,render,active:()=>!!mode};
}
window.glossatorIdeas={create};
})();
