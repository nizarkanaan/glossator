/* Research browser end to end against the real backend (tests/e2e/research_backend.py) over JSON lines.
   This file also plays the Swift shell's part of the bridge: it sends `bridge_hello`, keeps a fake Keychain and answers
   `keychain` and `save_panel` lines, which never reach the page (research/credentials.md). Research HTTP is answered
   from tests/research/fixtures/; runtimes are fakes. No provider, model call, sign-in, Keychain or network.
   1. Settings → Research sources: save a key and an email (never shown back), Test, Remove.
   2. A Literature review: research scope, research tool cards, a researcher and a citation_checker team, both running
      live, the citation report, report.md and references.bib in Outputs, Save through the save panel, research call
      counts, no Review/Merge, listed under Research, and no Code mode control anywhere.
   3. Verify my references: select a retracted paper from the resulting Corpus, decline extraction and export its CSV.
      Develop an idea from a corrected cell, generate with the fake Orchestrator, park it and reopen after replacing the table.
      Draft a protocol from that choice, freeze two versions and confirm the earlier stopping rule and research outputs survive.
   4. Archive, Restore and Delete of a research task: the backend archives and restores it, and Delete removes its row
      and its research-runs folder. */
import {execFileSync,spawn} from 'node:child_process';
import {mkdtempSync,rmSync,mkdirSync,realpathSync,existsSync,readFileSync,writeFileSync,copyFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';

// Fake values only, distinctive so the test can look for them anywhere they must never appear.
const FAKE_KEY='S2-E2E-fake-key-0123456789';
const FAKE_EMAIL='e2e.contact@example.invalid';
const SHOTS=process.env.GLOSSATOR_SHOTS||'workspace-data/research-e2e';

export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const assert=(v,m)=>{if(!v)throw Error(m);};
 const text=async loc=>(await loc.textContent())||'';
 const root=mkdtempSync(path.join(tmpdir(),'glossator-research-e2e-'));
 mkdirSync(SHOTS,{recursive:true});
 const child=spawn(process.env.GLOSSATOR_PYTHON||'python3',['-B',path.resolve('tests/e2e/research_backend.py'),root],{cwd:process.cwd(),stdio:['pipe','pipe','pipe']});
 let stderr='';child.stderr.on('data',d=>{stderr+=d;});let exited=null;child.on('exit',code=>{exited=code;});
 const write=m=>child.stdin.write((typeof m==='string'?m:JSON.stringify(m))+'\n');
 // The fake Swift side: a Keychain held in memory here, and a save panel that "saves" without a real file dialog.
 const keychain=new Map(),bridge=[],saves=[],toPage=[],received=[];
 const lab=path.join(root,'notebook-workspace');
 mkdirSync(lab);
 let chosenRunFile=null,chosenWritingPacket=null;
 let chain=Promise.resolve(),buffer='';
 const swift=m=>{
  bridge.push({type:m.type,op:m.op,account:m.account});
  if(m.type==='keychain'){
   if(m.op==='write'){keychain.set(m.account,m.secret);write({type:'keychain_reply',id:m.id,ok:true});}
   else if(m.op==='delete'){keychain.delete(m.account);write({type:'keychain_reply',id:m.id,ok:true});}
   else if(keychain.has(m.account))write({type:'keychain_reply',id:m.id,ok:true,secret:keychain.get(m.account)});
   else write({type:'keychain_reply',id:m.id,ok:false,error:'not_found'});
  }else if(m.type==='save_panel'){
   const destination=path.join(lab,path.basename(m.suggested_name));
   copyFileSync(m.path,destination);
   saves.push({suggested_name:m.suggested_name,path:m.path,destination});
   write({type:'save_panel_reply',id:m.id,ok:true});
  }
 };
 child.stdout.on('data',data=>{buffer+=data;let at;while((at=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,at);buffer=buffer.slice(at+1);if(!line.trim())continue;const message=JSON.parse(line);received.push(message);
  if(message.type==='keychain'||message.type==='save_panel'){swift(message);continue;}
  toPage.push(line);
  chain=chain.then(()=>page.evaluate(m=>window.glossatorReceive(m),message)).catch(()=>{});}});
 const until=async(predicate,what,ms=20000)=>{const end=Date.now()+ms;while(Date.now()<end){if(exited!==null)throw Error('The backend exited ('+exited+') before '+what+'\n'+stderr.slice(-2000));if(await predicate())return;await page.waitForTimeout(40);}throw Error('Timed out waiting for '+what+(stderr?'\n'+stderr.slice(-3000):''));};
 const sent=[];
 const calls=method=>sent.filter(m=>m.method===method);
 const reply=m=>received.find(r=>r.id===m.id&&!r.type);
 const events=(kind,task)=>received.filter(m=>m.type==='event'&&m.event.kind===kind&&(!task||m.event.task_id===task)).map(m=>m.event);
 const shot=async name=>page.screenshot({path:path.join(SHOTS,name+'.png'),fullPage:true});
 let harnessSeq=0;
 const harness=async(method,params={})=>{const id='h-'+(++harnessSeq);write({id,method,params});await until(()=>received.some(r=>r.id===id),method);const response=received.find(r=>r.id===id);if(response.error)throw Error(method+': '+JSON.stringify(response.error));return response.result;};
 try{
  write({type:'bridge_hello',keychain:1,save_panel:1});
  await page.exposeFunction('glossatorE2EPost',message=>{
   // The WebView may never send bridge types; Swift would drop them. Fail loudly instead.
   if(['keychain','keychain_reply','bridge_hello','save_panel_reply'].includes(message?.type))throw Error('The page sent a bridge message');
   sent.push(message);
   if(message.method==='experiment_run_import'){
    assert(Object.keys(message.params).sort().join(',')==='brief_id,task_id,version','The page should request only a frozen version from the native picker');
    assert(chosenRunFile,'This test must select an actual run file');
    write({...message,params:{...message.params,record_json:readFileSync(chosenRunFile,'utf8')}});
   }else if(message.method==='manuscript_packet_open'){
    assert(Object.keys(message.params).length===0&&chosenWritingPacket,'Packet selection must come from the native picker');
    write({...message,params:{archive_b64:readFileSync(chosenWritingPacket).toString('base64'),name:path.basename(chosenWritingPacket)}});
   }else write(message);
  });
  await page.addInitScript(()=>{window.webkit={messageHandlers:{glossator:{postMessage:m=>window.glossatorE2EPost(m)}}};});
  await page.goto(url);
  await page.evaluate(()=>window.glossatorBoot());
  await until(async()=>(await page.locator('#research-count').textContent())==='0 tasks','the real state');
  // Research only: the app opens on Research, with no Code switch, project picker or New code task.
  assert((await text(page.locator('#heading')))==='Research'&&await page.locator('[data-view=tasks],.mode-switch,#project-picker,.project-nav').count()===0&&!(await text(page.locator('body'))).includes('New code task'),'Code mode controls');

  // 1. Settings → Research sources ------------------------------------------------------------------------
  await page.getByRole('button',{name:'Settings',exact:true}).click();
  const settings=page.locator('#research-settings');
  const item=name=>settings.locator('.research-source[data-source='+name+']');
  await until(async()=>await settings.locator('.research-source').count()===9,'nine research sources');
  assert((await text(item('unpaywall'))).includes('Needs your email address'),'Unpaywall before: '+await text(item('unpaywall')));
  await shot('settings-before');
  const key=item('semantic_scholar').locator('input');
  await key.fill(FAKE_KEY);await key.press('Enter');
  await until(async()=>(await text(item('semantic_scholar'))).includes('Saved in your Keychain'),'the key saved');
  assert(await key.inputValue()===''&&keychain.get('semantic_scholar')===FAKE_KEY,'Key not stored through the bridge');
  assert((await key.getAttribute('placeholder')).startsWith('Saved.'),'Saved key placeholder');
  const email=item('unpaywall').locator('input');
  await email.fill(FAKE_EMAIL);
  await item('unpaywall').getByRole('button',{name:'Save',exact:true}).click();
  await until(async()=>(await text(item('unpaywall'))).includes('Saved in your Keychain'),'the email saved');
  assert(keychain.get('unpaywall_email')===FAKE_EMAIL&&(await text(item('unpaywall'))).includes('Your email address is saved')&&!(await text(item('unpaywall'))).includes('Needs your'),'Unpaywall after: '+await text(item('unpaywall')));
  // Test sources: a fixed free lookup answered by the fixtures.
  await item('unpaywall').getByRole('button',{name:'Test Unpaywall',exact:true}).click();
  await until(async()=>/Test call succeeded|Test:/.test(await text(item('unpaywall'))),'the Unpaywall test');
  assert((await text(item('unpaywall'))).includes('Test call succeeded')&&(await text(item('unpaywall'))).includes('Ready'),'Unpaywall test: '+await text(item('unpaywall')));
  await item('crossref').getByRole('button',{name:'Test Crossref',exact:true}).click();
  await until(async()=>/Test call succeeded|Test:/.test(await text(item('crossref'))),'the Crossref test');
  assert((await text(item('crossref'))).includes('Test call succeeded'),'Crossref test: '+await text(item('crossref')));
  // Save a Crossref email too, then Remove it (with its confirmation): the store forgets it.
  await item('crossref').locator('input').fill('remove.me@example.invalid');await item('crossref').locator('input').press('Enter');
  await until(()=>keychain.has('crossref_email'),'the Crossref email saved');
  await until(()=>item('crossref').getByRole('button',{name:'Remove your Crossref email address',exact:true}).isVisible(),'the Remove button');
  await item('crossref').getByRole('button',{name:'Remove your Crossref email address',exact:true}).click();
  await page.locator('#research-remove-confirm-crossref').click();
  await until(async()=>(await text(item('crossref'))).includes('Removed from your Keychain'),'the email removed');
  assert(!keychain.has('crossref_email'),'Crossref email still stored');
  const settingsText=await text(settings);
  assert(!settingsText.includes(FAKE_KEY)&&!settingsText.includes(FAKE_EMAIL)&&!(await settings.locator('input').evaluateAll(is=>is.map(i=>i.value))).some(Boolean),'A secret is shown back');
  await shot('settings-after');

  // 2. Literature review ---------------------------------------------------------------------------------------
  await page.locator('[data-view=research]').click();
  assert((await text(page.locator('#research-empty'))).includes('No research tasks yet'),'Research empty state');
  await shot('research-empty');
  await page.locator('#new-task').click();
  assert(await page.locator('input[name=new-kind]').count()===0&&await page.locator('#new-presets').isVisible(),'Research form');
  await page.locator('input[name=new-preset][value=literature_review]').check();
  await page.locator('#new-goal').fill('attention-based sequence models');
  await shot('new-literature-review');
  await page.getByRole('button',{name:'Review scope',exact:true}).click();
  await until(()=>page.locator('#new-agent-scope .scope-editor').isVisible(),'the research scope editor');
  for(const [label,value] of [['Semantic Scholar','allow'],['OpenAlex','allow'],['arXiv','allow'],['Crossref','allow'],['Unpaywall','allow'],['DBLP','allow'],['PubMed','allow'],['Europe PMC','allow'],['IEEE Xplore','off']])
   assert(await page.locator('#new-agent-scope').getByLabel(label,{exact:true}).inputValue()===value,label+' default');
  // Each source offers allow / ask / off.
  assert(JSON.stringify(await page.locator('#new-agent-scope').getByLabel('arXiv',{exact:true}).locator('option').evaluateAll(o=>o.map(x=>x.value)))===JSON.stringify(['allow','ask','off']),'Source choices');
  await shot('new-research-scope');
  await page.getByRole('button',{name:'Create task',exact:true}).click();
  await until(()=>page.locator('#agent-view').isVisible(),'the research task');
  const create=calls('agent_create')[0];
  assert(!('project_id' in create.params)&&!('kind' in create.params)&&reply(create).result.task_id,'agent_create: '+JSON.stringify(create.params));
  const review=reply(create).result.task_id;
  await page.getByRole('button',{name:'Approve scope',exact:true}).click();
  await until(async()=>(await text(page.locator('#agent-view .scope-chips'))).includes('Approved'),'scope approval');
  await page.locator('#agent-message').press('Enter');

  // The Orchestrator's own research calls stream in as paper cards with source badges and https links only.
  const stream=page.locator('#agent-stream');
  const team=page.locator('#agent-view .card.team');
  await until(()=>team.getByRole('button',{name:'Approve team',exact:true}).isVisible(),'the research team proposal',30000);
  const toolCards=stream.locator('.card.tool.research');
  assert(await toolCards.count()>=2,'Research tool cards: '+await toolCards.count());
  // Searches show as one line by default (Settings → Conversation display); Show details opens the paper list.
  const line=toolCards.filter({hasText:/^Searched /}).first();
  assert(/^Searched .+: \d+ papers?Show details$/.test(await text(line)),'Search summary: '+await text(line));
  await line.getByRole('button',{name:'Show details',exact:true}).click();
  const search=toolCards.filter({hasText:'Search papers'}).first();
  assert(await search.locator('.paper').count()>0&&await search.locator('.source-badge').count()>0,'Paper list: '+await text(search));
  const hrefs=await stream.locator('a').evaluateAll(as=>as.map(a=>a.getAttribute('href')));
  assert(hrefs.length>0&&hrefs.every(h=>h.startsWith('https://')),'Links: '+JSON.stringify(hrefs));
  const member=role=>team.locator('.team-member').filter({has:page.getByRole('heading',{name:role,exact:true})});
  assert(await member('Researcher').count()===1&&await member('Citation checker').count()===1,'Team: '+await text(team));
  await shot('research-team');
  await team.getByRole('button',{name:'Approve team',exact:true}).click();
  const answer=calls('team_answer')[0];
  const proposed=events('team_proposed',review)[0];
  assert(answer.params.decision==='approve'&&proposed.data.members.every(m=>m.access==='read'),'Research members: '+JSON.stringify(proposed.data.members));

  // Both subagents run at once, live in the parent view.
  const card=role=>page.locator('#agent-view .card.subagent[aria-label="'+role+' subagent"]');
  await until(async()=>(await text(card('Researcher').locator('.sub-activity'))).includes('Researcher started')&&(await text(card('Citation checker').locator('.sub-activity'))).includes('Citation checker started'),'both research subagents streaming');
  assert((await text(card('Researcher'))).includes('Running')&&(await text(card('Citation checker'))).includes('Running'),'Research subagents not running at once');
  await shot('research-subagents-running');
  write('#release-research');

  // The citation report: one row per status, never "verified" for the ones the checker did not verify.
  const report=stream.locator('.citation-report').first();
  await until(()=>report.isVisible(),'the citation report',30000);
  for(const cls of ['verified','mismatch','not-found','retracted'])assert(await report.locator('.reference.'+cls).count()===1,'Row '+cls+': '+await text(report));
  assert((await text(report.locator('.reference.mismatch'))).includes('Not verified')&&(await text(report.locator('.reference.retracted'))).includes('Retracted'),'Row wording');
  // The checker's report sits on its subagent card in the parent view; finished children read Finished.
  assert(await card('Citation checker').locator('.citation-report').count()===1,'Citation report not on the checker card');
  await until(async()=>(await text(card('Citation checker'))).includes('Finished')&&(await text(card('Researcher'))).includes('Finished'),'finished subagents');
  assert((await text(card('Citation checker').locator('.sub-activity'))).includes('Research: Check citations'),'Activity: '+await text(card('Citation checker').locator('.sub-activity')));
  // The final report and outputs.
  await until(async()=>(await text(stream)).includes('Attention-based sequence models'),'the final report',30000);
  // A research answer reads as a document: headings, lists and https links, all as text.
  const final=stream.locator('.message.assistant').filter({hasText:'short review'});
  assert(await final.getByRole('heading',{name:'Findings'}).count()===1&&await final.locator('li').count()>=4&&await final.locator('a[href="https://arxiv.org/abs/1706.03762"]').count()===1,'Final answer not rendered as a document');
  // Outputs live under Scope and outputs in the split reader.
  if(await page.locator('[data-agent-tab=details]').isVisible())await page.locator('[data-agent-tab=details]').click();
  const outputs=page.locator('#agent-outputs');
  await until(async()=>await outputs.isVisible()&&await outputs.locator('.output-item').count()===2,'report.md and references.bib',30000);
  await page.locator('#output-read-report_md').click();
  const reader=page.locator('#agent-report');
  await until(async()=>(await text(reader)).includes('short review'),'report.md text');
  assert(await reader.locator('.report-md h3, .report-md h2').count()>0,'Report not rendered as Markdown');
  await shot('research-report-reader');
  await page.locator('[data-agent-tab=details]').click();
  await page.locator('#output-view-references_bib').click();
  await until(async()=>(await text(outputs.locator('#output-body-references_bib'))).includes('@'),'references.bib text');
  const bib=await text(outputs.locator('#output-body-references_bib'));
  assert(bib.includes('Left out, retracted')&&bib.includes('mismatch'),'BibTeX header: '+bib.slice(0,600));
  await page.locator('#output-save-references_bib').click();
  await until(async()=>(await text(outputs.locator('[data-output="references.bib"]'))).includes('Saved.'),'the save panel reply');
  assert(saves.length===1&&saves[0].suggested_name.endsWith('.bib')&&saves[0].path.startsWith(path.join(realpathSync(root),'data','tasks',review,'outputs')+path.sep),'Save panel: '+JSON.stringify(saves));
  // Research call counts, never money; no Review/Merge anywhere for this task.
  await until(async()=>/Research requests:.*Crossref/.test(await text(page.locator('#agent-view .research-usage'))),'research usage for every source used');
  const usage=await text(page.locator('#agent-view .research-usage'));
  assert(/Semantic Scholar \d+ sent/.test(usage)&&!/\$|€|£|cost|price/i.test(usage),'Usage: '+usage);
  assert(await page.locator('#agent-view').getByRole('button',{name:/Review|Merge/}).count()===0,'Review/Merge offered for research');
  await shot('research-report');
  await outputs.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(SHOTS,'research-outputs.png')});
  await report.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(SHOTS,'citation-report.png')});
  // Back to the Research list.
  await page.locator('#agent-back').click();
  await until(async()=>(await text(page.locator('#research-tasks'))).includes('Literature review: attention-based'),'the Research list');

  // 3. Verify my references ------------------------------------------------------------------------------------
  await page.locator('[data-view=research]').click();
  await page.locator('#new-task').click();
  await page.locator('input[name=new-preset][value=verify_references]').check();
  await page.locator('#new-bib').fill(['Vaswani, A., et al. (2017). Attention Is All You Need. arXiv:1706.03762',
   'LeCun, Y., Bengio, Y., Hinton, G. (2012). Deep learning. Nature. doi:10.1038/nature14539',
   'Wakefield, A. J., et al. (1998). Ileal-lymphoid-nodular hyperplasia, non-specific colitis, and pervasive developmental disorder in children. The Lancet. doi:10.1016/S0140-6736(97)11096-0',
   'Placeholder, J. (2020). "A synthetic survey of imaginary retrieval transformers". Journal of Nowhere.'].join('\n'));
  await page.getByRole('button',{name:'Review scope',exact:true}).click();
  await until(()=>page.locator('#new-agent-scope .scope-editor').isVisible(),'the verify scope editor');
  await page.getByRole('button',{name:'Create task',exact:true}).click();
  await until(async()=>calls('agent_create').length===2&&await page.locator('#agent-view').isVisible(),'the verify task');
  const verify=reply(calls('agent_create')[1]).result.task_id;
  await page.getByRole('button',{name:'Approve scope',exact:true}).click();
  await until(async()=>(await text(page.locator('#agent-view .scope-chips'))).includes('Approved'),'verify scope approval');
  await page.locator('#agent-message').press('Enter');
  const vreport=page.locator('#agent-stream .citation-report').first();
  await until(()=>vreport.isVisible(),'the verify citation report',30000);
  assert(await vreport.locator('.reference').count()===4,'Verify rows: '+await text(vreport));
  await until(async()=>await page.locator('#agent-outputs .output-item').count()>=1,'the verify outputs',30000);
  await vreport.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(SHOTS,'verify-references.png')});
  const vrows=await vreport.locator('.reference').evaluateAll(ls=>ls.map(l=>l.className));

  // Compare a retracted paper and export its standing even if the researcher declines extraction.
  await page.locator('[data-agent-tab=corpus]').click();
  const corpus=page.locator('#agent-corpus');
  const retracted=corpus.locator('.corpus-paper.is-retracted');
  await retracted.getByRole('checkbox').check();
  await corpus.getByRole('button',{name:/Compare selected papers/i}).click();
  await page.locator('#ev-fill').click();
  await until(()=>calls('table_start').length&&reply(calls('table_start').at(-1))?.result,'the table for selected papers');
  const selectedStart=calls('table_start').at(-1);
  const selectedRows=reply(selectedStart).result.table.rows;
  assert(selectedRows.length===1&&selectedRows[0].paper.doi==='10.1016/s0140-6736(97)11096-0','The selected paper did not reach the evidence table');
  await until(()=>events('team_proposed',verify).length===1,'the evidence extraction team proposal');
  await page.locator('#agent-stream').getByRole('button',{name:'Decline',exact:true}).click();
  await page.locator('#agent-stream').getByRole('button',{name:'Decline team',exact:true}).click();
  await page.locator('[data-agent-tab=evidence]').click();
  await page.getByRole('button',{name:'Export CSV',exact:true}).click();
  await until(()=>saves.some(s=>s.suggested_name.endsWith('.csv')),'the evidence save panel');
  const csv=readFileSync(saves.find(s=>s.suggested_name.endsWith('.csv')).path,'utf8').trimEnd().split(/\r?\n/);
  assert(csv.length===2&&csv[0].endsWith('Paper ID,Retraction status,Source type')&&csv[1].endsWith('doi:10.1016/s0140-6736(97)11096-0,retracted,not yet examined'),'Incorrect provenance in the exported comparison: '+JSON.stringify(csv));

  // A researcher can retain a decision about an unread, retracted paper and request a reading check.
  const outputDir=path.join(root,'data','tasks',verify,'outputs');
  const savedOutputs=['report.md','references.bib','evidence.csv'].map(name=>[name,readFileSync(path.join(outputDir,name))]);
  const column=reply(selectedStart).result.table.columns[0];
  await harness('table_resolve',{task_id:verify,row:'r1',column:column.id,value:'Excluded from inference after review.'});
  const develop=page.locator('#ev-ideas');
  assert(await develop.count()===1,'The Evidence table must offer Develop research ideas');
  await develop.click();
  await page.locator('#idea-question').fill('What needs checking before interpreting this reference?');
  await page.locator('#idea-cells input[data-row="r1"]').first().check();
  await page.locator('#idea-create').click();
  const decision=page.locator('#idea-decision');
  await decision.waitFor();
  assert(calls('idea_brief_generate').length===0,'Saving a brief started a model turn');
  await page.locator('#idea-generate').click();
  const responseText='[E1] This paper is retracted. Check an independent primary source before proposing a study.';
  const evidencePane=page.locator('#agent-evidence');
  await until(async()=>(await text(evidencePane)).includes(responseText),'the linked assistant suggestion',30000);
  const payload=page.locator('details').filter({has:page.getByText('View instructions and evidence',{exact:true})});
  assert(await payload.count()===1&&await payload.getAttribute('open')===null,'The generated evidence payload should be collapsed in the conversation');
  await payload.locator('summary').click();
  assert((await payload.innerText()).includes('Excluded from inference after review.'),'The prompt disclosure lost the submitted evidence');
  await payload.locator('summary').click();
  await decision.selectOption('park');
  await page.locator('#idea-notes').fill('Look for an independent comparison first.');
  await page.locator('#idea-save').click();
  await until(()=>calls('idea_brief_save').some(m=>reply(m)?.result?.brief?.decision==='park'),'the saved researcher decision');
  await harness('table_start',{task_id:verify,columns:[column],rows:'checked'});
  await page.locator('#idea-briefs-back').click();
  await page.locator('#idea-briefs-list').getByRole('button',{name:/What needs checking/}).click();
  await until(async()=>await decision.inputValue()==='park'&&(await text(evidencePane)).includes(responseText),'the reopened idea brief');
  assert((await text(evidencePane)).includes('Excluded from inference after review.')&&await page.locator('#idea-notes').inputValue()==='Look for an independent comparison first.'&&calls('idea_brief_generate').length===1,'The evidence, reply or decision changed after table replacement');
  await shot('evidence-idea-brief');
  // Carry the researcher's saved idea into a plan, then revise its stopping rule without rewriting version 1.
  const briefId=calls('idea_brief_get').at(-1).params.brief_id;
  const researchFiles=['evidence.json',path.join('idea-briefs',briefId+'.json')].map(name=>path.join(root,'data','tasks',verify,name));
  const beforePlanning=researchFiles.map(file=>readFileSync(file));
  await page.locator('#idea-plan').click({timeout:4500});
  const baseline=page.locator('#plan-baseline'),stop=page.locator('#plan-stopping_rule');
  await baseline.fill('Use the existing DOI-only reference check.');
  await page.locator('#plan-save').click();
  await until(()=>calls('experiment_plan_save').some(m=>reply(m)?.result?.plan?.draft),'the locally saved partial plan');
  assert(!calls('experiment_plan_suggest').length,'Saving a partial plan submitted a model turn');
  await page.locator('#plan-suggest').click();
  await page.locator('#plan-apply').waitFor({timeout:30000});
  assert(await baseline.inputValue()==='Use the existing DOI-only reference check.','The assistant replaced a researcher edit before review');
  const planMessage=page.locator('#agent-stream .message.user').filter({hasText:'Draft a small experiment plan for the chosen idea.'});
  assert(await planMessage.locator('details:not([open])').count()===1,'The planning request should keep the full evidence available in a disclosure');
  const structuredReply=page.locator('#agent-stream .message.assistant details').filter({has:page.getByText('View experiment plan response',{exact:true})});
  assert(await structuredReply.count()===1&&await structuredReply.getAttribute('open')===null,'Keep the structured plan reply readable on demand in the conversation');
  await structuredReply.locator('summary').click();
  assert((await structuredReply.innerText()).includes('blinded reviewer'),'The full assistant response should be available');
  await structuredReply.locator('summary').click();
  await page.locator('#plan-apply').click();
  assert(await baseline.inputValue()==='Use the existing DOI-only reference check.','Applying suggestions replaced the researcher’s baseline');
  const firstStop='Stop after ten paired checks or thirty minutes, whichever comes first.';
  await stop.fill(firstStop);
  await page.locator('#plan-freeze').click();
  await until(()=>calls('experiment_plan_save').some(m=>reply(m)?.result?.plan?.versions?.length===1),'the first frozen version');
  await page.getByRole('button',{name:'Revise version'}).click();
  await stop.fill('Stop after five paired checks or fifteen minutes.');
  await page.locator('#plan-freeze').click();
  await until(()=>calls('experiment_plan_save').some(m=>reply(m)?.result?.plan?.versions?.length===2),'the amended version');
  await page.locator('#plan-back').click();
  await page.locator('#idea-plan').click();
  const history=page.locator('#plan-history');
  await until(async()=>(await text(history)).includes('Version 2'),'frozen versions after reopening');
  const reopenedPlan=reply(calls('experiment_plan_get').at(-1)).result.plan;
  assert(reopenedPlan.versions[0].fields.stopping_rule===firstStop&&reopenedPlan.versions[0].idea==='Look for an independent comparison first.'&&reopenedPlan.versions[1].fields.stopping_rule!==firstStop,'The new version changed the original protocol or idea');
  assert(calls('experiment_plan_suggest').length===1,'Revising or reopening submitted another planning turn');
  assert(researchFiles.every((file,i)=>readFileSync(file).equals(beforePlanning[i])),'Planning changed the original idea or evidence table');
  await page.locator('#plan-back').scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(SHOTS,'frozen-experiment-plan.png')});
  // A notebook can return both a failed attempt and a subsequent measurement against the same frozen protocol.
  const version=2,exportRun=page.locator('#run-export-'+version),importRun=page.locator('#run-import-'+version);
  const planPath=path.join(root,'data','tasks',verify,'experiment-plans',briefId+'.json');
  const frozenBytes=readFileSync(planPath);
  const exportToWorkspace=async()=>{
   const n=saves.length;
   await exportRun.click({timeout:5000});
   await until(()=>saves.length===n+1&&calls('experiment_run_export').some(m=>reply(m)?.result?.saved),'the exported run file');
   const file=saves.at(-1).destination,packet=JSON.parse(readFileSync(file,'utf8'));
   assert(packet.protocol.version===version&&packet.protocol.fields.stopping_rule===reopenedPlan.versions[1].fields.stopping_rule,'The exported protocol did not match the selected version');
   return {file,packet};
  };
  const submitRun=async(file)=>{
   chosenRunFile=file;
   const n=calls('experiment_run_import').length;
   await importRun.click();
   await until(()=>calls('experiment_run_import').length===n+1&&reply(calls('experiment_run_import').at(-1)),'the run import reply');
   const response=reply(calls('experiment_run_import').at(-1));
   assert(!response.error,'Import error: '+JSON.stringify(response.error));
   return response.result;
  };
  const failed=await exportToWorkspace();
  assert(failed.packet.run.status==='planned','An export must begin as an unexecuted attempt');
  Object.assign(failed.packet.run,{status:'failed',summary:'The fixture input was missing.',outputs:['attempt.log']});
  writeFileSync(path.join(lab,'attempt.log'),'Input missing. No measurements recorded.');
  writeFileSync(failed.file,JSON.stringify(failed.packet));
  await submitRun(failed.file);
  const success=await exportToWorkspace();
  assert(success.packet.run.id!==failed.packet.run.id,'Retrying must have its own run ID');
  writeFileSync(path.join(lab,'observations.csv'),'case,flagged\n1,1\n2,0\n');
  const observed=readFileSync(path.join(lab,'observations.csv'),'utf8').trim().split('\n').slice(1).reduce((sum,line)=>sum+Number(line.split(',')[1]),0);
  Object.assign(success.packet.run,{status:'completed',summary:'Finished two fixture checks.',data:'Two synthetic references',code:'fixture checker',settings:'DOI only',
   outputs:['observations.csv'],measurements:[{name:'Flagged references',value:observed,unit:'references',output:'observations.csv'}]});
  writeFileSync(success.file,JSON.stringify(success.packet));
  assert(!(await submitRun(success.file)).duplicate,'New measurement was already present');
  assert((await submitRun(success.file)).duplicate,'Re-importing one attempt should be idempotent');
  await page.locator('#plan-back').click();await page.locator('#idea-plan').click();
  await page.locator('#run-list-'+version).click();
  const recorded=page.locator('#run-history-'+version);
  await until(async()=>(await text(recorded)).includes('Finished two fixture checks.')&&(await text(recorded)).includes('The fixture input was missing.'),'both reopened attempts');
  assert((await text(recorded)).includes('observations.csv'),'The measured result lost its output reference');
  assert(readFileSync(planPath).equals(frozenBytes)&&researchFiles.every((file,i)=>readFileSync(file).equals(beforePlanning[i])),'A run changed its plan, evidence or idea');
  const previous=await harness('experiment_run_list',{task_id:verify,brief_id:briefId,version:1});
  assert(previous.runs.length===0,'A run from version 2 appeared on version 1');
  await recorded.evaluate(node=>{
   window.scrollTo(0,0);
   const pane=node.closest('.agent-results'),section=node.closest('.version-runs');
   pane.scrollTop+=section.getBoundingClientRect().top-pane.querySelector('.results-head').getBoundingClientRect().bottom-8;
  });
  await page.screenshot({path:path.join(SHOTS,'experiment-run-history.png')});
  // Reconcile one attempt with the version it actually ran; a failed sibling retains its own history.
  const completedRow=recorded.locator('.plan-run').filter({hasText:success.packet.run.id});
  await completedRow.getByRole('button',{name:'Compare prediction with results'}).click({timeout:3000});
  const comparison=completedRow.locator('.result-comparison');
  await until(async()=>(await text(comparison)).includes(success.packet.protocol.fields.prediction),'the frozen prediction for the completed attempt');
  const visible=await comparison.innerText();
  assert(visible.includes(success.packet.protocol.fields.stopping_rule)&&visible.includes('Flagged references')&&visible.includes('observations.csv'),'The comparison lost the frozen stop or the measured output');
  await comparison.getByLabel('Assessment',{exact:true}).selectOption('inconclusive');
  await comparison.getByLabel('Decision',{exact:true}).selectOption('repeat');
  const reason='Two observations cannot resolve the predicted difference.';
  await comparison.getByLabel('Reason',{exact:true}).fill(reason);
  await comparison.getByLabel('Protocol deviations (optional)',{exact:true}).fill('Only two checks finished.');
  await comparison.getByRole('button',{name:'Save review'}).click();
  await until(async()=>(await text(comparison.locator('.result-reviews'))).includes(reason),'the saved researcher review');
  await completedRow.getByRole('button',{name:'Hide comparison'}).click();
  await page.locator('#plan-back').click();await page.locator('#idea-plan').click();
  await page.locator('#run-list-'+version).click();
  await completedRow.getByRole('button',{name:'Compare prediction with results'}).click();
  await until(async()=>(await text(comparison.locator('.result-reviews'))).includes('Only two checks finished.'),'the reopened decision and deviation');
  const saveCount=saves.length;
  await comparison.getByRole('button',{name:'Export writing packet',exact:true}).click({timeout:3000});
  await until(()=>saves.length===saveCount+1&&calls('writing_packet_export').some(m=>reply(m)?.result?.saved),'the writing packet save panel');
  const archive=saves.at(-1).destination;
  const readMember=name=>execFileSync('unzip',['-p',archive,name],{encoding:'utf8'});
  const map=JSON.parse(readMember('evidence-map.json'));
  assert(map.protocol.version===version&&map.run.id===success.packet.run.id&&map.review.reason===reason,'The writing packet lost the selected protocol, attempt or review.');
  assert(map.literature.length===1&&map.literature[0].retraction==='retracted'&&map.literature[0].resolved==='Excluded from inference after review.','The packet lost the selected evidence decision or retraction warning.');
  const measured=map.run.measurements[0];
  assert(measured.value===observed&&measured.output==='observations.csv'&&measured.unit==='references','A reported value lost its originating output in the packet.');
  assert(readMember('idea_sparse.md').includes(map.literature[0].ref)&&readMember('experimental_log.md').includes(measured.ref),'The reading and experiment notes must identify their evidence-map entries.');
  const independent=await harness('experiment_result_get',{task_id:verify,brief_id:briefId,version,run_id:failed.packet.run.id});
  assert(independent.reviews.length===0,'A review for the completed run appeared on its failed sibling.');
  assert(readFileSync(planPath).equals(frozenBytes)&&researchFiles.every((file,i)=>readFileSync(file).equals(beforePlanning[i])),'Reviewing a result changed its protocol, brief or evidence.');
  await page.locator('#plan-back').click();
  await evidencePane.getByText('Challenge chosen idea',{exact:true}).click();
  await page.locator('#idea-criterion').fill('An independent replication would change this decision.');
  await page.locator('#idea-challenge').click();
  await until(()=>calls('idea_brief_challenge').some(m=>m.params.task_id===verify&&reply(m)?.result),'the accepted challenge');
  await until(()=>events('message',verify).some(e=>e.data.text==='The independent comparison still needs checking.'),'the challenge result');
  await until(()=>events('status',verify).at(-1)?.data.state==='idle','the finished challenge');
  for(const [name,bytes] of savedOutputs)assert(readFileSync(path.join(outputDir,name)).equals(bytes),'The idea workflow replaced '+name);

  // Use the ZIP exported above as an author would. Editing the paragraph reuses that selection.
  chosenWritingPacket=archive;
  await page.locator('[data-agent-tab=report]').click();
  const auditArea=page.locator('#agent-report');
  await auditArea.getByText('Audit a manuscript paragraph',{exact:true}).first().click({timeout:3000});
  await auditArea.getByRole('button',{name:'Choose writing packet'}).click();
  const draft=auditArea.getByLabel('Manuscript paragraph',{exact:true});
  await draft.fill('Flagged references: 1 references [M1].');
  const checkParagraph=auditArea.getByRole('button',{name:'Audit paragraph',exact:true});
  await checkParagraph.click();
  await until(()=>calls('manuscript_paragraph_audit').some(m=>reply(m)?.result?.claims?.length),'the first manuscript audit');
  const firstClaim=reply(calls('manuscript_paragraph_audit').at(-1)).result.claims[0];
  assert(firstClaim.sources.some(source=>source.ref==='M1'&&source.locator.includes('observations.csv')),'The paragraph lost its measurement and output.');
  await draft.fill('The intervention tripled survival in a randomized trial [M1].');
  await checkParagraph.click();
  await until(()=>calls('manuscript_paragraph_audit').length===2&&reply(calls('manuscript_paragraph_audit').at(-1))?.result,'the edited manuscript audit');
  assert(reply(calls('manuscript_paragraph_audit').at(-1)).result.claims[0].status==='needs_review'&&calls('manuscript_packet_open').length===1,'An unrelated trial must need review with the same selected packet.');

  // 4. Archive, Restore and Delete through the real backend --------------------------------------------------------
  const side=page.locator('#sidebar-tasks'),menu=page.locator('.task-menu'),dialog=page.locator('#delete-dialog');
  const row=id=>side.locator('[data-sidebar-task="'+id+'"]');
  const openMenu=async id=>{await row(id).click({button:'right'});await menu.waitFor();};
  await until(async()=>/Report ready|Waiting for your message/.test(await text(row(verify))),'the verify task to finish',30000);
  await page.locator('[data-view=research]').click();
  await openMenu(verify);await menu.locator('[data-action=archive]').click();
  await until(()=>side.locator('.side-archived-toggle').isVisible(),'the Archived list');
  assert(reply(calls('task_archive')[0])?.result?.archived===true&&!(await text(page.locator('#research-tasks'))).includes('Verify my references'),'Archive: '+JSON.stringify(reply(calls('task_archive')[0])));
  await side.locator('.side-archived-toggle').click();
  await openMenu(verify);
  assert((await text(menu.locator('[data-action=archive]')))==='Restore','Restore not offered');
  await menu.locator('[data-action=archive]').click();
  await until(async()=>(await text(page.locator('#research-tasks'))).includes('Verify my references'),'the restored task');
  const runs=path.join(root,'data','research-runs',verify);
  assert(existsSync(runs),'No research-runs folder for the verify task: '+runs);
  await openMenu(verify);await menu.locator('[data-action=delete]').click();
  await until(()=>dialog.locator('#delete-confirm').isVisible(),'the delete dialog');
  const what=await text(dialog);
  assert(what.includes('its report and corpus')&&what.includes('cannot be undone')&&!/branch|merge/i.test(what)&&calls('task_delete_check').length===1&&Object.keys(reply(calls('task_delete_check')[0]).result).sort().join()==='kind,subagents,working','Delete dialog: '+what);
  await dialog.locator('#delete-confirm').click();
  await until(async()=>calls('task_delete').length===1&&!!reply(calls('task_delete')[0])&&await row(verify).count()===0,'the deleted task');
  const deleted=reply(calls('task_delete')[0]).result.deleted;
  assert(JSON.stringify(calls('task_delete')[0].params)===JSON.stringify({task_id:verify})&&deleted.includes(verify)&&(await text(page.locator('#info')))==='Deleted “Verify my references”.','Delete: '+JSON.stringify(deleted));
  assert(!existsSync(runs)&&!(await text(page.locator('#research-tasks'))).includes('Verify my references'),'The research-runs folder or the row is left');

  // Nothing secret left the backend for the page, and research HTTP only went to the sources' own hosts.
  const leaked=toPage.filter(l=>l.includes(FAKE_KEY)||l.includes(FAKE_EMAIL));
  assert(!leaked.length,'A secret reached the page: '+leaked[0]?.slice(0,200));
  const urls=(await harness('harness_urls')).urls;
  const hosts=[...new Set(urls.map(u=>new URL(u).hostname))];
  assert(urls.length>0&&urls.every(u=>u.startsWith('https://'))&&hosts.every(h=>['api.semanticscholar.org','api.openalex.org','export.arxiv.org','arxiv.org','api.crossref.org','api.unpaywall.org','dblp.org','eutils.ncbi.nlm.nih.gov','www.ebi.ac.uk','ieeexploreapi.ieee.org'].includes(h)),'Hosts: '+hosts);
  assert(!urls.some(u=>u.includes(FAKE_KEY)),'The key went into a URL');
  assert(events('research_usage',review).length>0&&events('outputs',review).length>0&&events('citation_report').length>=2,'Research events missing');

  // Light/dark, 320–1280 fit of the research task.
  await page.locator('[data-view=research]').click();await page.locator('[data-open-task="'+review+'"]').click();
  await until(()=>page.locator('#agent-stream .citation-report').first().isVisible(),'the reopened research task');
  const fits=[];
  for(const colorScheme of ['light','dark'])for(const width of [320,768,1280]){await page.emulateMedia({colorScheme});await page.setViewportSize({width,height:900});
   await page.waitForFunction(()=>innerWidth>=1100||!document.querySelector('#agent-view.split')); // The split reader leaves on the next frame.
   const fit=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));assert(fit.scroll<=fit.width,'Overflow '+width+' '+colorScheme);fits.push(fit);
   await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(SHOTS,'research-task-'+colorScheme+'-'+width+'.png')});
   if(await page.locator('[data-agent-tab=conversation]').isVisible())await page.locator('[data-agent-tab=conversation]').click();
   const cite=page.locator('#agent-stream .card.subagent .sub-citation').first();await cite.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(SHOTS,'citation-'+colorScheme+'-'+width+'.png')});}
  await page.emulateMedia({colorScheme:'light'});await page.setViewportSize({width:1280,height:1000});
  assert(!errors.length,'Page errors: '+errors.join(' | '));
  return {checks:'real backend, fake Swift bridge (Keychain, save panel), fixture HTTP: research key and email saved write-only and never shown back, Test, Remove with confirmation; opens on Research with no Code mode control; Literature review, research scope allow/ask/off, research tool cards with source badges and https links, researcher + citation_checker team approved read-only, both running live, citation report verified/mismatch/not found/retracted, report.md and references.bib viewed, Save through the save panel, research call counts, no Review/Merge, listed under Research; Verify my references ('+vrows.join(',')+'); selected retracted Corpus paper exported with its DOI and unexamined source after declining the evidence team; corrected evidence frozen in an idea brief, explicitly generated suggestions and parked decision reopened after a replacement comparison; manual baseline and evidence preserved through assistant drafting, freezing and reopening two protocol versions; a failed external attempt and a completed retry returned to the selected version with a traceable measurement and idempotent import; archive, restore and delete through the real backend with the research-runs folder removed; no secret reached the page or a URL; only source hosts over https; light/dark 320/768/1280 fit',responsiveStates:fits.length,researchUrls:urls.length};
 }catch(error){
  try{await shot('failure');}catch{}
  throw error;
 }finally{child.stdin.end();await new Promise(r=>{const t=setTimeout(()=>{child.kill();r();},8000);child.on('exit',()=>{clearTimeout(t);r();});});rmSync(root,{recursive:true,force:true});}
}
