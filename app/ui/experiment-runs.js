/* File exchange and imported attempts for one idea brief, grouped by frozen protocol version. */
(()=>{
function create({add,button,request,work,changed}){
 const history=new Map();
 let feedback=null;
 const comparisons=window.glossatorResultComparison.create({add,button,request,work,changed,measurements});

 function runAction(name,version,action,onSuccess){
  feedback=null;
  work(name,async()=>{
   try{return {value:await action()};}
   catch(error){return {error:error.message||'The run request failed.'};}
  },reply=>{
   feedback={version,error:!!reply.error,text:reply.error||onSuccess(reply.value)};
  });
 }

 function measurements(parent,items){
  const list=add(parent,'ul',null,'run-measurements');
  for(const metric of items){
   const item=add(list,'li');
   add(item,'strong',metric.name);item.append(' · '+metric.value+(metric.unit?' '+metric.unit:''));
   add(item,'span','Output · '+metric.output,'footnote');
  }
 }

 function runRecord(parent,run,briefId,version,busy,runs){
  const article=add(parent,'article',null,'plan-run');
  add(article,'h5',run.status==='completed'?'Completed run':'Failed run');
  const comparing=comparisons.render(article,{brief_id:briefId,version,run_id:run.id},busy,runs);
  const provenance=comparing?add(article,'details'):article;
  if(comparing)add(provenance,'summary','Run details');
  else add(article,'p',run.summary,'idea-text');
  const details=add(provenance,'dl',null,'plan-values');
  function field(label,value){
   add(details,'dt',label);return add(details,'dd',value,'idea-text');
  }
  field('Run ID',run.id);
  const imported=field('Imported');
  const date=new Date(run.imported_at);
  const timestamp=add(imported,'time',date.toLocaleString([],{dateStyle:'medium',timeStyle:'short'}));
  timestamp.dateTime=run.imported_at;
  if(run.data)field('Data',run.data);
  if(run.code)field('Code',run.code);
  if(run.settings)field('Settings',run.settings);
  if(!comparing&&run.measurements.length)measurements(field('Measurements'),run.measurements);
  if(run.outputs.length){
   const outputs=add(field('Outputs'),'ul');
   for(const output of run.outputs)add(outputs,'li',output);
  }
 }

 function render(parent,briefId,version,busy){
  const section=add(parent,'section',null,'version-runs');
  add(section,'h4','Experiment runs');
  add(section,'p','Export a JSON file for your notebook or script. Fill in its run section and import it here. Export a fresh file for each retry.','footnote');
  const actions=add(section,'div',null,'actions');
  const params={brief_id:briefId,version};
  const exportButton=button(actions,'run-export-'+version,'Export run file',()=>{
   runAction('run-export',version,()=>request('experiment_run_export',params),result=>
    result.saved?'Run file exported for version '+version+'.':'Export cancelled.');
  });
  const importButton=button(actions,'run-import-'+version,'Import run record',()=>{
   runAction('run-import',version,async()=>{
    const result=await request('experiment_run_import',params);
    if(result.cancelled)return result;
    // Import is already committed. Keep that fact visible if refreshing the history fails.
    try{return {...result,...await request('experiment_run_list',params)};}
    catch(error){return {...result,historyError:error.message||'Could not load the run history.'};}
   },result=>{
    if(result.cancelled)return 'Import cancelled.';
    const message=result.duplicate?'Run already imported for version '+version+'.':'Run imported for version '+version+'.';
    if(result.historyError){
     history.delete(version);return message+' '+result.historyError+' Use View runs to reload.';
    }
    history.set(version,result.runs);return message;
   });
  });
  const viewButton=button(actions,'run-list-'+version,history.has(version)?'Refresh runs':'View runs',()=>{
   runAction('run-list',version,()=>request('experiment_run_list',params),result=>{
    history.set(version,result.runs);
    return 'Loaded '+result.runs.length+' '+(result.runs.length===1?'run':'runs')+' for version '+version+'.';
   });
  });
  exportButton.disabled=importButton.disabled=viewButton.disabled=busy;
  if(feedback?.version===version){
   const notice=add(section,'p',feedback.text,feedback.error?'error-text':'footnote');
   notice.setAttribute('role',feedback.error?'alert':'status');
  }
  const records=add(section,'div');records.id='run-history-'+version;
  viewButton.setAttribute('aria-controls',records.id);
  const runs=history.get(version);
  if(!runs)return;
  if(!runs.length)add(records,'p','No imported runs for this version.','footnote');
  for(const run of runs)runRecord(records,run,briefId,version,busy,runs);
 }
 return {render};
}
window.glossatorExperimentRuns={create};
})();
