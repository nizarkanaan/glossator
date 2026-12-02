/* A researcher interprets one imported attempt against the plan that was frozen for it. */
(()=>{
const assessments={supported:'Supported',mixed:'Mixed',not_supported:'Not supported',inconclusive:'Inconclusive'};
const decisions={advance:'Advance',narrow:'Narrow',repeat:'Repeat',stop:'Stop'};
const fields=['assessment','decision','reason','uncertainty','deviations'];
const values=review=>Object.fromEntries(fields.map(key=>[key,review?.[key]??'']));
const equal=(left,right)=>fields.every(key=>left[key]===right[key]);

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
   try{return {view:await request(method,params)};}
   catch(error){return {error:error.message||'Could not load or save the review.'};}
  },reply=>{
   if(reply.error){
    state.error=reply.error;
    state.needsReload=true;
    return;
   }
   const saved=method==='experiment_result_save';
   receive(state,reply.view,saved);
   if(saved)state.notice='Review saved.';
  });
 }
 function exportPacket(state,target){
  state.error='';state.notice='';
  work('writing_packet_export',async()=>{
   try{return await request('writing_packet_export',{...target,revision:state.revision});}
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
 function render(parent,target,busy){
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
  if(state.view)comparison(panel,state.view);
  if(state.notice)add(panel,'p',state.notice,'footnote').setAttribute('role','status');
  if(state.error)add(panel,'p',state.error,'error-text').setAttribute('role','alert');
  if(!state.view&&!state.error){
   add(panel,'p','Loading comparison…','footnote').setAttribute('role','status');
  }else{
   if(state.view)history(panel,state.view.reviews);
   let packet=null;
   if(state.view?.reviews.length){
    packet=button(panel,'writing-packet-'+key,'Export writing packet',()=>exportPacket(state,target));
    const hint=add(panel,'p','Export a ZIP with the chosen idea and selected evidence, frozen plan, this run and your saved review. Output references point to files in your experiment workspace.','footnote');
    hint.id='packet-hint-'+key;packet.setAttribute('aria-describedby',hint.id);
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
