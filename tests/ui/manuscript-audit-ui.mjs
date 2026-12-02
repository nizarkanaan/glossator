import {install,requests,assert} from './research-fixture.mjs';

export default async function check(page,url){
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 const researchRows=['r1','r2'].map(id=>({id,mode:'agent',kind:'research',project_id:null,title:'Audit '+id,status:'idle',provider:'codex'}));
 await install(page,url,{researchRows,history:{r1:[],r2:[]}});
 await page.evaluate(()=>{window.rFixture.hold.manuscript_packet_open=true;window.rFixture.hold.manuscript_paragraph_audit=true;});
 const research=page.locator('[data-view=research]'),tab=page.locator('[data-agent-tab=report]'),reader=page.locator('#agent-report');
 const section=reader.locator('#manuscript-audit'),paragraph=section.getByLabel('Manuscript paragraph');
 const picker=section.getByRole('button',{name:'Choose writing packet'}),audit=section.getByRole('button',{name:'Audit paragraph'});
 const open=async id=>{await research.click();await page.locator('[data-open-task='+id+']').click();};
 async function reply(method,result){
  await page.waitForFunction(name=>window.rFixture.held.some(r=>r.method===name),method);
  return page.evaluate(([name,result])=>{
   const f=window.rFixture,i=f.held.findIndex(r=>r.method===name),[req]=f.held.splice(i,1);
   f.respond(req,result);return req.params;
  },[method,result]);
 }
 await open('r1');
 assert(await tab.isVisible(),'A root task without a generated report must offer the paragraph audit in Report');
 await tab.click();await section.locator('summary').click();
 assert(!await reader.getByRole('button',{name:'Save report'}).count(),'No report save action before a report exists');
 await paragraph.fill('Both schedulers met the criterion on all twenty traces.');
 assert(await audit.isDisabled(),'A paragraph needs a selected writing packet');
 await picker.click();
 const packet='{"schema":"glossator.writing-packet.v1"}';
 const chooseArgs=await reply('manuscript_packet_open',{name:'slicing.zip',packet_json:packet,version:2,run_id:'run-winter'});
 assert(!Object.keys(chooseArgs).length,'Only the native picker chooses the packet');
 await section.getByText('slicing.zip',{exact:true}).waitFor();
 assert((await section.innerText()).includes('Version 2 · Run run-winter'),'The selected packet identifies the frozen version and exact attempt');
 const finding={text:await paragraph.inputValue(),status:'traced',reason:'The measurement matches this statement.',
  sources:[{ref:'M4',label:'Joint criterion',detail:'20 traces',locator:'runs/summary.csv#id=joint'}]};
 await audit.click();
 const args=await reply('manuscript_paragraph_audit',{claims:[finding]});
 assert(args.packet_json===packet&&args.paragraph===finding.text&&Object.keys(args).length===2,'Audit the selected packet and exact paragraph');
 const matched=section.locator('.audit-claim[data-status=traced]');
 for(const value of [finding.text,'Traced',finding.reason,'M4','Joint criterion','20 traces','runs/summary.csv#id=joint']){
  assert((await matched.innerText()).includes(value),'Missing trace in claim card: '+value);
 }
 await picker.click();await reply('manuscript_packet_open',{cancelled:true});
 assert(await matched.isVisible()&&await section.getByText('slicing.zip',{exact:true}).isVisible(),'Cancel keeps the last selected packet and its result');
 await paragraph.fill('All trained policies met the criterion [M4].');
 assert(!await matched.count(),'Editing invalidates the previous findings');
 await audit.click();await paragraph.fill('Both policies met the criterion in production.');
 await reply('manuscript_paragraph_audit',{claims:[finding]});
 assert(!await matched.count(),'A late audit reply cannot replace edits');
 await audit.click();
 const unsafe='<img src=x onerror=alert(1)>';
 await reply('manuscript_paragraph_audit',{claims:[{...finding,text:await paragraph.inputValue(),status:'needs_review',reason:'This run used simulated traffic.',sources:[{ref:'M4',label:'Joint criterion',detail:unsafe,locator:'drafts/'+('x'.repeat(140))}]}]});
 const flagged=section.locator('.audit-claim[data-status=needs_review]');
 assert((await flagged.innerText()).includes('Needs review')&&(await flagged.innerText()).includes(unsafe)&&!await flagged.locator('img,a').count(),'A flagged claim shows literal evidence');
 assert((await requests(page,'manuscript_packet_open')).length===2,'Rechecks reuse the selected packet');
 await page.setViewportSize({width:320,height:850});
 await page.waitForFunction(()=>!document.querySelector('#agent-view.split'));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)&&await flagged.isVisible(),'Audit fits at 320px');
 await picker.click();
 await reply('manuscript_packet_open',{name:'other.zip',packet_json:'{"another":"packet"}',version:3,run_id:'run-spring'});
 assert(!await flagged.count()&&(await paragraph.inputValue()).includes('in production'),'Changing the packet clears old results and preserves the paragraph to recheck');
 await open('r2');await tab.click();await section.locator('summary').click();
 assert(await paragraph.inputValue()===''&&await audit.isDisabled()&&!await section.locator('.audit-claim').count(),'Another task starts without the first task’s draft or packet');
 assert(!(await requests(page,'task_output_read')).length,'No unavailable report was requested');
 assert(!errors.length,errors.join('; '));
 return {checks:'available on empty reports; selected packet, exact paragraph, source references, scope warning, editing and late replies, cancellation, draft isolation and narrow layout'};
}
