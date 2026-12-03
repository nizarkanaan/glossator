/* In-app Manuscript Studio (docs/design/specs/2026-12-03-manuscript-studio-design.md):
   bind reviewed evidence, pick a venue template, edit sections with verified quick-insert chips,
   draft/revise sections via read-only Orchestrator turns, audit live, and export a submission bundle ZIP. */
(()=>{
const el=(tag,cls,text,parent)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);if(parent)parent.append(e);return e;};
const clone=v=>JSON.parse(JSON.stringify(v));

function create({request,changed}){
 const state={
  data:null,loading:false,busy:false,error:'',note:'',
  draft:null,activeSectionId:'',
  bindSelection:'',bindTemplate:'neurips_latex',bindExtras:[],
  setupOpen:true,needsReviewOnly:false,dismissedSuggestionKey:'',
 };

 function adoptServer(reply){
  const prevMs=state.data?.manuscript;
  const nextMs=reply.manuscript;
  const dirty=isDirty();
  state.data=reply;
  if(nextMs&&(!state.draft||!dirty||prevMs?.revision!==nextMs.revision)){
   state.draft={
    title:nextMs.title||'',
    authors:(nextMs.authors||[]).join(', '),
    template:nextMs.template||'neurips_latex',
    sections:clone(nextMs.sections||[]),
   };
   state.bindTemplate=nextMs.template||'neurips_latex';
   if(nextMs.binding){
    state.bindSelection=sourceKey(nextMs.binding);
    state.bindExtras=[...(nextMs.binding.extra_run_ids||[])];
   }
   if(!state.activeSectionId&&state.draft.sections.length){
    state.activeSectionId=state.draft.sections[0].id;
   }
   state.setupOpen=false;
  }
  if(!nextMs&&!state.bindSelection&&reply.available?.length){
   state.bindSelection=sourceKey(reply.available[0]);
   state.bindExtras=[];
  }
 }

 const sourceKey=item=>[item.brief_id,item.version,item.run_id,item.revision].join(':');

 function isDirty(){
  const ms=state.data?.manuscript,d=state.draft;
  if(!ms||!d)return false;
  if(d.title!==(ms.title||''))return true;
  if(d.authors!==(ms.authors||[]).join(', '))return true;
  if(d.template!==ms.template)return true;
  if(d.sections.length!==ms.sections.length)return true;
  return d.sections.some((s,i)=>s.id!==ms.sections[i].id||s.heading!==ms.sections[i].heading||s.body!==ms.sections[i].body);
 }

 function run(method,params,onDone){
  state.busy=true;state.error='';state.note='';changed();
  request(method,params).then(reply=>{
   onDone(reply);
  }).catch(err=>{
   state.error=err.message||'The manuscript request failed.';
  }).finally(()=>{
   state.busy=false;changed();
  });
 }

 function load(){
  if(state.loading)return;
  state.loading=true;state.error='';changed();
  request('manuscript_get',{}).then(reply=>{
   adoptServer(reply);
  }).catch(err=>{
   state.error=err.message||'Could not load the manuscript studio.';
  }).finally(()=>{
   state.loading=false;changed();
  });
 }

 function insertIntoSection(snippet){
  if(!state.draft?.sections?.length)return;
  const target=state.draft.sections.find(s=>s.id===state.activeSectionId)||state.draft.sections[0];
  const area=document.getElementById('manuscript-sec-'+target.id);
  if(area&&typeof area.selectionStart==='number'){
   const start=area.selectionStart,end=area.selectionEnd;
   const val=target.body;
   const sep=start>0&&!/[\s(]$/.test(val.slice(0,start))?' ':'';
   target.body=val.slice(0,start)+sep+snippet+val.slice(end);
   changed();
   requestAnimationFrame(()=>{
    const next=document.getElementById('manuscript-sec-'+target.id);
    if(next){
     const pos=start+sep.length+snippet.length;
     next.focus();
     try{next.setSelectionRange(pos,pos);}catch{}
    }
   });
  }else{
   target.body=(target.body?target.body.trimEnd()+'\n':'')+snippet;
   changed();
  }
 }

 function renderAuditSummary(parent,audit){
  if(!audit)return;
  const s=audit.summary;
  const bar=el('div','manuscript-audit-bar',null,parent);
  bar.setAttribute('role','status');
  if(!s.total_claims&&!s.figures_checked){
   el('span','footnote','Write or draft a section and save to run the deterministic claim and figure audit.',bar);
   return;
  }
  let text=s.traced+' traced · '+s.needs_review+' needs review ('+s.total_claims+' total)';
  if(s.figures_checked)text+=' · '+(s.figures_checked-s.missing_figures)+'/'+s.figures_checked+' figures matched';
  el('strong','',text,bar);
 }

 function renderBindings(parent,data){
  const available=data.available||[];
  const templates=data.templates||[];
  const ms=data.manuscript;
  const box=el('details','manuscript-setup',null,parent);
  box.id='manuscript-setup';
  box.open=!ms||state.setupOpen;
  box.ontoggle=()=>{state.setupOpen=box.open;};
  const boundTpl=templates.find(t=>t.id===ms?.template)?.label||ms?.template||'';
  el('summary','',ms?'Bound evidence & venue template · '+boundTpl+(ms.run_count>1?' · '+ms.run_count+' runs':''):'Bind reviewed evidence & choose venue template',box);

  if(!available.length){
   el('p','footnote','No reviewed experiment runs yet. Save a review under Evidence → Idea brief → Plan experiment → View runs first.',box);
   return;
  }
  const form=el('div','idea-form',null,box);
  const srcField=el('div','plan-field',null,form);
  const srcLabel=el('label','','Reviewed primary run (R1)',srcField);
  const srcSel=el('select',null,null,srcField);srcSel.id='manuscript-source';srcLabel.htmlFor=srcSel.id;
  for(const item of available){
   const opt=el('option','',item.question.slice(0,48)+' · v'+item.version+' · Run '+item.run_id.slice(0,8)+' (r'+item.revision+' · '+item.assessment.replace('_',' ')+')',srcSel);
   opt.value=sourceKey(item);
  }
  if(!available.some(x=>sourceKey(x)===state.bindSelection))state.bindSelection=sourceKey(available[0]);
  srcSel.value=state.bindSelection;srcSel.disabled=state.busy;
  srcSel.onchange=()=>{state.bindSelection=srcSel.value;state.bindExtras=[];changed();};

  const chosen=available.find(x=>sourceKey(x)===state.bindSelection)||available[0];
  if(chosen?.siblings?.length){
   const fs=el('fieldset','exhibit-measurements',null,form);
   el('legend','','Include additional runs from v'+chosen.version+' (optional · R2…)',fs);
   for(const sib of chosen.siblings){
    const row=el('label','exhibit-check',null,fs);
    const cb=el('input',null,null,row);cb.type='checkbox';cb.value=sib.id;
    const checked=state.bindExtras.includes(sib.id);
    cb.checked=checked;cb.disabled=state.busy||(!checked&&state.bindExtras.length>=8);
    cb.onchange=()=>{
     const next=new Set(state.bindExtras);
     if(cb.checked)next.add(sib.id);else next.delete(sib.id);
     state.bindExtras=chosen.siblings.map(s=>s.id).filter(id=>next.has(id));
     changed();
    };
    el('span','',(sib.status==='completed'?'Completed':'Failed')+' · '+sib.id.slice(0,8)+' · '+sib.summary.slice(0,80),row);
   }
  }

  const tplField=el('div','plan-field',null,form);
  const tplLabel=el('label','','Venue template',tplField);
  const tplSel=el('select',null,null,tplField);tplSel.id='manuscript-template';tplLabel.htmlFor=tplSel.id;
  for(const t of templates){
   const opt=el('option','',t.label,tplSel);opt.value=t.id;
  }
  tplSel.value=state.bindTemplate;tplSel.disabled=state.busy;
  tplSel.onchange=()=>{state.bindTemplate=tplSel.value;changed();};

  const acts=el('div','actions',null,form);
  const bindBtn=el('button','primary',ms?'Rebind / switch template':'Initialize manuscript',acts);
  bindBtn.type='button';bindBtn.id='manuscript-bind';bindBtn.disabled=state.busy||!chosen;
  bindBtn.onclick=()=>{
   run('manuscript_bind',{
    brief_id:chosen.brief_id,version:chosen.version,run_id:chosen.run_id,revision:chosen.revision,
    extra_run_ids:state.bindExtras,template:state.bindTemplate,
   },reply=>{
    state.draft=null;adoptServer(reply);state.note='Manuscript bound to reviewed evidence.';
   });
  };
 }

 function renderChips(parent,refs){
  if(!refs)return;
  const total=(refs.citations?.length||0)+(refs.measurements?.length||0)+(refs.exhibits?.length||0);
  if(!total)return;
  const box=el('details','manuscript-chips',null,parent);
  el('summary','','Quick-insert verified citations, measurements & figures ('+total+')',box);
  const groups=[
   ['Citations',refs.citations||[],c=>c.bibtex_key+' · '+c.title.slice(0,36)],
   ['Measurements',refs.measurements||[],m=>m.ref+' · '+m.name+': '+m.amount],
   ['Figures & tables',refs.exhibits||[],e=>e.ref+' · '+e.path],
  ];
  for(const [label,items,fmt] of groups){
   if(!items.length)continue;
   const row=el('div','manuscript-chip-row',null,box);
   el('span','footnote',label+':',row);
   for(const item of items){
    const b=el('button','quiet manuscript-chip',fmt(item),row);
    b.type='button';b.onclick=()=>insertIntoSection(item.insert);
   }
  }
 }

 function sectionAuditCounts(audit,heading){
  if(!audit?.sections?.length)return null;
  const key=heading.trim().toLowerCase();
  const match=audit.sections.find(s=>s.title.trim().toLowerCase()===key||(key==='abstract'&&s.title==='Manuscript'));
  if(!match)return null;
  const needs=match.claims.filter(c=>c.status!=='traced').length;
  return {total:match.claims.length,traced:match.claims.length-needs,needs};
 }

 function renderAuditDetails(parent,audit){
  if(!audit||(!audit.sections?.length&&!audit.figures?.length))return;
  const details=el('details','manuscript-audit-details',null,parent);
  el('summary','','Inspect claim & figure audit findings',details);
  const filter=el('label','audit-filter',null,details);
  const cb=el('input',null,null,filter);cb.type='checkbox';cb.checked=state.needsReviewOnly;
  cb.onchange=()=>{state.needsReviewOnly=cb.checked;changed();};
  el('span','','Needs review only',filter);
  const figs=(audit.figures||[]).filter(f=>!state.needsReviewOnly||f.status!=='matched');
  if(figs.length){
   const block=el('section','audit-section audit-figures',null,details);
   el('h4','','Figures in manuscript',block);
   const list=el('ul',null,null,block);
   for(const fig of figs){
    const li=el('li',null,null,list);
    el('strong','',(fig.status==='matched'?'Matched · ':'Missing · ')+fig.path,li);
    el('p','',fig.reason,li);
    if(fig.locator)el('p','footnote',fig.locator,li);
   }
  }
  for(const sec of audit.sections||[]){
   const claims=sec.claims.filter(c=>!state.needsReviewOnly||c.status!=='traced');
   if(!claims.length)continue;
   const block=el('section','audit-section',null,details);
   el('h4','',sec.title,block);
   for(const claim of claims){
    const art=el('article','audit-claim',null,block);
    art.dataset.status=claim.status==='traced'?'traced':'needs_review';
    el('h4','',claim.status==='traced'?'Traced':'Needs review',art);
    el('p','audit-sentence',claim.text,art);
    el('p','',claim.reason,art);
    if(claim.sources?.length){
     const ul=el('ul',null,null,art);
     for(const s of claim.sources){
      const li=el('li',null,null,ul);
      el('strong','',s.ref+' · '+s.label,li);
      el('p','audit-source-text',s.detail,li);
      if(s.locator)el('p','footnote',s.locator,li);
     }
    }
   }
  }
 }

 function render(container,{draftBlocked}){
  if(!state.data&&!state.loading&&!state.error)load();
  const keep=document.activeElement&&container.contains(document.activeElement)?{id:document.activeElement.id,start:document.activeElement.selectionStart,end:document.activeElement.selectionEnd}:null;
  container.replaceChildren();
  el('h2','visually-hidden','Manuscript Studio',container);
  if(state.loading&&!state.data){el('p','muted','Loading Manuscript Studio…',container);return;}
  if(state.error)el('p','error-text',state.error,container).setAttribute('role','alert');
  if(state.note)el('p','footnote manuscript-note',state.note,container).setAttribute('role','status');
  if(!state.data){
   const retry=el('button','link-button','Retry loading Manuscript Studio',container);retry.type='button';retry.onclick=load;
   return;
  }

  renderBindings(container,state.data);
  const ms=state.data.manuscript,d=state.draft;
  if(!ms||!d)return;

  const dirty=isDirty();
  const sug=state.data.suggestion||{status:'idle'};
  const sugRunning=sug.status==='running';
  const sugKey=sug.section_id+':'+sug.manuscript_revision+':'+(sug.body?.length||0);

  renderAuditSummary(container,state.data.audit);

  const actions=el('div','actions manuscript-actions',null,container);
  const saveBtn=el('button','primary','Save manuscript',actions);
  saveBtn.type='button';saveBtn.id='manuscript-save';saveBtn.disabled=state.busy||!dirty||!d.title.trim();
  saveBtn.onclick=()=>{
   const authors=d.authors.split(',').map(x=>x.trim()).filter(Boolean);
   run('manuscript_save',{
    revision:ms.revision,template:d.template,title:d.title,authors,sections:d.sections,
   },reply=>{
    state.draft=null;adoptServer(reply);state.note='Manuscript saved and audited.';
   });
  };
  const exportBtn=el('button','','Export submission bundle (.zip)',actions);
  exportBtn.type='button';exportBtn.id='manuscript-export';exportBtn.disabled=state.busy||dirty;
  exportBtn.onclick=()=>{
   run('manuscript_export_bundle',{revision:ms.revision},reply=>{
    if(reply.saved)state.note='Saved submission bundle ('+reply.entry_file+').';
    else state.note='Submission bundle export cancelled.';
   });
  };
  const reloadBtn=el('button','quiet','Reload',actions);
  reloadBtn.type='button';reloadBtn.id='manuscript-reload';reloadBtn.disabled=state.busy||state.loading;
  reloadBtn.onclick=load;

  const meta=el('div','idea-form manuscript-meta',null,container);
  const tf=el('div','plan-field',null,meta);
  const tl=el('label','','Paper title',tf);
  const ti=el('input',null,null,tf);ti.id='manuscript-title';tl.htmlFor=ti.id;ti.value=d.title;ti.maxLength=500;ti.disabled=state.busy;
  ti.oninput=()=>{d.title=ti.value;saveBtn.disabled=state.busy||!isDirty()||!d.title.trim();exportBtn.disabled=state.busy||isDirty();};
  const af=el('div','plan-field',null,meta);
  const al=el('label','','Authors (comma-separated)',af);
  const ai=el('input',null,null,af);ai.id='manuscript-authors';al.htmlFor=ai.id;ai.value=d.authors;ai.placeholder='Ada Lovelace, Grace Hopper';ai.disabled=state.busy;
  ai.oninput=()=>{d.authors=ai.value;saveBtn.disabled=state.busy||!isDirty()||!d.title.trim();exportBtn.disabled=state.busy||isDirty();};

  renderChips(container,state.data.refs);

  if(sugRunning){
   el('p','notice','Assistant is drafting the selected section in the conversation. Reload when the turn finishes.',container).setAttribute('role','status');
  }else if(sug.status==='failed'&&sug.error){
   el('p','error-text','Assistant draft failed: '+sug.error,container).setAttribute('role','alert');
  }

  for(const sec of d.sections){
   const card=el('section','manuscript-section',null,container);
   const head=el('div','manuscript-section-head',null,card);
   el('h3','',sec.heading,head);
   const counts=sectionAuditCounts(state.data.audit,sec.heading);
   if(counts){
    el('span','footnote',counts.traced+'/'+counts.total+' traced'+(counts.needs?' · '+counts.needs+' needs review':''),head);
   }
   const area=el('textarea','manuscript-body',null,card);
   area.id='manuscript-sec-'+sec.id;area.rows=sec.id==='abstract'?4:7;area.value=sec.body;area.disabled=state.busy;
   area.placeholder='Write '+sec.heading+' here, or click a verified chip above, or draft with the assistant…';
   area.onfocus=()=>{state.activeSectionId=sec.id;};
   area.oninput=()=>{sec.body=area.value;saveBtn.disabled=state.busy||!isDirty()||!d.title.trim();exportBtn.disabled=state.busy||isDirty();};

   const secActs=el('div','actions',null,card);
   const draftBtn=el('button','quiet','Draft with assistant',secActs);
   draftBtn.type='button';draftBtn.id='manuscript-draft-'+sec.id;
   draftBtn.disabled=state.busy||dirty||sugRunning||!!draftBlocked;
   if(draftBlocked)draftBtn.title=draftBlocked;
   draftBtn.onclick=()=>{
    run('manuscript_section_suggest',{revision:ms.revision,section_id:sec.id,mode:'draft'},reply=>{
     state.data.suggestion=reply.suggestion;state.note='Requested assistant draft for '+sec.heading+'.';
    });
   };
   if(counts&&counts.needs>0&&sec.body.trim()){
    const revBtn=el('button','quiet','Revise flagged claims',secActs);
    revBtn.type='button';revBtn.id='manuscript-revise-'+sec.id;
    revBtn.disabled=state.busy||dirty||sugRunning||!!draftBlocked;
    revBtn.onclick=()=>{
     run('manuscript_section_suggest',{revision:ms.revision,section_id:sec.id,mode:'revise'},reply=>{
      state.data.suggestion=reply.suggestion;state.note='Requested claim revision for '+sec.heading+'.';
     });
    };
   }

   if(sug.status==='completed'&&sug.section_id===sec.id&&sug.body&&state.dismissedSuggestionKey!==sugKey){
    const preview=el('div','manuscript-suggestion',null,card);
    const ssum=sug.audit_summary;
    const label=ssum?'Proposed section ('+ssum.traced+' traced · '+ssum.needs_review+' needs review)':'Proposed section';
    el('strong','',label,preview);
    el('pre','history-text',sug.body,preview);
    const pActs=el('div','actions',null,preview);
    const adopt=el('button','primary','Adopt section',pActs);adopt.type='button';adopt.id='manuscript-adopt-'+sec.id;
    adopt.onclick=()=>{sec.body=sug.body;state.dismissedSuggestionKey=sugKey;changed();};
    const discard=el('button','quiet','Discard',pActs);discard.type='button';
    discard.onclick=()=>{state.dismissedSuggestionKey=sugKey;changed();};
   }
  }

  renderAuditDetails(container,state.data.audit);

  if(keep?.id){
   const again=document.getElementById(keep.id);
   if(again){again.focus();if(keep.start!=null&&again.setSelectionRange)try{again.setSelectionRange(keep.start,keep.end??keep.start);}catch{}}
  }
 }

 return {render,load,isRunning:()=>state.data?.suggestion?.status==='running'};
}

window.glossatorManuscript={create};
})();
