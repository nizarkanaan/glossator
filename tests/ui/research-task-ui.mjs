/* Research tasks, the Research page and sidebar, presets, the scope research section and research teams, against a
   fake bridge only (docs/design/specs/research/tasks.md). Glossator is research only: no Code mode controls. */
import {install,requests,push,assert,text,fit,ev,evFor,resetSeq} from './research-fixture.mjs';
export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 resetSeq();
 const research=[{id:'r-dup',mode:'agent',kind:'research',project_id:null,title:'Duplicated research row',status:'completed',provider:'codex',model:null},{id:'r-old',mode:'agent',kind:'research',project_id:null,title:'Earlier <b>review</b>',status:'idle',provider:null,model:null}];
 // Detailed: the research team checks need the full team and subagent cards, which the default Simple conversation folds.
 await install(page,url,{researchRows:research,display:{detail:'detailed'}});
 const nav=page.locator('[data-view=research]');

 // The app opens on Research: no Code mode switch, no project picker, no New code task.
 assert(await nav.getAttribute('aria-pressed')==='true'&&(await text(page.locator('#heading')))==='Research'&&await page.locator('#research-desk').isVisible(),'Research is not the first page');
 assert(await page.locator('[data-view=tasks],.mode-switch,#project-picker,.project-nav,[data-action=choose],#task-desk,#task-detail,#review-view').count()===0,'Code mode controls in the page');
 assert(await page.getByRole('button',{name:'Code',exact:true}).count()===0&&!(await text(page.locator('body'))).includes('New code task'),'Code mode button or New code task shown');
 assert((await text(page.locator('#sidebar-new')))==='New research question','Sidebar new button');
 // The Research entry lists research tasks once each.
 assert((await text(nav)).includes('Research')&&(await text(page.locator('#research-nav-count')))==='2','Research entry count: '+await text(nav));
 await nav.click();
 assert(await nav.getAttribute('aria-pressed')==='true'&&(await text(page.locator('#heading')))==='Research','Research view');
 const list=await text(page.locator('#research-tasks'));
 assert(list.includes('Earlier <b>review</b>')&&await page.locator('#research-tasks b').count()===0&&(await page.locator('#research-tasks .desk-task').count())===2,'Research list: '+list);
 assert(list.includes('Orchestrator on Codex')&&list.includes('your default provider')&&!list.includes('project'),'Research row text: '+list);
 assert((await page.locator('#new-task').textContent())==='New research question','Research new button');

 // New research question: no kind choice and no project field, presets shown.
 await page.locator('#new-task').click();
 assert((await text(page.locator('#heading')))==='New research question','New question heading');
 assert(await page.locator('input[name=new-kind],#new-kind,#new-agent-project').count()===0&&await page.locator('#new-presets').isVisible(),'Research fields');
 assert((await text(page.locator('#new-mode-note'))).includes('only read')&&(await text(page.locator('#new-mode-note'))).includes('report and a BibTeX file'),'Research note');
 // Literature review by keyboard: an empty topic never leaves the page.
 await page.locator('input[name=new-preset][value=literature_review]').focus();await page.keyboard.press('Space');
 assert((await text(page.locator('#new-goal-label')))==='Topic of the review','Preset label');
 await page.getByRole('button',{name:'Review scope',exact:true}).click();
 assert((await requests(page,'scope_default')).length===0,'Empty topic sent');
 assert((await page.locator('#new-goal').evaluate(i=>i.validationMessage)).includes('topic of the review'),'Topic validation');
 await page.locator('#new-goal').fill('synthetic <i>retrieval</i> methods');
 assert(await page.locator('#new-preview').isVisible()&&(await text(page.locator('#new-preview-text'))).startsWith('Write a literature review on: synthetic <i>retrieval</i> methods'),'Preview');
 assert((await text(page.locator('#new-preview-text'))).includes('citation checker'),'Preview asks for the checker');
 // The draft survives leaving and coming back.
 await page.locator('[data-view=settings]').click();await nav.click();await page.locator('#new-task').click();
 assert(await page.locator('input[name=new-preset][value=literature_review]').isChecked()&&(await page.locator('#new-goal').inputValue())==='synthetic <i>retrieval</i> methods','Draft lost');
 await page.getByRole('button',{name:'Review scope',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('#new-agent-scope .scope-editor'));
 assert(JSON.stringify(await requests(page,'scope_default'))===JSON.stringify([{}]),'scope_default params');
 const note=await text(page.locator('#new-agent-scope-note'));
 assert(note.includes('Literature review · Orchestrator on')&&note.includes('research sources only')&&!note.includes('project'),'Scope note: '+note);
 // The research scope editor: a source per row, no project, commands or network fieldsets.
 const legends=await page.locator('#new-agent-scope legend').allTextContents();
 assert(JSON.stringify(legends)===JSON.stringify(['Research sources','Search and time limit']),'Legends: '+JSON.stringify(legends));
 const unpaywall=page.getByLabel('Unpaywall',{exact:true});
 assert(await unpaywall.inputValue()==='ask'&&await page.getByLabel('arXiv',{exact:true}).inputValue()==='allow','Research defaults');
 assert((await text(page.locator('#new-agent-scope .research-scope'))).includes('Needs your key or email in Settings'),'Unusable source hint');
 await unpaywall.selectOption('off');await page.getByLabel('Crossref',{exact:true}).selectOption('ask');
 await page.getByRole('button',{name:'Create task',exact:true}).click();
 await page.waitForFunction(()=>!document.querySelector('#agent-view').hidden);
 const create=(await requests(page,'agent_create'))[0];
 assert(!('project_id' in create)&&!('kind' in create)&&create.title==='Literature review: synthetic <i>retrieval</i> methods'&&!('provider' in create),'agent_create: '+JSON.stringify(create));
 assert(JSON.stringify(create.scope.research.sources)===JSON.stringify({semantic_scholar:'allow',openalex:'allow',arxiv:'allow',crossref:'ask',unpaywall:'off',fulltext:'ask'})&&create.scope.projects.length===0,'Research scope sent: '+JSON.stringify(create.scope));
 assert((await page.evaluate(()=>window.rFixture.requests.map(r=>r.method))).every(m=>!['switch_project','select_task','choose_project'].includes(m)),'A project or desk request was sent');
 assert((await page.locator('#agent-message').inputValue()).startsWith('Write a literature review on: synthetic <i>retrieval</i> methods'),'First message not waiting in the composer');
 assert(await page.locator('#breadcrumb').count()===0&&(await page.locator('#agent-back').textContent())==='← Research','Research back label, no breadcrumb');
 // Scope chips name the research sources and say there are no files or commands.
 const chips=await page.locator('#agent-scope .scope-chips').allTextContents();
 assert(chips[0].includes('Research: Semantic Scholar, OpenAlex, arXiv')&&chips[0].includes('Research, asks first: Crossref')&&chips[0].includes('No files or commands')&&!chips[0].includes('Unpaywall'),'Chips: '+chips[0]);
 // Editing the scope sends the whole document back with only the changed source, still without project files.
 await page.getByRole('button',{name:'Edit scope',exact:true}).click();
 assert(JSON.stringify(await page.locator('#agent-scope-editor legend').allTextContents())===JSON.stringify(['Research sources','Search and time limit']),'Edit legends');
 await page.locator('#agent-scope-editor').getByLabel('Crossref',{exact:true}).selectOption('allow');
 await page.locator('#agent-scope-editor').getByRole('button',{name:'Save scope',exact:true}).click();
 await page.waitForFunction(()=>window.rFixture.requests.some(r=>r.method==='scope_update'));
 const upd=(await requests(page,'scope_update'))[0].scope;
 assert(JSON.stringify(upd.research.sources)===JSON.stringify({semantic_scholar:'allow',openalex:'allow',arxiv:'allow',crossref:'allow',unpaywall:'off',fulltext:'ask'})&&upd.projects.length===0&&upd.commands.workspace==='deny','scope_update: '+JSON.stringify(upd));
 await page.locator('#agent-back').click();
 assert((await text(page.locator('#heading')))==='Research'&&(await text(page.locator('#research-tasks'))).includes('Literature review: synthetic'),'Back to Research');

 // Verify my references: the bibliography is required and goes into the message unchanged.
 await page.locator('#new-task').click();
 await page.locator('input[name=new-preset][value=verify_references]').check();
 assert(await page.locator('#new-bib').isVisible()&&(await text(page.locator('#new-goal-label'))).includes('optional'),'Bibliography field');
 await page.locator('#new-title').fill('Check my <script>refs</script>');
 await page.getByRole('button',{name:'Review scope',exact:true}).click();
 assert((await requests(page,'scope_default')).length===1&&(await page.locator('#new-bib').evaluate(i=>i.validationMessage)).includes('Paste the references'),'Empty bibliography sent');
 const bib='Example, A. (2021). A synthetic paper. Fixture Journal.\n@article{x, title={<img src=x onerror="window.pwned=1">}}';
 await page.locator('#new-bib').fill(bib);
 assert((await text(page.locator('#new-preview-text'))).endsWith('References:\n'+bib),'Bibliography not in the message');
 await page.getByRole('button',{name:'Review scope',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('#new-agent-scope .scope-editor'));
 await page.getByRole('button',{name:'Create task',exact:true}).click();
 await page.waitForFunction(()=>window.rFixture.requests.filter(r=>r.method==='agent_create').length===2&&!document.querySelector('#agent-view').hidden);
 assert((await requests(page,'agent_create'))[1].title==='Check my <script>refs</script>','Typed title');
 assert((await page.locator('#agent-message').inputValue()).endsWith(bib),'Bibliography message');

 // A research team: members only read, with no access control to change, and no Review changes.
 await page.evaluate(()=>{window.rFixture.history.N3=[];});
 await nav.click();await page.locator('[data-open-task=N3]').click();
 await push(page,[ev('N3','status',{state:'paused_team',detail:'',queue_position:null,reason:null}),
  ev('N3','team_proposed',{team_id:'tm1',summary:'Search, then check.',budget:null,members:[{member_id:'m1',role:'researcher',brief:'Search sources.',provider:'codex',model:null,access:'read',default:true},{member_id:'m2',role:'citation_checker',brief:'Check every reference.',provider:'codex',model:null,access:'read',default:true}]}),
  ev('N3','subagent_started',{team_id:'tm1',member_id:'m2',task_id:'N3-c',role:'citation_checker',provider:'codex',model:null,access:'read',brief:'Check every reference.',state:'running'})]);
 await page.waitForFunction(()=>document.querySelector('#agent-stream .team-member[data-member=m2]'));
 assert((await text(page.locator('#agent-stream .team-member[data-member=m2] h4')))==='Citation checker','Citation checker title');
 assert(await page.locator('#agent-stream .team-member [id$=-access]').count()===0&&(await text(page.locator('#agent-stream .card.team'))).includes('Every member only reads'),'Access offered in a research team');
 const sub=page.locator('#agent-stream .card.subagent');
 assert((await text(sub)).includes('Citation checker')&&(await text(sub)).includes('Read only')&&await sub.getByRole('button',{name:/Review/}).count()===0,'Review offered for a research subagent');

 // With no task at all, the Research page says how to start and New research question opens the form.
 await page.evaluate(()=>{window.rFixture.requests.length=0;});
 const fits=await fit(page,'research-task',async()=>{await nav.click();},true);
 const fitsNew=await fit(page,'research-new',async()=>{await nav.click();await page.locator('#new-task').click();},true);
 await install(page,url,{researchRows:[]});
 assert(await page.locator('#research-empty').isVisible()&&(await text(page.locator('#sidebar-tasks'))).includes('No research questions yet.'),'Empty research page');
 assert(!(await page.locator('#new-task').isDisabled()),'New task disabled without tasks');
 await page.locator('#new-task').click();
 assert(await page.locator('input[name=new-preset][value=question]').isChecked()&&!(await page.locator('#propose-task').isDisabled()),'Empty new question form');

 // The challenge keeps the researcher's two inputs together through drafting, approval and the actual first turn.
 const challenge=page.getByRole('radio',{name:'Challenge my research idea',exact:true});
 assert(await challenge.count()===1,'New research questions must offer Challenge my research idea');
 await challenge.check();
 const idea='An adaptive threshold reduces failed handovers.';
 const criterion='An earlier study beats the tuned baseline at the same ping-pong rate.';
 const ideaField=page.getByLabel('Your research idea',{exact:true});
 const criterionField=page.getByLabel('What earlier result would make you change or drop this idea?',{exact:true});
 const reviewScope=page.getByRole('button',{name:'Review scope',exact:true});
 await ideaField.fill(idea);
 await reviewScope.click();
 assert(await criterionField.evaluate(field=>!field.validity.valid)&&(await requests(page,'scope_default')).length===0,'A challenge needs the researcher’s comparison criterion');
 await page.getByRole('radio',{name:'Open question',exact:true}).check();
 await reviewScope.click();
 await page.getByRole('button',{name:'Back',exact:true}).click();
 await challenge.check();
 await criterionField.fill(criterion);
 const preview=page.locator('#new-preview-text');
 const prompt=await text(preview);
 assert(prompt.includes(idea)&&prompt.includes(criterion)&&prompt.includes('citation checker'),'Preview is missing a researcher input or citation check');
 assert(prompt.includes('metadata only')&&prompt.includes('overlap undetermined')&&prompt.includes('Leave that decision to me'),'The challenge must distinguish unread evidence and preserve the researcher’s decision');
 await page.getByRole('radio',{name:'Related work',exact:true}).check();
 assert(!(await text(preview)).includes(criterion)&&await criterionField.isHidden(),'The challenge criterion leaked into Related work');
 await challenge.check();
 await page.locator('[data-view=settings]').click();
 await page.locator('#sidebar-new').click();
 assert(await challenge.isChecked()&&await criterionField.inputValue()===criterion&&await text(preview)===prompt,'Challenge draft lost during navigation');
 const challengeSizes=await fit(page,'idea-challenge',null,true,[320,390,1280]);
 await ideaField.fill('a'.repeat(5900));
 await reviewScope.click();
 assert((await requests(page,'scope_default')).length===1,'An oversized challenge advanced to scope review');
 await ideaField.fill(idea);
 await reviewScope.click();
 await page.getByRole('button',{name:'Create task',exact:true}).click();
 await page.getByRole('button',{name:'Approve scope',exact:true}).waitFor();
 assert(await page.locator('#agent-message').inputValue()===prompt&&await page.locator('#agent-send').isDisabled(),'Challenge did not wait for scope approval with the previewed text');
 await page.getByRole('button',{name:'Approve scope',exact:true}).click();
 assert((await requests(page,'agent_message')).length===0,'Approving the scope sent the challenge automatically');
 await page.locator('#agent-send').click();
 const sent=await requests(page,'agent_message');
 assert(sent.length===1&&sent[0].text===prompt,'The first challenge message differed from the preview');

 // Replies keep their place, and each task keeps its own cards. Every task's log starts at seq 1 and every task's
 // first message is user_u1, so a node cache shared between tasks shows one task's cards in another. A restarted
 // Claude session numbered its replies from msg_1 again, so turn 4's reply must not replace turn 1's.
 const R_TITLE='Deep reinforcement learning for RAN slice resource allocation in O-RAN networks';
 const rEv=evFor('R'),cEv=evFor('C'),xEv=evFor('X');
 const spent=n=>({charge_kind:'reported',tokens:n,used:n,budget:null});
 await install(page,url,{display:{detail:'detailed'},researchRows:[
  {id:'R',mode:'agent',kind:'research',project_id:null,title:R_TITLE,status:'idle',provider:'claude',model:null},
  {id:'C',mode:'agent',kind:'research',project_id:null,parent_task_id:'R',role:'citation_checker',provider:'codex',model:null,title:'Citation checker: Call claims_pending, judge every claim only against its source abstract',status:'completed'},
  {id:'X',mode:'agent',kind:'research',project_id:null,title:'Restarted reply',status:'idle',provider:'claude',model:null}],
  history:{
   // More than a screen of messages above the child's card, one of them still streaming, and some below it.
   R:[rEv('message',{role:'user',text:'R question'},'user_u1'),rEv('budget',spent(100)),
    ...Array.from({length:30},(_,i)=>rEv('message',{role:'assistant',text:'Earlier step '+(i+1),final:true},'pre'+i)),
    rEv('message_delta',{role:'assistant',text_delta:'Growing reply'},'grow'),
    rEv('subagent_started',{task_id:'C',role:'citation_checker',provider:'codex',model:null,access:'read',brief:'Check every claim.',state:'running'}),
    rEv('subagent_finished',{task_id:'C',state:'completed'}),
    ...Array.from({length:10},(_,i)=>rEv('message',{role:'assistant',text:'Later step '+(i+1),final:true},'post'+i))],
   C:[cEv('message',{role:'user',text:'CHILD BRIEF'},'user_u1'),cEv('budget',spent(999))],
   X:[xEv('message',{role:'user',text:'First question'},'user_u1','u1'),xEv('reasoning',{text:'First thought'},'rs_2','u1'),xEv('message',{role:'assistant',text:'First answer',final:true},'msg_1','u1'),
    xEv('message',{role:'user',text:'Fourth question'},'user_u4','u4'),xEv('reasoning',{text:'Fourth thought'},'rs_2','u4'),xEv('message',{role:'assistant',text:'Fourth answer',final:true},'msg_1','u4')]}});
 const keys=()=>page.evaluate(()=>[...document.querySelectorAll('#agent-stream [data-item]')].map(n=>n.dataset.item));
 await nav.click();await page.locator('[data-open-task=X]').click();
 await page.waitForFunction(()=>document.querySelector('#agent-stream').textContent.includes('Fourth answer'));
 assert(JSON.stringify(await keys())===JSON.stringify(['user_u1','rs_2','msg_1','user_u4','rs_2@u4','msg_1@u4']),'Colliding reply and reasoning keys: '+JSON.stringify(await keys()));
 assert((await text(page.locator('#agent-stream [data-item=msg_1]'))).includes('First answer'),'Turn 1 reply replaced: '+await text(page.locator('#agent-stream [data-item=msg_1]')));
 assert((await text(page.locator('#agent-stream [data-item="msg_1@u4"]'))).includes('Fourth answer'),'Turn 4 reply missing');
 assert((await text(page.locator('#agent-stream [data-item=rs_2]'))).includes('First thought')&&(await text(page.locator('#agent-stream [data-item="rs_2@u4"]'))).includes('Fourth thought'),'Colliding reasoning: '+await text(page.locator('#agent-stream [data-item=rs_2]')));
 await push(page,[xEv('message',{role:'user',text:'Seventh question'},'user_u7','u7'),xEv('message_delta',{role:'assistant',text_delta:'Partial'},'msg_1','u7')]);
 await page.waitForFunction(()=>document.querySelector('#agent-stream [data-item="msg_1@u7"]'));
 const live=await keys();
 assert(live[live.length-1]==='msg_1@u7'&&(await text(page.locator('#agent-stream [data-item="msg_1@u7"]'))).includes('Writing…'),'Streaming reply in turn 7: '+JSON.stringify(live));
 assert((await text(page.locator('#agent-stream [data-item=msg_1]'))).includes('First answer'),'Turn 7 delta replaced turn 1');
 // Open the parent, then its child, then the parent again: each shows its own question and token line.
 await nav.click();await page.locator('[data-open-task=R]').click();
 await page.waitForFunction(()=>document.querySelector('#sub-open-C'));
 await page.locator('#sub-open-C').click();
 await page.waitForFunction(()=>document.querySelector('#agent-stream').textContent.includes('CHILD BRIEF'));
 await nav.click();await page.locator('[data-open-task=R]').click();
 await page.waitForFunction(()=>document.querySelector('#agent-stream [data-item="sub:C"]'));
 // Let the parent's replay request answer and render again.
 await page.evaluate(()=>new Promise(r=>setTimeout(r,50)));
 const rq=await text(page.locator('#agent-stream [data-item=user_u1]')),rb=await text(page.locator('#agent-stream [data-item="seq:2"]'));
 assert(rq.includes('R question')&&!rq.includes('CHILD BRIEF'),'Parent shows the child question: '+rq);
 assert(rb.includes('100')&&!rb.includes('999'),'Parent shows the child tokens: '+rb);

 // Back returns to the parent, where you left it: Back names the parent, and Back, the "Part of" link and the parent's
 // sidebar row each put the child's card back at its place in the column, with focus on its Open button. A click from
 // a script never focuses the button, as a mouse click in WKWebView does not.
 const C_TITLE='Citation checker: Call claims_pending, judge every claim only against its source abstract';
 const heading=()=>text(page.locator('#heading'));
 const shows=t=>page.waitForFunction(t=>document.querySelector('#heading').textContent===t,t);
 const back=page.locator('#agent-back');
 const offset=()=>page.evaluate(()=>{const main=document.querySelector('#agent-view .agent-main'),card=document.querySelector('#agent-stream [data-child=C]');return card.getBoundingClientRect().top-main.getBoundingClientRect().top;});
 const park=()=>page.evaluate(()=>{const main=document.querySelector('#agent-view .agent-main'),card=document.querySelector('#agent-stream [data-child=C]');main.scrollTop+=card.getBoundingClientRect().top-main.getBoundingClientRect().top-300;});
 const openChild=()=>page.evaluate(()=>document.getElementById('sub-open-C').click());
 const returned=async(label,before)=>{
  await page.waitForFunction(t=>document.querySelector('#heading').textContent===t&&document.querySelector('#agent-view.split'),R_TITLE);
  assert(await page.locator('[data-agent-tab=details]').getAttribute('aria-pressed')==='true',label+': the results tab was not kept');
  const after=await offset();
  assert(Math.abs(after-before)<=4,label+': the card moved from '+before+' to '+after);
  assert(await page.evaluate(()=>document.activeElement?.id)==='sub-open-C',label+': focus on '+await page.evaluate(()=>document.activeElement?.id||document.activeElement?.tagName));
 };
 await page.locator('[data-agent-tab=details]').click();
 await park();let before=await offset();
 assert(before>250&&before<350,'Card not parked mid-column: '+before);
 await openChild();await shows(C_TITLE);
 assert((await back.textContent())==='← '+R_TITLE&&await back.getAttribute('title')===R_TITLE,'Back does not name the parent: '+await back.textContent());
 assert(await page.locator('[data-sidebar-task=R]').getAttribute('aria-current')==='page'&&await page.locator('[data-sidebar-task=C]').count()===0,'Sidebar does not mark the parent current');
 await page.keyboard.press('Escape');
 assert(await heading()===C_TITLE,'Esc left the child: '+await heading());
 // The streaming message above the card grows while the child is shown: a saved pixel offset would be wrong.
 await push(page,[rEv('message_delta',{role:'assistant',text_delta:Array.from({length:10},(_,i)=>'\n\nGrown line '+(i+1)).join('')},'grow')]);
 await back.click();
 await returned('Back',before);
 await park();before=await offset();
 await openChild();await shows(C_TITLE);
 await page.getByRole('button',{name:'Part of “'+R_TITLE+'”',exact:true}).click();
 await returned('Part of',before);
 await park();before=await offset();
 await openChild();await shows(C_TITLE);
 await page.locator('[data-sidebar-task=R]').click();
 await returned('Sidebar row',before);
 // Narrow: the child has only Conversation and Details, and Back still names and opens the parent.
 await page.setViewportSize({width:900,height:900});
 await page.waitForFunction(()=>!document.querySelector('#agent-view.split'));
 await page.locator('[data-agent-tab=conversation]').click();
 await openChild();await shows(C_TITLE);
 const narrowTabs=await page.locator('#agent-tabs [data-agent-tab]').evaluateAll(b=>b.filter(x=>!x.hidden).map(x=>x.textContent));
 assert(JSON.stringify(narrowTabs)===JSON.stringify(['Conversation','Details']),'Child tabs at 900: '+JSON.stringify(narrowTabs));
 assert((await back.textContent())==='← '+R_TITLE,'Back at 900: '+await back.textContent());
 await back.click();await shows(R_TITLE);
 assert(await page.evaluate(()=>document.activeElement?.id)==='sub-open-C','Focus at 900: '+await page.evaluate(()=>document.activeElement?.id));
 // A long parent title is cut with an ellipsis, never overflowing, and the button keeps the whole title.
 const backFits=await fit(page,'back-title',async()=>{if(await heading()!==C_TITLE){await openChild();await shows(C_TITLE);}},false,[320,390,600]);
 await page.setViewportSize({width:320,height:900});
 const cut=await back.evaluate(b=>({over:b.scrollWidth>b.clientWidth,text:b.textContent}));
 assert(cut.over&&cut.text==='← '+R_TITLE,'Back at 320: '+JSON.stringify(cut));
 await page.setViewportSize({width:1280,height:1000});
 // The parent is gone: Back falls back to the Research list, and no "Part of" link is offered.
 await page.evaluate(()=>{const f=window.rFixture;f.research.splice(f.research.findIndex(r=>r.id==='R'),1);f.setState();});
 await page.waitForFunction(()=>document.querySelector('#agent-back').textContent==='← Research');
 assert(await page.getByRole('button',{name:/^Part of/}).count()===0,'Part of offered for a parent that is gone');
 await back.click();
 assert(await heading()==='Research','Back with the parent gone: '+await heading());
 // Running now forgets a deleted task: its column and its subagents' rows leave with it, and nothing is left behind
 // as "Agent task …" with the old conversation.
 const dEv=evFor('D'),dcEv=evFor('DC');
 await install(page,url,{display:{detail:'detailed'},researchRows:[
  {id:'D',mode:'agent',kind:'research',project_id:null,title:'Deleted question',status:'idle',provider:'claude',model:null},
  {id:'DC',mode:'agent',kind:'research',project_id:null,parent_task_id:'D',role:'citation_checker',provider:'codex',model:null,title:'Citation checker',status:'completed'},
  {id:'K',mode:'agent',kind:'research',project_id:null,title:'Kept question',status:'idle',provider:'claude',model:null}],
  history:{D:[dEv('message',{role:'user',text:'D question'},'user_u1'),
    dEv('subagent_started',{task_id:'DC',role:'citation_checker',provider:'codex',model:null,access:'read',brief:'Check.',state:'running'}),
    dEv('subagent_finished',{task_id:'DC',state:'completed'}),dEv('message',{role:'assistant',text:'D answer',final:true},'msg_1')],
   DC:[dcEv('message',{role:'user',text:'DC brief'},'user_u1')],K:[]}});
 await nav.click();await page.locator('[data-open-task=D]').click();
 await page.waitForFunction(()=>document.querySelector('#sub-open-DC'));
 await page.locator('#sub-open-DC').click();
 await page.waitForFunction(()=>document.querySelector('#agent-stream').textContent.includes('DC brief'));
 await page.locator('[data-view=running]').click();
 await page.waitForFunction(()=>document.querySelector('#running-grid [data-task=D]'));
 await nav.click();
 await page.locator('[data-sidebar-task=D]').click({button:'right'});await page.locator('.task-menu [data-action=delete]').click();
 await page.locator('#delete-confirm').click();
 await page.waitForFunction(()=>(document.getElementById('info').textContent||'').includes('Deleted'));
 await page.locator('[data-view=running]').click();
 await page.evaluate(()=>new Promise(r=>setTimeout(r,50)));
 const columns=await page.evaluate(()=>[...document.querySelectorAll('#running-grid [data-task]')].map(c=>c.dataset.task));
 assert(JSON.stringify(columns)===JSON.stringify(['K']),'Running after delete: '+JSON.stringify(columns));
 assert(!(await page.evaluate(()=>window.glossatorStream.ids())).some(id=>id==='D'||id==='DC'),'Deleted conversations kept: '+JSON.stringify(await page.evaluate(()=>window.glossatorStream.ids())));
 const runningText=await text(page.locator('#running-view'));
 assert(!runningText.includes('Agent task')&&!runningText.includes('Deleted question')&&!runningText.includes('Citation checker'),'Deleted task left in Running: '+runningText);
 assert(!(await page.evaluate(()=>window.pwned)),'Script ran');
 assert(!errors.length,'Page errors: '+errors.join(' | '));
 return {checks:'opens on Research with no Code mode switch, project picker, New code task or code desk, Research entry from state.research.tasks with count, literal row text, New research question with no kind or project field, Literature review preset by keyboard, Verify my references, idea challenge with a required criterion and preview preserved through approval and Send, validation before scope_default, message preview, draft kept, scope_default {}, research scope editor without project/commands/network, source hints, agent_create with no project or kind, no project or desk request, first message waiting in the composer, research chips, scope edit sends one changed source, Back to Research, bibliography required and sent unchanged, research team read-only with no access control, citation checker and no Review, empty Research page, light/dark 320-1280 fit, a restarted session\'s colliding msg_1 kept in turns 4 and 7 and its colliding rs_2 in turn 4 under turn-scoped keys, parent and child keep their own cached cards, Back names the parent and returns to it (also through Part of and the sidebar row) with the child card where it was after the stream above it grew and focus on its Open button, sidebar marks the parent current, Esc stays, Conversation and Details only at 900, long parent title cut at 320/390/600, parent gone falls back to Research without Part of, Running now forgets a deleted task and its subagents',responsiveStates:fits.length+fitsNew.length+challengeSizes.length+backFits.length};
}
