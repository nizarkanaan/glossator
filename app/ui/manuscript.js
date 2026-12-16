/* In-app Manuscript Studio (docs/design/specs/2026-12-03-manuscript-studio-design.md):
   bind reviewed evidence, pick a venue template, edit sections with verified quick-insert chips,
   draft/revise sections via read-only Orchestrator turns, audit live, and export a submission bundle ZIP. */
(()=>{
const el=(tag,cls,text,parent)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);if(parent)parent.append(e);return e;};
const clone=v=>JSON.parse(JSON.stringify(v));

function create({request,changed}){
 const state={
  data:null,loading:false,busy:false,error:'',note:'',
  draft:null,activeSectionId:'',subview:'draft',
  bindSelection:'',bindTemplate:'neurips_latex',bindExtras:[],
  setupOpen:true,needsReviewOnly:false,dismissedSuggestionKey:'',
  newReviewer:'Reviewer 1',newComment:'',rebuttalEdits:{},dismissedRebuttalKey:'',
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

 function renderBindings(parent,data,onOpenEvidence){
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
   el('p','footnote','No reviewed experiment runs yet. To draft a manuscript here, first go to Evidence → Develop research ideas → Plan experiment → View runs and save a review of an imported run.',box);
   if(onOpenEvidence){
    const go=el('button','quiet','Go to Evidence',box);go.type='button';go.onclick=onOpenEvidence;
   }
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

 const REC_LABELS={accept:'Accept',weak_accept:'Weak accept',borderline:'Borderline',weak_reject:'Weak reject',reject:'Reject'};
 const SCORE_LABELS={
  soundness:'Soundness',
  novelty_vs_corpus:'Novelty vs. Corpus',
  protocol_fidelity:'Protocol fidelity',
  baselines_and_ablation:'Baselines & ablations',
 };
 const providerLabel=p=>p==='claude'?'Claude':p==='codex'?'Codex':(p||'Rival provider');

 function renderReferee(parent,data,ms,dirty,draftBlocked){
  const ref=data.referee||{status:'idle'};
  const running=ref.status==='running';
  const sec=el('section','manuscript-review',null,parent);
  const head=el('div','manuscript-section-head',null,sec);
  el('h3','','Rival-Provider Referee Report',head);
  el('span','footnote','Reviewer provider: '+providerLabel(ref.provider||data.rival_provider),head);
  const acts=el('div','actions',null,sec);
  const runBtn=el('button','primary','Run rival referee report',acts);
  runBtn.type='button';runBtn.id='manuscript-referee-run';
  runBtn.disabled=state.busy||dirty||running||!!draftBlocked;
  if(dirty)runBtn.title='Save your manuscript edits before running peer review.';
  else if(draftBlocked)runBtn.title=draftBlocked;
  runBtn.onclick=()=>{
   run('manuscript_referee_start',{revision:ms.revision},reply=>{
    state.data.referee=reply.referee;
    state.note='Started rival referee review with '+providerLabel(reply.referee?.provider||data.rival_provider)+'.';
   });
  };
  const reloadBtn=el('button','quiet','Reload',acts);
  reloadBtn.type='button';reloadBtn.disabled=state.busy||state.loading;reloadBtn.onclick=load;

  if(running){
   el('p','notice','Rival reviewer ('+providerLabel(ref.provider)+') is evaluating your manuscript against the evidence packet and Corpus. Reload when the turn finishes.',sec).setAttribute('role','status');
   return;
  }
  if(ref.status==='failed'&&ref.error){
   el('p','error-text','Referee review failed: '+ref.error,sec).setAttribute('role','alert');
  }
  if(ref.status!=='completed'||!ref.report){
   el('p','muted','Run a pre-submission referee report with a rival model to stress-test soundness, novelty against your Corpus, protocol fidelity, and missing baselines.',sec);
   return;
  }
  const rep=ref.report;
  const banner=el('div','manuscript-audit-bar',null,sec);
  const recText=REC_LABELS[rep.overall_recommendation]||rep.overall_recommendation;
  el('strong','','Recommendation: '+recText,banner);
  const metaText='Reviewed by '+providerLabel(ref.provider)+(ref.manuscript_revision!=null?' on revision '+ref.manuscript_revision:'')
   +(ref.manuscript_revision!=null&&ref.manuscript_revision!==ms.revision?' (draft has newer edits)':'');
  el('span','footnote',metaText,banner);
  el('p','manuscript-referee-summary',rep.summary,sec);

  const grid=el('div','referee-scores',null,sec);
  for(const axis of Object.keys(SCORE_LABELS)){
   const entry=(rep.scores||{})[axis];
   if(!entry)continue;
   const card=el('div','referee-score-card',null,grid);
   const top=el('div','manuscript-section-head',null,card);
   el('strong','',SCORE_LABELS[axis],top);
   el('span','badge',entry.score+' / 5',top);
   el('p','footnote',entry.rationale,card);
  }

  const list=el('div','referee-critiques',null,sec);
  el('h4','','Critiques ('+(rep.critiques||[]).length+')',list);
  for(const c of rep.critiques||[]){
   const item=el('article','referee-critique is-'+c.severity,null,list);
   const top=el('div','manuscript-section-head',null,item);
   el('strong','',c.id+' · '+c.target_section,top);
   el('span','badge',c.severity,top);
   if(c.reference)el('p','footnote','Ref: '+c.reference,item);
   el('p','',c.comment,item);
   if(c.suggestion)el('p','footnote','Suggestion: '+c.suggestion,item);
   const cActs=el('div','actions',null,item);
   const targetSec=(state.draft?.sections||[]).find(s=>s.heading.toLowerCase()===String(c.target_section||'').toLowerCase());
   if(targetSec){
    const jump=el('button','quiet','Go to '+targetSec.heading,cActs);jump.type='button';
    jump.onclick=()=>{state.subview='draft';state.activeSectionId=targetSec.id;changed();requestAnimationFrame(()=>document.getElementById('manuscript-sec-'+targetSec.id)?.focus());};
   }
   const toReb=el('button','quiet','Copy to Rebuttal',cActs);toReb.type='button';toReb.disabled=state.busy;
   toReb.onclick=()=>{
    const reviewer='Rival Referee ('+providerLabel(ref.provider)+')';
    const comment='['+c.id+' · '+c.target_section+'] '+c.comment+(c.suggestion?'\nSuggestion: '+c.suggestion:'');
    run('manuscript_rebuttal_save',{reviewer,comment,response:''},reply=>{
     state.data.rebuttals=reply.rebuttals;state.subview='rebuttal';state.note='Copied '+c.id+' into the Rebuttal Studio.';
    });
   };
  }
 }

 function renderRebuttal(parent,data,ms,draftBlocked){
  const items=(data.rebuttals?.items)||[];
  const rd=data.rebuttal_draft||{status:'idle'};
  const rdRunning=rd.status==='running';
  const rdKey=rd.item_id+':'+(rd.response?.length||0);

  const sec=el('section','manuscript-rebuttal',null,parent);
  const head=el('div','manuscript-section-head',null,sec);
  el('h3','','Rebuttal Studio',head);
  const topActs=el('div','actions',null,head);
  const expBtn=el('button','','Export rebuttal (.md)',topActs);
  expBtn.type='button';expBtn.id='rebuttal-export';expBtn.disabled=state.busy||!items.length;
  expBtn.onclick=()=>{
   run('manuscript_rebuttal_export',{},reply=>{
    if(reply.saved)state.note='Saved rebuttal letter ('+reply.items+' item'+(reply.items===1?'':'s')+').';
    else state.note='Rebuttal export cancelled.';
   });
  };

  const form=el('div','idea-form rebuttal-add-form',null,sec);
  const rf=el('div','plan-field',null,form);
  const rl=el('label','','Reviewer label',rf);
  const ri=el('input',null,null,rf);ri.id='rebuttal-new-reviewer';rl.htmlFor=ri.id;ri.value=state.newReviewer;ri.maxLength=120;ri.disabled=state.busy;
  ri.oninput=()=>{state.newReviewer=ri.value;};
  const cf=el('div','plan-field',null,form);
  const cl=el('label','','Referee comment',cf);
  const ci=el('textarea',null,null,cf);ci.id='rebuttal-new-comment';cl.htmlFor=ci.id;ci.rows=3;ci.value=state.newComment;ci.disabled=state.busy;
  ci.placeholder='Paste a referee comment or question here…';
  ci.oninput=()=>{state.newComment=ci.value;};
  const addActs=el('div','actions',null,form);
  const addBtn=el('button','primary','Add referee comment',addActs);addBtn.type='button';addBtn.id='rebuttal-add';
  addBtn.disabled=state.busy;
  addBtn.onclick=()=>{
   run('manuscript_rebuttal_save',{reviewer:state.newReviewer,comment:state.newComment,response:''},reply=>{
    state.data.rebuttals=reply.rebuttals;state.newComment='';state.note='Added referee comment.';
   });
  };

  if(rdRunning){
   el('p','notice','Assistant is drafting an audited rebuttal response. Reload when the turn finishes.',sec).setAttribute('role','status');
  }else if(rd.status==='failed'&&rd.error){
   el('p','error-text','Rebuttal draft failed: '+rd.error,sec).setAttribute('role','alert');
  }

  if(!items.length){
   el('p','muted','Paste referee comments above (or copy critiques from your Referee Report) to draft and deterministically audit point-by-point responses.',sec);
   return;
  }

  for(const item of items){
   const card=el('article','rebuttal-card',null,sec);
   const cHead=el('div','manuscript-section-head',null,card);
   el('strong','',item.reviewer,cHead);
   const metaRow=el('div','actions',null,cHead);
   const sum=item.audit?.summary;
   if(sum&&sum.total_claims){
    el('span','footnote',sum.traced+' traced · '+sum.needs_review+' needs review',metaRow);
   }
   const st=el('select',null,null,metaRow);st.setAttribute('aria-label','Status for '+item.reviewer);st.disabled=state.busy;
   for(const s of ['open','drafted','resolved']){const o=el('option','',s,st);o.value=s;o.selected=item.status===s;}
   st.onchange=()=>{
    const text=state.rebuttalEdits[item.id]??item.response??'';
    run('manuscript_rebuttal_save',{item_id:item.id,reviewer:item.reviewer,comment:item.comment,response:text,status:st.value},reply=>{
     state.data.rebuttals=reply.rebuttals;delete state.rebuttalEdits[item.id];state.note='Updated rebuttal status.';
    });
   };
   const del=el('button','link-button','Delete',metaRow);del.type='button';del.disabled=state.busy;
   del.onclick=()=>{
    run('manuscript_rebuttal_delete',{item_id:item.id},reply=>{
     state.data.rebuttals=reply.rebuttals;delete state.rebuttalEdits[item.id];state.note='Removed rebuttal item.';
    });
   };

   el('blockquote','rebuttal-quote',item.comment,card);
   const curText=state.rebuttalEdits[item.id]??item.response??'';
   const respArea=el('textarea','manuscript-body',null,card);
   respArea.id='rebuttal-resp-'+item.id;respArea.rows=4;respArea.value=curText;respArea.disabled=state.busy;
   respArea.placeholder='Write your evidence-backed response using [E#], [M#], [R1.M1] tags…';
   respArea.oninput=()=>{state.rebuttalEdits[item.id]=respArea.value;};

   const rActs=el('div','actions',null,card);
   const saveR=el('button','primary','Save & audit response',rActs);saveR.type='button';saveR.id='rebuttal-save-'+item.id;
   saveR.disabled=state.busy;
   saveR.onclick=()=>{
    const text=state.rebuttalEdits[item.id]??item.response??'';
    run('manuscript_rebuttal_save',{item_id:item.id,reviewer:item.reviewer,comment:item.comment,response:text,status:text.trim()?'drafted':'open'},reply=>{
     state.data.rebuttals=reply.rebuttals;delete state.rebuttalEdits[item.id];state.note='Saved and audited rebuttal response.';
    });
   };
   const draftR=el('button','quiet','Draft with assistant',rActs);draftR.type='button';draftR.id='rebuttal-draft-'+item.id;
   draftR.disabled=state.busy||rdRunning||!!draftBlocked;
   if(draftBlocked)draftR.title=draftBlocked;
   draftR.onclick=()=>{
    run('manuscript_rebuttal_draft',{item_id:item.id},reply=>{
     state.data.rebuttal_draft=reply.rebuttal_draft;state.note='Requested audited rebuttal draft.';
    });
   };

   if(rd.status==='completed'&&rd.item_id===item.id&&rd.response&&state.dismissedRebuttalKey!==rdKey){
    const prev=el('div','manuscript-suggestion',null,card);
    const pSum=rd.audit_summary;
    el('strong','',pSum?'Proposed rebuttal ('+pSum.traced+' traced · '+pSum.needs_review+' needs review)':'Proposed rebuttal',prev);
    el('pre','history-text',rd.response,prev);
    const pActs=el('div','actions',null,prev);
    const adopt=el('button','primary','Adopt & audit',pActs);adopt.type='button';adopt.id='rebuttal-adopt-'+item.id;
    adopt.onclick=()=>{
     state.dismissedRebuttalKey=rdKey;
     run('manuscript_rebuttal_save',{item_id:item.id,reviewer:item.reviewer,comment:item.comment,response:rd.response,status:'drafted'},reply=>{
      state.data.rebuttals=reply.rebuttals;delete state.rebuttalEdits[item.id];state.note='Adopted and audited rebuttal response.';
     });
    };
    const disc=el('button','quiet','Discard',pActs);disc.type='button';
    disc.onclick=()=>{state.dismissedRebuttalKey=rdKey;changed();};
   }

   if(item.audit?.sections?.length){
    const flagged=[];
    for(const s of item.audit.sections)for(const cl of s.claims||[])if(cl.status!=='traced')flagged.push(cl);
    if(flagged.length){
     const ul=el('ul','rebuttal-flags',null,card);
     for(const cl of flagged){
      const li=el('li','footnote',null,ul);
      el('strong','','Needs review: ',li);
      li.append(document.createTextNode(cl.text+' — '+cl.reason));
     }
    }
   }
  }
 }

 function render(container,{draftBlocked,onOpenEvidence}){
  if(!state.data&&!state.loading&&!state.error)load();
  const keep=document.activeElement&&container.contains(document.activeElement)?{id:document.activeElement.id,start:document.activeElement.selectionStart,end:document.activeElement.selectionEnd}:null;
  container.replaceChildren();
  el('h2','visually-hidden','Manuscript Studio',container);
  el('p','tab-guide footnote','Draft a venue-formatted paper (LaTeX or Markdown) grounded in reviewed experiment runs, with deterministic claim and figure checks before export.',container);
  if(state.loading&&!state.data){el('p','muted','Loading Manuscript Studio…',container);return;}
  if(state.error)el('p','error-text',state.error,container).setAttribute('role','alert');
  if(state.note)el('p','footnote manuscript-note',state.note,container).setAttribute('role','status');
  if(!state.data){
   const retry=el('button','link-button','Retry loading Manuscript Studio',container);retry.type='button';retry.onclick=load;
   return;
  }

  renderBindings(container,state.data,onOpenEvidence);
  const ms=state.data.manuscript,d=state.draft;
  if(!ms||!d)return;

  const dirty=isDirty();
  const rebCount=(state.data.rebuttals?.items||[]).length;
  const subnav=el('div','manuscript-subnav',null,container);subnav.setAttribute('role','group');subnav.setAttribute('aria-label','Manuscript Studio views');
  for(const [k,label] of [['draft','Draft'],['referee','Referee Report'],['rebuttal',rebCount?'Rebuttal ('+rebCount+')':'Rebuttal']]){
   const b=el('button','',label,subnav);b.type='button';b.id='manuscript-view-'+k;
   b.setAttribute('aria-pressed',String(state.subview===k));
   b.onclick=()=>{state.subview=k;changed();};
  }

  if(state.subview==='referee'){
   renderReferee(container,state.data,ms,dirty,draftBlocked);
   return;
  }
  if(state.subview==='rebuttal'){
   renderRebuttal(container,state.data,ms,draftBlocked);
   return;
  }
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

 return {
  render,
  load,
  isRunning:()=>state.data?.suggestion?.status==='running'||state.data?.referee?.status==='running'||state.data?.rebuttal_draft?.status==='running',
 };
}

window.glossatorManuscript={create};
})();
