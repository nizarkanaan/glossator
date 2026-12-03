/* Corpus tab (docs/design/specs/2026-11-20-task-corpus-design.md), from fixture data only: the tab shows on root
   research tasks, unverified references come first, papers carry their verdict in words, search, filters and sort
   work by keyboard, values stay literal and links https only, and it refetches after a `corpus` event. */
import {install,requests,push,assert,text,fit,ev,resetSeq} from './research-fixture.mjs';
const XSS='<img src=x onerror="window.pwned=1">';
const rec=(i,extra={})=>({v:1,title:'Corpus paper '+i,authors:['Ada Example','Bo Sample'],year:2010+i,venue:'Fixture Journal',doi:'10.5555/corpus.'+i,arxiv_id:null,abstract:null,citation_count:i*10,url:'https://example.org/p/'+i,oa_url:null,retracted:false,sources:['crossref'],...extra});
const entry=(i,check=null,extra={})=>({selection_id:'fixture-'+i,paper:rec(i,extra),found:[{tool:'research_search',query:'query '+i,member:i%2?'Researcher':'Orchestrator',at:'2026-11-20T10:00:00Z'}],check});
const CORPUS={v:1,updated_at:'2026-11-20T10:00:00Z',full:false,incomplete:1,
 papers:[entry(0,{status:'verified',by:'orchestrator'}),entry(1,null,{title:XSS+' title',url:'javascript:window.pwned=1',oa_url:'https://example.org/oa/1.pdf'}),
  entry(2,{status:'retracted',by:'orchestrator'},{retracted:true}),...Array.from({length:55},(_,i)=>entry(3+i))],
 unverified:[{key:'title:x',reference:{title:'A mismatched '+XSS+' reference',authors:['Bo Sample'],year:2012},status:'mismatch',fields:['year'],closest:rec(90,{year:2015,url:'javascript:window.pwned=1'}),by:'orchestrator'},
  {key:'title:y',reference:{raw:'Nobody, A. (2031). An invented paper.'},status:'not_found',fields:[],closest:null,by:'member'}]};

export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 resetSeq();
 const history=[ev('r1','status',{state:'idle',detail:'',queue_position:null,reason:null}),ev('r1','message',{role:'assistant',text:'Done.',final:true},'m1')];
 const task={id:'r1',mode:'agent',kind:'research',project_id:null,title:'Synthetic corpus task',status:'idle',provider:'codex',model:null};
 const column={id:'design',name:'Study design',instruction:'Identify the study design.',numeric:false};
 const previous={table:{started_at:'t0',columns:[column],counts:{cells:1,resolved:1},rows:[{id:'r1',paper:rec(5),cells:{design:{status:'resolved',resolved:{value:'Lab study'},values:{}}}}]},presets:[column]};
 await install(page,url,{researchRows:[task,{...task,id:'r2',title:'Second question'}],history:{r1:history},corpora:{r1:CORPUS,r2:CORPUS},tables:{presets:[column],started:{...previous,table:{...previous.table,rows:[]}}}});
 // Tabs are tested in a narrow window; wide windows show the split reader (display-ui, reader-ui).
 await page.setViewportSize({width:1000,height:900});
 await page.locator('[data-view=research]').click();
 await page.locator('[data-open-task=r1]').click();
 const tabs=page.locator('#agent-tabs');
 await tabs.waitFor();
 assert(await tabs.isVisible(),'Corpus tabs on a research task');
 assert((await page.locator('[data-agent-tab=conversation]').getAttribute('aria-pressed'))==='true','Conversation first');
 assert((await requests(page,'task_corpus')).length===0,'Corpus fetched before the tab opened');

 // Keyboard: open the Corpus tab.
 await page.locator('[data-agent-tab=corpus]').focus();await page.keyboard.press('Enter');
 const box=page.locator('#agent-corpus');
 await page.waitForFunction(()=>document.querySelectorAll('#agent-corpus .corpus-paper').length>0);
 assert(await page.locator('#agent-stream').isHidden()&&await page.locator('#agent-composer').isHidden(),'Conversation hidden on Corpus');
 const summary=await text(box.locator('.corpus-summary'));
 assert(summary==='58 papers · 1 verified · 2 references not verified','Summary: '+summary);
 assert((await text(box)).includes('Some earlier results could not be read'),'Incomplete note');

 // Unverified references come first, status in words, values literal, closest record never verified.
 assert(await page.evaluate(()=>{const u=document.querySelector('#agent-corpus .corpus-unverified'),l=document.querySelector('#agent-corpus .corpus-list');return !!(u&&l&&u.compareDocumentPosition(l)&Node.DOCUMENT_POSITION_FOLLOWING);}),'Unverified first');
 const u=await text(box.locator('.corpus-unverified'));
 assert(u.includes('References not verified (2)')&&u.includes('Not verified: differs from the published record in year')&&u.includes('A mismatched '+XSS+' reference')&&u.includes('Closest record: Corpus paper 90')&&u.includes('Not verified: not found in the sources checked')&&u.includes('Nobody, A. (2031). An invented paper.'),'Unverified text: '+u);

 // Papers: verdict words, provenance, literal text, https-only links, 50 shown then all.
 const papers=box.locator('.corpus-paper');
 assert(await papers.count()===50,'Collapsed to 50');
 assert((await text(papers.nth(0))).includes('Verified')&&(await text(papers.nth(0))).includes('Found by Orchestrator (search “query 0”).'),'Verified paper');
 assert((await text(papers.nth(1))).includes(XSS+' title')&&(await text(papers.nth(1))).includes('Not checked'),'Literal unchecked paper');
 assert((await text(papers.nth(2))).includes('Retracted: do not cite'),'Retracted paper');
 const links=await box.locator('a').evaluateAll(as=>as.map(a=>a.getAttribute('href')));
 assert(links.length&&links.every(h=>h.startsWith('https://')),'Non-https link: '+JSON.stringify(links));
 await page.locator('#corpus-more').click();
 assert(await papers.count()===58,'Show all');

 // Filters are toggle buttons with counts.
 assert((await text(page.locator('#corpus-filter-verified')))==='Checked 2','Checked filter count');
 await page.locator('#corpus-filter-verified').click();
 assert((await page.locator('#corpus-filter-verified').getAttribute('aria-pressed'))==='true','Filter pressed');
 assert(await papers.count()===2&&(await text(box.locator('.corpus-count')))==='Showing 2 of 58 papers','Checked filter');
 await page.locator('#corpus-filter-open').click();
 assert(await papers.count()===1,'Open access filter');
 await page.locator('#corpus-filter-all').click();

 // Search keeps focus while typing; sort by most cited.
 await page.locator('#corpus-search').focus();await page.keyboard.type('paper 5');
 assert(await page.evaluate(()=>document.activeElement?.id)==='corpus-search','Search keeps focus');
 const found=await papers.count();
 assert(found===9&&(await text(box.locator('.corpus-count')))==='Showing 9 of 58 papers','Search results: '+found);
 await page.locator('#corpus-search').fill('');
 await page.locator('#corpus-sort').selectOption('cited');
 assert((await text(papers.nth(0).locator('.paper-title'))).includes('Corpus paper 57'),'Most cited first');
 await page.locator('#corpus-search').fill('no such paper');
 assert((await text(box)).includes('No papers match.'),'No match message');
 await page.locator('#corpus-search').fill('');

 // A corpus event refetches (debounced) while the tab is open.
 const before=(await requests(page,'task_corpus')).length;
 await push(page,[ev('r1','corpus',{papers:59,unverified:2})]);
 await page.waitForFunction(n=>window.rFixture.requests.filter(r=>r.method==='task_corpus').length>n,before,{timeout:5000});

 // A corpus event that lands while a fetch is still out triggers a fresh fetch afterwards (the live run showed 0 papers).
 {const n=(await requests(page,'task_corpus')).length;
  await page.evaluate(()=>{window.rFixture.hold.task_corpus=true;});
  await push(page,[ev('r1','corpus',{papers:60,unverified:2})]);
  await page.waitForFunction(k=>window.rFixture.requests.filter(r=>r.method==='task_corpus').length>k,n,{timeout:5000});
  await push(page,[ev('r1','corpus',{papers:61,unverified:2})]);
  await page.waitForTimeout(1500);
  await page.evaluate(()=>{const f=window.rFixture;f.hold.task_corpus=false;for(const r of f.held.splice(0))f.respond(r,{v:1,papers:[],unverified:0,full:[]});});
  await page.waitForFunction(k=>window.rFixture.requests.filter(r=>r.method==='task_corpus').length>k+1,n,{timeout:5000});}
 // The tab row stays pinned while the list scrolls, and a switch made there starts the new tab at its top.
 await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight));
 assert(Math.abs(await page.evaluate(()=>document.getElementById('agent-tabs').getBoundingClientRect().top))<=1,'Tabs pinned');
 // Back to Conversation; the tab row is not shown for a project task's view.
 await page.locator('[data-agent-tab=conversation]').click();
 assert(await page.locator('#agent-stream').isVisible()&&await box.isHidden(),'Conversation again');
 assert(await page.evaluate(()=>innerHeight+scrollY>=document.documentElement.scrollHeight-2),'Conversation opens at its end');

 await page.locator('[data-agent-tab=corpus]').click();
 const fits=await fit(page,'corpus',null,process.env.GLOSSATOR_SHOTS?true:false);
 // A selected comparison is task-local, works with uncited papers, and preserves the existing table until confirmed.
 const compare=box.getByRole('button',{name:'Compare selected papers',exact:true});
 assert(await compare.count()===1,'Corpus must offer Compare selected papers');
 assert(await compare.isDisabled(),'No selection should disable Compare');
 await page.locator('#corpus-sort').selectOption('found');
 const pick=i=>box.getByRole('checkbox',{name:'Select Corpus paper '+i,exact:true});
 await pick(0).check();
 await page.locator('#corpus-filter-unchecked').click();
 await page.locator('#corpus-search').fill('Corpus paper 3');
 await pick(3).check();
 await page.locator('[data-sidebar-task=r2]').click();
 await page.locator('[data-agent-tab=corpus]').click();
 await pick(0).waitFor();
 assert(await compare.isDisabled()&&!await pick(0).isChecked(),'Selection leaked to another research question');
 await box.getByRole('button',{name:'Show all 58 papers'}).click();
 const boxes=box.getByRole('checkbox');
 await boxes.evaluateAll(inputs=>inputs.slice(0,50).forEach(i=>i.click()));
 assert(await boxes.nth(50).isDisabled()&&await boxes.nth(49).isEnabled(),'Fifty papers should be the maximum; selected papers must stay removable');
 await boxes.nth(49).uncheck();
 assert(await boxes.nth(50).isEnabled(),'Removing a paper must make room for another');
 await box.getByRole('button',{name:'Clear selection'}).click();
 await pick(4).check();
 await compare.click();
 assert(await page.locator('#agent-evidence').getByRole('button',{name:'Fill table',exact:true}).isVisible(),'First comparison should open the column picker');
 await page.locator('#agent-evidence').getByRole('button',{name:'Cancel',exact:true}).click();
 await page.locator('[data-sidebar-task=r1]').click();
 await page.locator('[data-agent-tab=corpus]').click();
 await pick(3).waitFor();
 assert(await pick(3).isChecked()&&await pick(0).count()===0,'Filtered selection did not survive returning to the task');
 // The checker can update a hidden selected entry without changing either Corpus count.
 await page.evaluate(()=>{const p=window.rFixture.corpora.r1.papers[0];p.paper.title='Revised title';p.check.status='retracted';});
 const reads=(await requests(page,'task_corpus')).length;
 await push(page,[ev('r1','corpus',{papers:61,unverified:2})]);
 await page.waitForFunction(n=>window.rFixture.requests.filter(r=>r.method==='task_corpus').length>n,reads,{timeout:5000});
 await page.evaluate(table=>{window.rFixture.tableNow=table;},previous);
 await compare.click();
 const evidence=page.locator('#agent-evidence');
 const replace=evidence.getByRole('button',{name:'Replace table and fill',exact:true});
 await replace.waitFor();
 assert((await text(evidence)).includes('2 selected papers')&&await replace.isDisabled(),'Show the chosen count and wait for scope approval');
 await evidence.getByText('2 selected papers',{exact:true}).click();
 assert(await evidence.getByText('Revised title (retracted)',{exact:true}).isVisible(),'Compare must show current titles and new retractions even for a filtered-out paper');
 await evidence.getByRole('button',{name:'Cancel',exact:true}).click();
 await page.locator('[data-agent-tab=evidence]').click();
 assert((await text(evidence)).includes('Lab study')&&(await requests(page,'table_start')).length===0,'Cancelling the comparison lost a prior decision');
 await page.locator('[data-agent-tab=details]').click();
 await page.getByRole('button',{name:'Approve scope',exact:true}).click();
 await page.locator('[data-agent-tab=corpus]').click();
 await pick(32).check();
 await page.evaluate(()=>{const c=window.rFixture.corpora.r1;c.papers=c.papers.filter(p=>p.selection_id!=='fixture-32');});
 await push(page,[ev('r1','corpus',{papers:57,unverified:2})]);
 const remove=box.getByRole('button',{name:'Remove unavailable papers'});
 await remove.waitFor();
 assert(await compare.isDisabled()&&await pick(3).isChecked(),'Missing papers must block the comparison until removed by the researcher');
 await remove.click();
 await compare.click();
 assert((await requests(page,'table_start')).length===0&&(await requests(page,'agent_message')).length===0,'Previewing the selection started a comparison');
 await replace.click();
 await page.waitForFunction(()=>window.rFixture.requests.some(r=>r.method==='agent_message'));
 const [start]=await requests(page,'table_start');
 assert(start.task_id==='r1'&&start.rows==='selected'&&start.columns[0].id==='design'&&JSON.stringify(start.paper_ids)===JSON.stringify(['fixture-0','fixture-3']),'Only the selected papers may go to the table: '+JSON.stringify(start));
 // Library workflows: Import BibTeX (.bib) and Export PRISMA-S log in the Corpus tab.
 await page.locator('[data-agent-tab=corpus]').click();
 await page.locator('#corpus-import-bibtex').click();
 await box.locator('.corpus-note').filter({hasText:'BibTeX import cancelled.'}).waitFor();
 await page.evaluate(()=>{
  const c=JSON.parse(JSON.stringify(window.rFixture.corpora.r1));
  c.papers.unshift({selection_id:'bib-1',paper:{v:1,title:'Zotero Imported Study',authors:['Clara Müller'],year:2024,venue:'Systems Journal',doi:'10.5555/zotero.1',arxiv_id:null,abstract:null,citation_count:null,url:'https://doi.org/10.5555/zotero.1',oa_url:null,retracted:false,sources:['bibtex_import']},found:[{tool:'bibtex_import',query:'zotero.bib',member:'Imported',at:'2026-12-03T11:00:00Z'}],check:null});
  window.rFixture.bibtexImport={corpus:c,imported:1,merged:0,skipped:0,parsed:1,name:'zotero.bib'};
 });
 await page.locator('#corpus-import-bibtex').click();
 await box.locator('.corpus-note').filter({hasText:'Imported 1 paper added from zotero.bib.'}).waitFor();
 await page.locator('#corpus-search').fill('');
 await page.locator('#corpus-filter-all').click();
 assert((await text(box)).includes('Zotero Imported Study')&&(await text(box)).includes('BibTeX import “zotero.bib”'),'Imported BibTeX paper rendered with provenance');
 await page.locator('#corpus-export-prisma').click();
 await box.locator('.corpus-note').filter({hasText:'Saved PRISMA-S search log.'}).waitFor();
 const [prismaReq]=await requests(page,'prisma_log_export');
 assert(prismaReq.task_id==='r1','PRISMA-S export targets current task');
 // Local PDF attachment & removal on a Corpus paper.
 const firstPaper=box.locator('.corpus-paper').first();
 await firstPaper.getByRole('button',{name:'Attach PDF',exact:true}).click();
 await firstPaper.getByText('PDF attached: paywall2024.pdf',{exact:true}).waitFor();
 const [pdfAttachReq]=await requests(page,'corpus_pdf_attach');
 assert(pdfAttachReq.task_id==='r1'&&pdfAttachReq.selection_id==='bib-1','Attach PDF RPC: '+JSON.stringify(pdfAttachReq));
 await firstPaper.getByRole('button',{name:'Remove PDF',exact:true}).click();
 await firstPaper.getByRole('button',{name:'Attach PDF',exact:true}).waitFor();
 const [pdfRemoveReq]=await requests(page,'corpus_pdf_remove');
 assert(pdfRemoveReq.task_id==='r1'&&pdfRemoveReq.selection_id==='bib-1','Remove PDF RPC: '+JSON.stringify(pdfRemoveReq));
 // PRISMA 2020 Corpus screening (Include / Exclude + reason) and Study Continuity (Carry selected to new study).
 await firstPaper.getByRole('button',{name:'Include',exact:true}).click();
 await box.locator('.corpus-note').filter({hasText:'Marked paper Included.'}).waitFor();
 assert((await text(page.locator('#corpus-filter-included')))==='Included 1','Included filter count updated');
 await firstPaper.getByRole('button',{name:'Exclude',exact:true}).click();
 await firstPaper.locator('.corpus-screen-reason').fill('Out of scope');
 await firstPaper.getByRole('button',{name:'Save reason',exact:true}).click();
 await box.locator('.corpus-note').filter({hasText:'Marked paper Excluded (Out of scope).'}).waitFor();
 assert((await text(page.locator('#corpus-filter-excluded')))==='Excluded 1','Excluded filter count updated');
 await box.locator('#corpus-carry-forward').click();
 await page.locator('#corpus-carry-title').fill('Follow-up Systematic Study');
 await page.locator('#corpus-carry-submit').click();
 await box.locator('.corpus-note').filter({hasText:'Created follow-up study “Follow-up Systematic Study” with 2 papers.'}).waitFor();
 const [carryReq]=await requests(page,'corpus_carry_forward');
 assert(carryReq.task_id==='r1'&&carryReq.title==='Follow-up Systematic Study'&&carryReq.paper_ids.length===2,'Carry forward RPC: '+JSON.stringify(carryReq));
 assert(!errors.length,'Page errors: '+errors.join('; '));
 assert(!(await page.evaluate(()=>window.pwned)),'Script ran');
 return {checks:'corpus tab, unverified references, verdict words, provenance, literal text, https links, 50 then all, filters, search, sort, live refetch, task-local selection across filters, selection limit and clear, selected rows in Evidence after explicit replacement and scope approval, responsive fit',fits:fits.length};
}
