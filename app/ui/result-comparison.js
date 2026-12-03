/* A researcher interprets one imported attempt against the plan that was frozen for it. */
(()=>{
const assessments={supported:'Supported',mixed:'Mixed',not_supported:'Not supported',inconclusive:'Inconclusive'};
const decisions={advance:'Advance',narrow:'Narrow',repeat:'Repeat',stop:'Stop'};
const fields=['assessment','decision','reason','uncertainty','deviations'];
const values=review=>Object.fromEntries(fields.map(key=>[key,review?.[key]??'']));
const equal=(left,right)=>fields.every(key=>left[key]===right[key]);
const formatSize=bytes=>bytes>=1024*1024?(bytes/(1024*1024)).toFixed(1)+' MiB':bytes>=1024?(bytes/1024).toFixed(1)+' KiB':bytes+' B';
const metricLabel=(metric,index)=>'M'+(index+1)+' · '+metric.name+' · '+metric.value+(metric.unit?' '+metric.unit:'')+' · '+metric.output;

function create({add,button,request,work,changed,measurements}){
 const editors=new Map();
 let openKey='';
 function adopt(state,latest){
  state.base=values(latest);state.draft=values(latest);state.revision=latest?.revision??0;state.conflict=false;
 }
 function receive(state,view,saved){
  const latest=view.reviews[view.reviews.length-1];
  if(saved||!state.view||equal(state.draft,state.base)||equal(state.draft,values(latest)))adopt(state,latest);
  else state.conflict=state.revision!==(latest?.revision??0);
  state.view=view;state.needsReload=false;
 }
 function send(state,method,params){
  state.error='';state.notice='';
  work(method,async()=>{
   try{
    const view=await request(method,params);
    let exhibits=state.exhibits||[];
    if(method==='experiment_result_get'){
     try{exhibits=(await request('experiment_exhibit_list',params)).exhibits||[];}
     catch{exhibits=state.exhibits||[];}
    }
    return {view,exhibits};
   }
   catch(error){return {error:error.message||'Could not load or save the review.'};}
  },reply=>{
   if(reply.error){
    state.error=reply.error;
    state.needsReload=true;
    return;
   }
   const saved=method==='experiment_result_save';
   state.exhibits=reply.exhibits;
   receive(state,reply.view,saved);
   if(saved)state.notice='Review saved.';
  });
 }
 function exhibitAction(state,method,params,onSuccess){
  state.error='';state.notice='';
  work(method,async()=>{
   try{return await request(method,params);}
   catch(error){return {error:error.message||'Could not update figures and tables.'};}
  },reply=>{
   if(reply.error){state.error=reply.error;return;}
   if(reply.cancelled){state.notice='File selection cancelled.';return;}
   state.exhibits=reply.exhibits||[];
   onSuccess(reply);
  });
 }
 function exportPacket(state,target){
  state.error='';state.notice='';
  const extra=state.extraRunIds&&state.extraRunIds.length?[...state.extraRunIds]:null;
  const params=extra?{...target,revision:state.revision,extra_run_ids:extra}:{...target,revision:state.revision};
  work('writing_packet_export',async()=>{
   try{return await request('writing_packet_export',params);}
   catch(error){
    const message=error.message||'Could not export the writing packet.';
    // A newer saved review may have invalidated the selected revision while this view was open.
    try{return {error:message,current:await request('experiment_result_get',target)};}
    catch{return {error:message};}
   }
  },reply=>{
   if(reply.error){
    if(reply.current)receive(state,reply.current,false);
    else state.needsReload=true;
    state.error=reply.error;return;
   }
   state.notice=reply.saved?'Writing packet exported.':'Export cancelled.';
  });
 }
 function comparison(parent,view){
  const grid=add(parent,'div',null,'result-pair');
  const prediction=add(grid,'section');
  add(prediction,'h6','Frozen prediction · Version '+view.protocol.version);
  add(prediction,'p',view.protocol.fields.prediction,'idea-text');
  const rules=add(prediction,'dl',null,'plan-values');
  add(rules,'dt','Measurement and success criterion');add(rules,'dd',view.protocol.fields.measurement,'idea-text');
  add(rules,'dt','Stopping rule');add(rules,'dd',view.protocol.fields.stopping_rule,'idea-text');

  const observed=add(grid,'section');
  add(observed,'h6','Observed result');
  add(observed,'p','Run '+view.run.id,'footnote');
  add(observed,'p',view.run.summary,'idea-text');
  if(view.run.measurements.length){
   measurements(observed,view.run.measurements);
  }else{
   add(observed,'p','No measurements were reported for this attempt.','footnote');
   if(view.run.outputs.length){
    const list=add(observed,'ul');
    for(const output of view.run.outputs)add(list,'li',output);
   }
  }
 }
 function history(parent,reviews){
  if(!reviews.length)return;
  const section=add(parent,'section',null,'result-reviews');
  add(section,'h6','Saved reviews');
  // Latest decision stays visible. Older decisions remain available below it.
  for(const review of [...reviews].reverse()){
   const latest=review===reviews[reviews.length-1];
   const item=add(section,latest?'article':'details',null,'result-review');
   const title='Review '+review.revision+' · '+assessments[review.assessment]+' · '+decisions[review.decision];
   add(item,latest?'strong':'summary',title);
   const timestamp=add(item,'time',new Date(review.created_at).toLocaleString([],{dateStyle:'medium',timeStyle:'short'}),'footnote');
   timestamp.dateTime=review.created_at;
   add(item,'p',review.reason,'idea-text');
   if(review.uncertainty||review.deviations){
    const notes=add(item,'dl',null,'plan-values');
    for(const [key,label] of [['uncertainty','Uncertainty'],['deviations','Protocol deviations']]){
     if(review[key]){add(notes,'dt',label);add(notes,'dd',review[key],'idea-text');}
    }
   }
  }
 }
 function exhibitForm(parent,items,draft,idPrefix,busy,submitLabel,onSubmit,onCancel){
  const form=add(parent,'div',null,'idea-form exhibit-form');
  const group=add(form,'fieldset',null,'exhibit-measurements');
  add(group,'legend','Link to measurements');
  let submit=null;
  function update(){
   if(submit)submit.disabled=busy||!draft.caption.trim()||!draft.measurements.length;
  }
  items.forEach((metric,index)=>{
   const ref='M'+(index+1);
   const row=add(group,'label',null,'exhibit-check');
   const box=add(row,'input');box.type='checkbox';box.value=ref;box.id=idPrefix+'-'+ref;
   box.checked=draft.measurements.includes(ref);box.disabled=busy;
   box.onchange=()=>{
    if(box.checked){if(!draft.measurements.includes(ref))draft.measurements.push(ref);}
    else draft.measurements=draft.measurements.filter(x=>x!==ref);
    draft.measurements.sort((a,b)=>Number(a.slice(1))-Number(b.slice(1)));
    update();
   };
   add(row,'span',metricLabel(metric,index));
  });
  const field=add(form,'div',null,'plan-field');
  const label=add(field,'label','Caption');
  const input=add(field,'textarea');
  input.id=idPrefix+'-caption';label.htmlFor=input.id;input.maxLength=4000;input.rows=3;
  input.placeholder='Describe what the figure or table shows, the methods compared, and the evaluation setting.';
  input.value=draft.caption;input.disabled=busy;input.required=true;
  input.oninput=()=>{draft.caption=input.value;update();};
  const actions=add(form,'div',null,'actions');
  submit=button(actions,idPrefix+'-submit',submitLabel,onSubmit,'primary');
  button(actions,idPrefix+'-cancel','Cancel',onCancel,'quiet').disabled=busy;
  update();
 }
 function exhibitsSection(parent,state,target,key,busy){
  const section=add(parent,'section',null,'result-exhibits');
  add(section,'h6','Figures and tables');
  const items=state.view.run.measurements||[];
  if(!items.length){
   add(section,'p','Figures and tables can be attached to runs that report measurements.','footnote');
   return;
  }
  add(section,'p','Attach a figure (PNG, PDF, SVG, JPEG) or table (CSV, TSV, TeX, Markdown) and link its caption to the measurements behind it. Attached files travel inside the exported writing packet.','footnote');
  const exhibits=state.exhibits||[];
  if(exhibits.length){
   const list=add(section,'ul',null,'exhibit-list');
   for(const exhibit of exhibits){
    const row=add(list,'li',null,'exhibit-item');
    const head=add(row,'div',null,'exhibit-head');
    add(head,'strong',exhibit.ref+' · '+exhibit.filename);
    add(head,'span',(exhibit.kind==='figure'?'Figure':'Table')+' · '+formatSize(exhibit.bytes),'footnote');
    if(state.editingExhibit?.id===exhibit.id){
     exhibitForm(row,items,state.editingExhibit,'exhibit-edit-'+key+'-'+exhibit.id,busy,'Save changes',()=>{
      const draft=state.editingExhibit;
      exhibitAction(state,'experiment_exhibit_update',
       {...target,exhibit_id:exhibit.id,caption:draft.caption,measurements:draft.measurements},
       ()=>{state.editingExhibit=null;state.notice='Figure or table updated.';});
     },()=>{state.editingExhibit=null;changed();});
    }else{
     add(row,'p',exhibit.caption,'idea-text');
     const links=add(row,'ul',null,'exhibit-links');
     for(const ref of exhibit.measurements){
      const idx=Number(ref.slice(1))-1;
      const metric=items[idx];
      add(links,'li',metric?metricLabel(metric,idx):ref,'footnote');
     }
     const actions=add(row,'div',null,'actions');
     button(actions,'exhibit-edit-'+key+'-'+exhibit.id,'Edit',()=>{
      state.editingExhibit={id:exhibit.id,caption:exhibit.caption,measurements:[...exhibit.measurements]};
      changed();
     },'quiet').disabled=busy;
     button(actions,'exhibit-remove-'+key+'-'+exhibit.id,'Remove',()=>{
      exhibitAction(state,'experiment_exhibit_remove',{...target,exhibit_id:exhibit.id},()=>{
       if(state.editingExhibit?.id===exhibit.id)state.editingExhibit=null;
       state.notice='Figure or table removed.';
      });
     },'quiet').disabled=busy;
    }
   }
  }
  if(state.exhibitOpen){
   exhibitForm(section,items,state.exhibitDraft,'exhibit-add-'+key,busy,'Choose file and attach',()=>{
    const draft=state.exhibitDraft;
    exhibitAction(state,'experiment_exhibit_add',
     {...target,caption:draft.caption,measurements:draft.measurements},
     ()=>{
      state.exhibitOpen=false;state.exhibitDraft=null;state.notice='Figure or table attached.';
     });
   },()=>{state.exhibitOpen=false;state.exhibitDraft=null;changed();});
  }else{
   const openBtn=button(section,'exhibit-open-'+key,'Add figure or table',()=>{
    state.exhibitOpen=true;
    state.exhibitDraft={caption:'',measurements:items.length===1?['M1']:[]};
    changed();
   });
   openBtn.disabled=busy||exhibits.length>=12;
  }
 }
 function editor(parent,state,target,key,busy,packet){
  const form=add(parent,'section',null,'idea-form result-form');
  add(form,'h6',state.view.reviews.length?'Revise your review':'Your review');
  function update(){
   const d=state.draft;
   const hasEdits=!equal(d,state.base);
   save.disabled=busy||state.conflict||!d.assessment||!d.decision||!d.reason.trim()||!hasEdits;
   if(packet)packet.disabled=busy||state.conflict||state.needsReload||hasEdits;
  }
  function control(name,label,options){
   const field=add(form,'div',null,'plan-field');
   const caption=add(field,'label',label);
   const input=add(field,options?'select':'textarea');
   input.id='review-'+key+'-'+name;caption.htmlFor=input.id;
   if(options){
    add(input,'option','Choose an '+(name==='assessment'?'assessment':'action')).value='';
    for(const [value,text] of Object.entries(options))add(input,'option',text).value=value;
   }else input.maxLength=4000;
   input.value=state.draft[name];input.disabled=busy;input.required=['assessment','decision','reason'].includes(name);
   input[options?'onchange':'oninput']=()=>{state.draft[name]=input.value;update();};
  }
  control('assessment','Assessment',assessments);
  control('decision','Decision',decisions);
  control('reason','Reason');
  control('uncertainty','Uncertainty (optional)');
  control('deviations','Protocol deviations (optional)');
  if(state.conflict){
   add(form,'p','A newer review was saved while you were editing. Read it above before choosing which edits to use.','notice');
   const choices=add(form,'div',null,'actions');
   const latest=state.view.reviews[state.view.reviews.length-1];
   button(choices,null,'Use latest review',()=>{adopt(state,latest);changed();}).disabled=busy;
   button(choices,null,'Keep my review edits',()=>{
    state.base=values(latest);state.revision=latest.revision;state.conflict=false;changed();
   }).disabled=busy;
  }
  const save=button(form,'review-save-'+key,'Save review',()=>{
   send(state,'experiment_result_save',{...target,revision:state.revision,...state.draft});
  },'primary');
  update();
 }
 function extraRunsPicker(parent,state,siblings,key,busy){
  if(!siblings.length)return;
  const chosen=state.extraRunIds||[];
  const details=add(parent,'details',null,'packet-runs');
  details.id='packet-runs-'+key;
  if(state.extraRunsOpen)details.open=true;
  details.ontoggle=()=>{state.extraRunsOpen=details.open;};
  add(details,'summary',chosen.length?'Include additional runs ('+chosen.length+' selected)':'Include additional runs (optional)');
  const group=add(details,'fieldset',null,'exhibit-measurements');
  add(group,'legend','Bundle extra runs from this protocol version (ablations, retries, or failed controls) under namespaced IDs (R1, R2, …)');
  for(const sibling of siblings){
   const row=add(group,'label',null,'exhibit-check');
   const box=add(row,'input');box.type='checkbox';box.value=sibling.id;box.id='packet-extra-'+key+'-'+sibling.id.slice(0,8);
   const checked=chosen.includes(sibling.id);
   box.checked=checked;
   box.disabled=busy||(!checked&&chosen.length>=8);
   box.onchange=()=>{
    const next=new Set(state.extraRunIds||[]);
    if(box.checked)next.add(sibling.id);else next.delete(sibling.id);
    state.extraRunIds=siblings.map(r=>r.id).filter(id=>next.has(id));
    changed();
   };
   const excerpt=sibling.summary.length>90?sibling.summary.slice(0,89).trimEnd()+'…':sibling.summary;
   const status=sibling.status==='completed'?'Completed':'Failed';
   add(row,'span',status+' · '+sibling.id.slice(0,8)+' · '+excerpt);
  }
 }
 function render(parent,target,busy,versionRuns=[]){
  const key=target.version+'-'+target.run_id;
  const open=openKey===key;
  const toggle=button(parent,'compare-'+key,open?'Hide comparison':'Compare prediction with results',()=>{
   if(open){openKey='';changed();return;}
   openKey=key;
   if(!editors.has(key))editors.set(key,{});
   send(editors.get(key),'experiment_result_get',target);
  });
  toggle.disabled=busy;toggle.setAttribute('aria-expanded',String(open));
  const panel=add(parent,'section',null,'result-comparison');panel.id='comparison-'+key;
  toggle.setAttribute('aria-controls',panel.id);panel.hidden=!open;
  if(!open)return false;
  const title=add(panel,'h5','Compare prediction with results');title.id='comparison-title-'+key;
  panel.setAttribute('aria-labelledby',title.id);
  const state=editors.get(key);
  const siblings=(versionRuns||[]).filter(r=>r.id!==target.run_id);
  if(state.extraRunIds){
   const valid=new Set(siblings.map(r=>r.id));
   state.extraRunIds=state.extraRunIds.filter(id=>valid.has(id));
  }
  if(state.view)comparison(panel,state.view);
  if(state.notice)add(panel,'p',state.notice,'footnote').setAttribute('role','status');
  if(state.error)add(panel,'p',state.error,'error-text').setAttribute('role','alert');
  if(!state.view&&!state.error){
   add(panel,'p','Loading comparison…','footnote').setAttribute('role','status');
  }else{
   if(state.view)history(panel,state.view.reviews);
   if(state.view)exhibitsSection(panel,state,target,key,busy);
   let packet=null;
   if(state.view?.reviews.length){
    const extraCount=(state.extraRunIds||[]).length;
    packet=button(panel,'writing-packet-'+key,'Export writing packet',()=>exportPacket(state,target));
    const count=(state.exhibits||[]).length;
    let hintText=count
     ?'Export a ZIP with the chosen idea and selected evidence, frozen plan, this run, your saved review and '+count+' attached '+(count===1?'figure or table':'figures and tables')+'.'
     :'Export a ZIP with the chosen idea and selected evidence, frozen plan, this run and your saved review. Output references point to files in your experiment workspace.';
    if(extraCount){
     hintText='Export a multi-run ZIP with this primary run (R1) plus '+extraCount+' additional '+(extraCount===1?'run':'runs')+' (R2…) under namespaced IDs (R1.M1, R2.M1, R1.F1) and a side-by-side summary table.';
    }
    const hint=add(panel,'p',hintText,'footnote');
    hint.id='packet-hint-'+key;packet.setAttribute('aria-describedby',hint.id);
    extraRunsPicker(panel,state,siblings,key,busy);
   }
   button(panel,'review-reload-'+key,'Reload saved reviews',()=>send(state,'experiment_result_get',target),'quiet').disabled=busy;
   if(state.view)editor(panel,state,target,key,busy,packet);
  }
  return !!state.view;
 }
 return {render};
}
window.glossatorResultComparison={create};
})();
