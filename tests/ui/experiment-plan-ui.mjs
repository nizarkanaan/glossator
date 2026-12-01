/* Exercise the plan editor through the local storage RPCs and a simulated assistant reply. */
import {install,requests,push,assert,evFor} from './research-fixture.mjs';

const chosen='Earlier recruitment explains the reported difference.';
const fields={
 baseline:'Use the published protocol on the same clinics.',
 comparison:'Pair clinics by recruitment window and hold eligibility fixed.',
 prediction:'Matching the windows should reduce the gap. A persistent gap favors a protocol effect.',
 measurement:'Compare the paired difference in enrolment per clinic.',
 stopping_rule:'Stop after ten matched pairs, including a null result.',
 resources:'Ten authorized de-identified records and one afternoon.'
};
const row={id:'r1',title:'Trial',kind:'research',mode:'agent',status:'idle',provider:'codex'};
const evidence={ref:'E1',title:'Comparing recruitment windows',column:'Setting',paper_id:'P1',year:2025,
 source_type:'journal article',retraction:'unknown',current_retraction:'retracted',sources:['Crossref'],
 values:[{provider:'codex',value:'Earlier recruitment',quote:'The first cohort enrolled in winter.'}]};
const original={id:'b1',question:'Does recruitment timing explain the difference?',evidence:[evidence],generation:'ready',
 suggestions:'Use a different method.',notes:chosen,decision:'narrow',revision:2};

async function open(page,url,fixture={}){
 await install(page,url,{researchRows:[row]});
 await page.evaluate(({brief,plan})=>{
  const f=window.rFixture;
  f.tableNow={table:null,presets:[]};
  f.savedBrief=brief;f.plan=plan||{revision:0,draft:null,versions:[]};
  f.suggestion={status:'idle',fields:null,brief_revision:null,error:''};
  const bridge=window.webkit.messageHandlers.glossator;
  const post=bridge.postMessage.bind(bridge);
  bridge.postMessage=r=>{
   if(!r.method.startsWith('experiment_plan_')&&!r.method.startsWith('experiment_run_')&&!['idea_briefs','idea_brief_get'].includes(r.method))return post(r);
   const p=r.params;f.requests.push(structuredClone(r));let result;
   const fail=reason=>queueMicrotask(()=>f.fail(r,reason));
   if(f.failNext[r.method]){const message=f.failNext[r.method];delete f.failNext[r.method];return fail(message);}
   if(r.method==='idea_briefs')result={briefs:[{id:f.savedBrief.id,question:f.savedBrief.question}]};
   if(r.method==='idea_brief_get')result={brief:f.savedBrief};
   if(r.method==='experiment_run_export')result={saved:!!f.savedRunFile};
   if(r.method==='experiment_run_list')result={runs:f.runs?.[p.version]||[]};
   if(r.method==='experiment_run_import'){
    const run=f.selectedRun;
    if(!run)result={cancelled:true};
    else{
     f.runs??={};const runs=f.runs[p.version]??=[];
     const duplicate=runs.some(item=>item.id===run.id);
     if(!duplicate)runs.push(run);
     result={run,duplicate};
    }
   }
   if(r.method==='experiment_plan_get')result={plan:f.plan,suggestion:f.suggestion};
   if(r.method==='experiment_plan_suggest'){
    f.suggestion={status:'running',brief_revision:p.brief_revision,fields:null,error:''};result={suggestion:f.suggestion};
   }
   if(r.method==='experiment_plan_save'){
    if(f.plan.revision!==p.revision||f.savedBrief.revision!==p.brief_revision)return fail('The plan changed. Reload before saving.');
    const snap={idea:f.savedBrief.notes,brief_revision:p.brief_revision,fields:p.fields};
    if(p.freeze){f.plan.versions.push({...snap,number:f.plan.versions.length+1,created_at:'2026-12-01T14:00:00Z'});f.plan.draft=null;}
    else f.plan.draft=snap;
    f.plan.revision++;result={plan:f.plan};
   }
   queueMicrotask(()=>f.respond(r,structuredClone(result)));
  };
 },{brief:fixture.brief||original,plan:fixture.plan});
 await page.locator('[data-view=research]').click();await page.locator('[data-sidebar-task=r1]').click();
 await page.locator('[data-agent-tab=evidence]').click();
 const pane=page.locator('#agent-evidence');
 await pane.getByRole('button',{name:'Develop research ideas'}).click();
 await pane.locator('#idea-briefs-list button').click();
 const entry=pane.getByRole('button',{name:'Plan experiment',exact:true});
 assert(await entry.count()===1,'A saved idea needs an entry to its experiment plan');
 await entry.click();return pane;
}

export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const pane=await open(page,url),event=evFor('r1');
 const baseline=pane.locator('#plan-baseline'),save=pane.locator('#plan-save'),freeze=pane.locator('#plan-freeze');
 await baseline.waitFor();
 assert(!await pane.getByRole('button',{name:'Export run file'}).count(),'Run files belong to a frozen protocol');
 await page.setViewportSize({width:320,height:850});
 await baseline.focus();
 const narrow=await baseline.boundingBox();
 assert(narrow&&narrow.x>=0&&narrow.x+narrow.width<=320,'Editable baseline fits in a narrow viewport');
 await page.setViewportSize({width:1280,height:1000});
 assert((await pane.innerText()).includes(chosen),'Use the researcher’s saved idea');
 const sources=pane.locator('.plan-sources');
 await sources.locator('summary').click();
 assert((await sources.innerText()).includes(evidence.title)&&(await sources.innerText()).includes(evidence.values[0].quote)&&(await sources.innerText()).includes('Current retraction status: retracted'),'Researchers can review the paper, quote and current warning from the plan');
 await sources.locator('summary').click();
 assert(await pane.locator('#plan-suggest').isDisabled(),'Unapproved scope should disable assistant drafting');
 await baseline.fill(fields.baseline);assert(await freeze.isDisabled(),'Partial plans should stay editable as drafts');
 await save.click();await page.waitForFunction(()=>window.rFixture.plan.draft?.fields.baseline);
 let saved=(await requests(page,'experiment_plan_save'))[0];
 assert(saved.task_id==='r1'&&saved.brief_id==='b1'&&saved.brief_revision===2&&saved.revision===0&&!saved.freeze,'Save must bind both revisions and the originating brief');
 assert(!(await requests(page,'experiment_plan_suggest')).length,'Manual planning started a model');
 await page.locator('[data-agent-tab=details]').click();
 await page.locator('#agent-scope').getByRole('button',{name:'Approve scope',exact:true}).click();
 await page.locator('[data-agent-tab=evidence]').click();await pane.locator('#plan-suggest').click();
 await page.evaluate(draft=>{window.rFixture.suggestion={status:'completed',brief_revision:2,fields:{...draft,baseline:'An assistant baseline.'},error:''};},fields);
 await push(page,[event('status',{state:'completed'})]);
 await pane.locator('#plan-apply').waitFor();
 assert(await pane.locator('#plan-prediction').inputValue()===''&&await baseline.inputValue()===fields.baseline,'Assistant completion replaced researcher text');
 await pane.locator('#plan-apply').click();assert(await baseline.inputValue()===fields.baseline,'Applying suggestions must preserve authored fields');
 assert(await pane.locator('#plan-prediction').inputValue()===fields.prediction,'The preview must fill empty fields only after an explicit action');
 await page.evaluate(()=>{const p=window.rFixture.plan;p.revision++;p.draft.fields.baseline='Another authored baseline.';});
 await save.click();
 await pane.getByRole('alert').waitFor();
 assert(await baseline.inputValue()===fields.baseline,'A stale save lost the author’s work');
 await pane.getByRole('button',{name:'Reload plan'}).click();
 await pane.getByRole('button',{name:'Keep my edits'}).click();await freeze.click();
 const version=pane.locator('#plan-history details').first();
 await version.waitFor();if(!await version.evaluate(n=>n.open))await version.locator('summary').click();
 assert((await version.innerText()).includes(chosen)&&(await version.innerText()).includes(fields.stopping_rule),'Version history needs the original chosen idea and stop rule');
 assert(await version.locator('time').count()===1&&await version.locator('time').getAttribute('datetime')==='2026-12-01T14:00:00Z'&&!!(await version.locator('time').innerText()).trim(),'Each frozen version identifies when its protocol was fixed');
 assert(await version.locator('textarea').count()===0,'A frozen version must be read-only');
 const snapshot=await page.evaluate(()=>structuredClone(window.rFixture.plan));
 await open(page,url,{brief:{...original,notes:'',revision:3},plan:snapshot});
 const recovered=pane.locator('#plan-history details').first();await recovered.waitFor();
 if(!await recovered.evaluate(n=>n.open))await recovered.locator('summary').click();
 assert((await recovered.innerText()).includes(chosen)&&(await recovered.innerText()).includes(fields.prediction),'Reopen frozen history after the brief changes');
 assert(!(await requests(page,'experiment_plan_suggest')).length,'Reopening history launched a model');
 await page.setViewportSize({width:320,height:850});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'320px plan view');
 await page.setViewportSize({width:1280,height:1000});
 const newer={...original,notes:chosen+' Compare two matched winters.',revision:3};
 const oldDraft={...snapshot,revision:4,draft:{idea:chosen,brief_revision:2,fields:{...fields,resources:''}}};
 await open(page,url,{brief:newer,plan:oldDraft});
 await baseline.waitFor();
 assert(await save.isDisabled()&&await freeze.isDisabled(),'A draft remains bound to its exact original choice');
 const rebase=pane.getByRole('button',{name:'Use current chosen idea'});
 assert(await rebase.count()===1,'A changed chosen idea needs explicit review before a saved draft can be rebound');
 await rebase.click();await pane.locator('#plan-resources').fill(fields.resources);await freeze.click();
 await page.waitForFunction(()=>window.rFixture.plan.versions.length===2);
 await pane.getByText('Version 2',{exact:true}).waitFor();
 const rebased=(await requests(page,'experiment_plan_save')).at(-1);
 assert(rebased.rebase===true&&rebased.brief_revision===3&&rebased.revision===4,'Rebase must explicitly bind to the reviewed source and draft revisions');
 assert(await pane.locator('#plan-history details').count()===2,'A revision must retain the previous frozen plan');
 const ideas=await page.evaluate(()=>window.rFixture.plan.versions.map(v=>v.idea));
 assert(ideas[0]===chosen&&ideas[1]===newer.notes,'Each version retains the chosen idea at the time it was frozen');
 await pane.locator('#plan-revise').click();
 await page.evaluate(()=>{window.rFixture.savedBrief.notes='Assess seasonal effects across clinics.';window.rFixture.savedBrief.revision++;});
 await pane.getByRole('button',{name:'Reload plan'}).click();
 await pane.getByRole('button',{name:'Start a new draft'}).click();
 assert(await baseline.inputValue()==='','Revising a frozen version must never prefill an unrelated chosen idea');
 await baseline.fill('A baseline still being edited.');
 const firstVersion=pane.locator('.plan-version').filter({has:page.getByText('Version 1',{exact:true})});
 if(!await firstVersion.evaluate(n=>n.open))await firstVersion.locator('summary').first().click();
 const exportRun=firstVersion.getByRole('button',{name:'Export run file',exact:true});
 assert(await exportRun.count()===1,'A frozen protocol must be exportable to an experiment workspace');
 const importRun=firstVersion.getByRole('button',{name:'Import run record',exact:true});
 const runHistory=firstVersion.locator('#run-history-1'),viewRuns=firstVersion.locator('#run-list-1');
 await exportRun.click();
 await pane.getByRole('status').filter({hasText:/cancel/i}).waitFor();
 assert(await firstVersion.getByRole('status').filter({hasText:/cancel/i}).count()===1,'Show picker feedback beside the selected protocol version');
 await page.evaluate(()=>{window.rFixture.savedRunFile=true;});
 await exportRun.click();
 await pane.getByRole('status').filter({hasText:/exported/i}).waitFor();
 await viewRuns.click();
 await runHistory.getByText(/no imported runs/i).waitFor();
 const listCount=(await requests(page,'experiment_run_list')).length;
 await importRun.click();
 await pane.getByRole('status').filter({hasText:/cancel/i}).waitFor();
 assert((await requests(page,'experiment_run_list')).length===listCount,'Cancellation cannot import a run or add history');
 const completed={id:'aaaabbbbcccc4ddd8eeeffffaaaa0001',status:'completed',summary:'Held-out enrolment matched the baseline.',
  data:'Winter records',code:'analysis.py at 1234567',settings:'Paired windows',outputs:['results.csv#row=3'],
  measurements:[{name:'Difference',value:0,unit:'patients',output:'results.csv#row=3'}],imported_at:'2026-12-01T15:00:00Z'};
 await page.evaluate(run=>{window.rFixture.selectedRun=run;},completed);
 await importRun.click();
 await runHistory.getByText(completed.summary,{exact:true}).waitFor();
 for(const part of ['Completed',completed.id,completed.data,completed.code,completed.settings,'Difference','0 patients','results.csv#row=3']){
  assert((await runHistory.innerText()).includes(part),'Missing run provenance: '+part);
 }
 assert(await runHistory.locator('time[datetime="2026-12-01T15:00:00Z"]').count()===1,'A run must expose its import date');
 await importRun.click();await pane.getByRole('status').filter({hasText:/already imported/i}).waitFor();
 assert(await runHistory.getByText(completed.summary,{exact:true}).count()===1,'A duplicate must not add a second record');
 const failed={...completed,id:'aaaabbbbcccc4ddd8eeeffffaaaa0002',status:'failed',summary:'Expected seed file was missing.',outputs:['<img src=x onerror=alert(1)>'],measurements:[]};
 await page.evaluate(run=>{
  window.rFixture.selectedRun=run;
  window.rFixture.failNext.experiment_run_list='History unavailable.';
 },failed);
 await importRun.click();
 await pane.getByRole('status').filter({hasText:/imported.*history unavailable/i}).waitFor();
 assert(!await runHistory.getByText(completed.summary,{exact:true}).count(),'History must not look current after a failed refresh');
 await viewRuns.click();
 await runHistory.getByText(failed.summary,{exact:true}).waitFor();
 assert((await runHistory.innerText()).includes('Failed')&&(await runHistory.innerText()).includes(failed.outputs[0])&&
  !await runHistory.locator('img,a').count(),'Show the failed attempt and render artifact references as inert text');
 await page.evaluate(()=>{window.rFixture.failNext.experiment_run_import='This record belongs to a different protocol.';});
 await importRun.click();await firstVersion.getByRole('alert').filter({hasText:'different protocol'}).waitFor();
 assert(await runHistory.getByText(completed.summary,{exact:true}).count()===1,'A rejected import must preserve the existing history');
 assert(await baseline.inputValue()==='A baseline still being edited.','Recording runs discarded an unsaved plan edit');
 for(const method of ['experiment_run_export','experiment_run_import','experiment_run_list']){
  const calls=await requests(page,method);
  assert(calls.every(p=>p.task_id==='r1'&&p.brief_id==='b1'&&p.version===1&&Object.keys(p).length===3),'Run requests must identify only the selected protocol: '+method);
 }
 const secondVersion=pane.locator('.plan-version').filter({has:page.getByText('Version 2',{exact:true})});
 if(!await secondVersion.evaluate(n=>n.open))await secondVersion.locator('summary').first().click();
 await secondVersion.locator('#run-list-2').click();
 await secondVersion.locator('#run-history-2').getByText(/no imported runs/i).waitFor();
 await page.setViewportSize({width:320,height:850});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Imported run records must fit a 320px screen');
 assert(!errors.length,'Uncaught plan editor errors: '+errors.join(', '));
 return {checks:'local draft and freeze, chosen idea snapshots, assistant preview and controlled adoption, concurrent edits, immutable history after restart, version-bound run export and import, cancelled and duplicate imports, failed and completed run history',minimumWidth:320};
}
