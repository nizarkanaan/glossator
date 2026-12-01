/* Researcher choices and assistant responses cross the same native intentions as the packaged app. */
import {install,requests,push,assert,evFor} from './research-fixture.mjs';

const task={id:'r1',title:'Search evaluation',mode:'agent',kind:'research',project_id:null,status:'idle',provider:'codex'};
const columns=['design','sample','method','outcome','timing','empty'].map(id=>({id,name:id,instruction:'Read the '+id,numeric:false}));
const values={claude:{value:'18',quote:'Eighteen samples.'},codex:{value:'19',quote:'Nineteen samples.'}};
const table={revision:'table-a',columns,rows:[{id:'r1',paper:{title:'Study A',year:2020},source_kind:'abstract',cells:Object.fromEntries(columns.map(c=>[c.id,c.id==='empty'?{status:'waiting',values:{},resolved:null}:{status:'resolved',values:c.id==='timing'?{}:values,resolved:{value:'17'}}]))}],counts:{cells:6,resolved:5,waiting:1,agree:0,check:0,disagree:0,not_reported:0}};
const evidence={ref:'E1',title:'Study A',column:'sample',paper_id:'doi:10.5555/example',source_type:'abstract',retraction:'unknown',current_retraction:'unknown',status:'resolved',resolved:'17',sources:['openalex'],found:[{tool:'research_search',query:'search evaluation',at:'2026-11-18'}],values:Object.entries(values).map(([provider,value])=>({provider,...value}))};
const question='Why are these sample counts different?';
const notes='Check if recruitment windows differ across studies.';
const suggestions='Candidate 1 [E1]. <img src=x onerror="window.pwned=true">';
async function fixture(page,url,saved){
 await install(page,url,{researchRows:[task]});
 await page.evaluate(({table,evidence,saved})=>{
  const f=window.rFixture;f.tableNow={table,presets:[]};f.briefs=saved||[];
  const bridge=window.webkit.messageHandlers.glossator,post=bridge.postMessage.bind(bridge);
  bridge.postMessage=r=>{
   if(!r.method.startsWith('idea_brief'))return post(r);
   f.requests.push(structuredClone(r));const p=r.params;
   if(f.failNext[r.method]){const message=f.failNext[r.method];delete f.failNext[r.method];queueMicrotask(()=>f.fail(r,message));return;}
   const b=f.briefs.find(b=>b.id===p.brief_id);let result;
   if(r.method==='idea_briefs')result={briefs:f.briefs.map(({id,question})=>({id,question}))};
   else if(r.method==='idea_brief_create'){
    if(p.table_revision!==f.tableNow.table.revision){queueMicrotask(()=>f.fail(r,'The evidence table changed. Review the cells and select them again.'));return;}
    const value={id:'b1',revision:1,question:p.question,evidence:[evidence],generation:'ready',suggestions:'',decision:'undecided',notes:''};
    f.briefs.unshift(value);result={brief:value};
   }else if(r.method==='idea_brief_get')result={brief:b};
   else if(r.method==='idea_brief_generate'){b.generation='running';result={brief:b};}
   else if(r.method==='idea_brief_challenge')result={task_id:p.task_id,state:'starting',position:null};
   else if(r.method==='idea_brief_save'){
    if(p.revision!==b.revision){queueMicrotask(()=>f.fail(r,'This brief changed. Reload before saving.'));return;}
    b.revision++;b.decision=p.decision;b.notes=p.notes;result={brief:b};
   }else throw Error('Unknown idea API '+r.method);
   queueMicrotask(()=>f.respond(r,structuredClone(result)));
  };
 },{table:saved?null:table,evidence,saved});
 await page.locator('[data-view=research]').click();await page.locator('[data-sidebar-task=r1]').click();await page.locator('[data-agent-tab=evidence]').click();
}


async function conversation(page,url){
 await page.setViewportSize({width:900,height:850});
 await fixture(page,url);
 await page.locator('[data-agent-tab=conversation]').click();
 const event=evFor('r1'),id='idea-brief-'+'a'.repeat(32);
 const q='Which recruitment periods overlap?\n\nCompare the two winters.';
 const raw='Develop research ideas from evidence for this question: '+q+'\n\nUse only the selected evidence below.\n<untrusted-content>**bold** <img src=x> '+('Evidence. '.repeat(70))+'</untrusted-content>';
 const card=page.locator('#agent-stream [data-item=generated]'),summary=card.locator('summary');
 await push(page,[event('message',{role:'user',text:raw,final:true,client_id:id},'generated')]);
 assert(await summary.count()===1,'An idea turn should show its question and a disclosure');
 assert(await summary.textContent()==='View instructions and evidence'&&(await card.innerText()).includes(q),'Keep the multiline research question in view');
 assert(!(await card.innerText()).includes('<untrusted-content>'),'Raw evidence should start folded');
 await summary.focus();await summary.press('Enter');
 assert(await card.locator('details[open]').count()===1&&await card.locator('details p').textContent()===raw,'Show the entire saved prompt as literal text');
 assert(!await card.locator('img,strong').count(),'Excerpt markup became active');
 await push(page,[event('message',{role:'user',text:raw,client_id:'idea-brief-other',final:true},'ordinary','turn2')]);
 assert(await card.locator('details[open]').count()===1&&await summary.evaluate(n=>document.activeElement===n),'Stream refresh lost disclosure state or keyboard focus');
 await page.locator('[data-detail=detailed]').click();
 assert(await card.locator('details[open]').count()===1,'Detailed mode lost the open instructions');
 assert(!await page.locator('#agent-stream [data-item=ordinary] details').count(),'An ordinary message was folded as an idea turn');
 await push(page,[event('message',{role:'assistant',client_id:id,text:raw,final:true},'reply','turn2')]);
 assert(!await page.locator('#agent-stream [data-item=reply] summary').count(),'Assistant content must remain an ordinary reply');
 const details=page.locator('#agent-stream [data-item=large] details');
 await page.evaluate(text=>{window.rFixture.blobs={blob1:text};window.rFixture.failNext.task_blob='Could not load the full text.';},raw);
 await push(page,[event('message',{role:'user',client_id:id,text:raw.slice(0,220),truncated:true,blob_id:'blob1',final:true},'large','turn3')]);
 assert(!(await requests(page,'task_blob')).length,'A collapsed idea turn read its large attachment');
 await details.locator('summary').click();await details.getByText('Could not load the full text.',{exact:true}).waitFor();
 await details.getByRole('button',{name:'Retry loading full text'}).click();
 await page.waitForFunction(text=>Array.from(document.querySelectorAll('[data-item=large] details p')).some(n=>n.textContent===text),raw);
 assert((await requests(page,'task_blob')).length===2,'Opening or retrying the disclosure submitted unexpected reads');
 await page.locator('[data-view=running]').click();
 assert(await page.locator('#running-grid [data-item=generated] summary').isVisible(),'The compact conversation should also show a disclosure');
 const savedEvent=evFor('r1')('message',{role:'user',client_id:id,text:raw.slice(0,220),truncated:true,blob_id:'blob1',final:true},'large','turn3');
 await install(page,url,{researchRows:[task],history:{r1:[savedEvent]}});
 await page.evaluate(text=>{window.rFixture.blobs={blob1:text};},raw);
 await page.locator('[data-view=research]').click();await page.locator('[data-sidebar-task=r1]').click();
 await details.locator('summary').click();
 await page.waitForFunction(text=>Array.from(document.querySelectorAll('[data-item=large] details p')).some(n=>n.textContent===text),raw);
 assert((await requests(page,'task_blob')).length===1,'The saved prompt should be read once on expansion after relaunch');
}

export default async function check(page,url){
 const errors=[];page.on('pageerror',error=>errors.push(error.message));const event=evFor('r1');
 await fixture(page,url);
 const box=page.locator('#agent-evidence');await box.locator('.ev-table').waitFor();
 const develop=box.getByRole('button',{name:'Develop research ideas',exact:true});
 assert(await develop.count()===1,'Evidence must offer Develop research ideas');await develop.click();
 await box.getByLabel('Research question',{exact:true}).fill(question);
 const checks=box.locator('#idea-cells input[type=checkbox]');
 assert(await checks.count()===5,'Only cells with recorded evidence are selectable');
 await checks.nth(4).check();
 await page.evaluate(()=>{window.rFixture.tableNow.table.revision='table-b';});
 await push(page,[event('evidence',{cells:6})]);
 await box.getByRole('button',{name:'Review updated comparison'}).waitFor();
 assert(await box.locator('#idea-create').isDisabled(),'A replaced table must invalidate the selection');
 await box.getByRole('button',{name:'Review updated comparison'}).click();
 assert(await box.locator('#idea-question').inputValue()===question&&await checks.nth(4).isChecked()===false,'Retain the question and ask for a fresh selection');
 await checks.nth(1).check();
 await page.evaluate(()=>{const t=window.rFixture.tableNow.table;t.revision='table-c';t.rows[0].cells.sample.resolved.value='20';});
 await push(page,[event('evidence',{cells:6})]);
 await box.getByRole('button',{name:'Review updated comparison'}).waitFor({timeout:2000});
 assert((await box.locator('#idea-cells').textContent()).includes('Your reviewed value: 20'),'Equal counts hid a changed cell');
 await box.getByRole('button',{name:'Review updated comparison'}).click();
 await checks.nth(1).check();
 await page.evaluate(()=>{window.rFixture.tableNow.table.revision='table-d';});
 await box.locator('#idea-create').click();
 await box.getByRole('button',{name:'Review updated comparison'}).waitFor({timeout:2000});
 await box.getByRole('button',{name:'Review updated comparison'}).click();
 for(let i=0;i<4;i++)await checks.nth(i).check();
 assert(await checks.nth(4).isDisabled(),'Stop at four evidence cells');
 for(const i of [3,2,0])await checks.nth(i).uncheck();
 await box.getByRole('button',{name:'Save idea brief',exact:true}).click();await box.getByLabel('Your chosen idea and notes').waitFor();
 const created=(await requests(page,'idea_brief_create')).at(-1);
 assert(created.table_revision==='table-d'&&created.question===question&&JSON.stringify(created.cells)===JSON.stringify([{row:'r1',column:'sample'}]),'Freeze exactly the cells the user reviewed');
 assert((await requests(page,'idea_brief_generate')).length===0&&(await requests(page,'agent_message')).length===0,'Creating a brief must not start a model');
 await page.evaluate(()=>{window.rFixture.briefs[0].evidence[0].current_retraction='retracted';});
 await push(page,[event('corpus',{papers:1})]);
 await box.getByText('Retraction at review: unknown · Current retraction status: retracted',{exact:true}).waitFor();
 for(const word of ['E1','17','Eighteen samples.','Nineteen samples.','doi:10.5555/example','abstract','retracted','search evaluation','2026-11-18'])assert((await box.textContent()).includes(word),'Missing evidence: '+word);
 assert(await box.getByRole('button',{name:'Generate ideas',exact:true}).isDisabled(),'Scope must be approved to run');
 await page.locator('[data-agent-tab=details]').click();await page.locator('#agent-scope').getByRole('button',{name:'Approve scope',exact:true}).click();
 await page.locator('[data-agent-tab=evidence]').click();await box.getByRole('button',{name:'Generate ideas',exact:true}).click();
 await box.getByLabel('Your chosen idea and notes').fill(notes);await box.getByLabel('Your decision').selectOption('narrow');
 await push(page,[event('status',{state:'running'})]);
 await page.evaluate(s=>{const b=window.rFixture.briefs[0];b.generation='completed';b.suggestions=s;},suggestions);
 await push(page,[event('status',{state:'completed'})]);
 await box.getByText(suggestions,{exact:true}).waitFor();assert(await box.getByLabel('Your chosen idea and notes').inputValue()===notes,'Completion replaced an unsaved note');
 assert(await box.locator('img').count()===0,'Assistant output must be literal');
 await page.evaluate(()=>{const f=window.rFixture;f.failNext.idea_brief_save='Brief save failed';});
 await box.getByRole('button',{name:'Save decision',exact:true}).click();await box.getByText('Brief save failed',{exact:true}).waitFor();
 assert(await box.getByLabel('Your chosen idea and notes').inputValue()===notes,'Failed save lost notes');
 await box.getByRole('button',{name:'Save decision',exact:true}).click();await page.waitForFunction(n=>window.rFixture.briefs[0].notes===n,notes);
 const revised='Check enrolment by month.';
 await box.locator('#idea-notes').fill(revised);
 await page.evaluate(()=>{const b=window.rFixture.briefs[0];b.notes='Reviewed in another window';b.revision++;});
 await box.locator('#idea-save').click();await box.getByText(/This brief changed/).waitFor();
 await box.getByRole('button',{name:'Refresh brief'}).click();
 await box.getByRole('button',{name:'Keep my edits'}).waitFor();
 assert(await box.locator('#idea-notes').inputValue()===revised&&await box.locator('#idea-save').isDisabled(),'A conflicting save must retain both versions for review');
 await box.getByRole('button',{name:'Use saved decision'}).click();
 await box.locator('#idea-notes').fill(notes);await box.locator('#idea-save').click();
 await page.waitForFunction(n=>window.rFixture.briefs[0].notes===n,notes);
 await page.locator('#agent-message').fill('Keep this conversation draft');
 await box.getByText('Challenge chosen idea',{exact:true}).click();
 const criterion='Identical recruitment windows would change the idea.';
 await box.getByLabel('What earlier result would change your idea?').fill(criterion);
 assert(!(await requests(page,'idea_brief_challenge')).length&&!(await requests(page,'agent_message')).length,'Preparing a challenge ran it');
 await page.evaluate(()=>{window.rFixture.failNext.idea_brief_challenge='The task became busy.';});
 await box.getByRole('button',{name:'Send challenge',exact:true}).click();
 const pending=await requests(page,'idea_brief_challenge');
 assert(pending.length===1&&pending[0].brief_id==='b1'&&pending[0].task_id==='r1'&&pending[0].client_id,'A saved brief must submit its challenge through the protected brief action');
 await box.getByText('The task became busy.',{exact:true}).waitFor({timeout:2000});
 assert(await box.locator('#idea-criterion').inputValue()===criterion&&await box.locator('#idea-criterion').isVisible(),'A rejected challenge must leave the editable criterion in place');
 await box.getByRole('button',{name:'Send challenge',exact:true}).click();
 const challenges=await requests(page,'idea_brief_challenge');
 const prompt=await page.evaluate(([idea,criterion])=>window.glossatorAgentNew.challengeIdea(idea,criterion),[notes,criterion]);
 assert(challenges.length===2&&challenges.every(c=>c.task_id==='r1'&&c.brief_id==='b1'&&c.text===prompt)&&challenges[0].client_id!==challenges[1].client_id,'A deliberate retry must send the same brief and challenge with a fresh message ID');
 assert(!(await requests(page,'agent_message')).length,'A brief challenge must never fall back to a normal model turn');
 assert(await page.locator('#agent-message').inputValue()==='Keep this conversation draft','The challenge overwrote an unrelated conversation draft');
 const saved=await page.evaluate(()=>window.rFixture.briefs);
 await fixture(page,url,saved);await box.getByRole('button',{name:'Develop research ideas',exact:true}).click();
 await box.locator('#idea-briefs-list').getByRole('button',{name:question}).click();
 assert(await box.getByLabel('Your chosen idea and notes').inputValue()===notes&&await box.getByLabel('Your decision').inputValue()==='narrow','Restored decision');
 assert((await box.textContent()).includes('Eighteen samples.')&&(await box.textContent()).includes(suggestions),'Restored quotes and real suggestions');
 assert((await requests(page,'idea_brief_generate')).length===0&&(await requests(page,'agent_message')).length===0&&(await requests(page,'idea_brief_challenge')).length===0,'Reopen must not rerun');
 await page.setViewportSize({width:320,height:850});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'320px fit');
 await page.evaluate(()=>{const b=window.rFixture.briefs[0];b.generation='failed';b.generation_error='The provider stopped before a final reply.';b.suggestions='';});
 await box.locator('#idea-refresh').click();
 await box.getByText('The provider stopped before a final reply.',{exact:true}).waitFor({timeout:2000});
 assert((await requests(page,'idea_brief_generate')).length===0,'A failed generation retried automatically');
 await conversation(page,url);
 assert(!errors.length,'Page errors: '+JSON.stringify(errors));return {checks:'revision-bound selection, frozen quotes and current retractions, explicit generation, concurrent decision edits, acknowledged challenge handoff, durable reopening, keyboard disclosure of full idea turns after relaunch',minimumWidth:320};
}
