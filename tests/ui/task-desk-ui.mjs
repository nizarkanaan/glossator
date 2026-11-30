/* The research desk with fixture state only: the app opens on Research, rows say who runs each question, a damaged
   saved task stays isolated, Settings has no project section, the sign-in banner stops, and no Code mode surface is
   left. No backend or model. */
export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const assert=(v,m)=>{if(!v)throw Error(m);};
 const text=async sel=>(await page.locator(sel).textContent())||'';
 await page.goto(url);
 await page.evaluate(()=>{
  const R=(id,title,extra)=>({id,mode:'agent',kind:'research',project_id:null,title,...extra});
  const rows=[R('r1','Robust date parsing',{status:'idle',provider:'claude',model:'claude-opus-5-5',has_report:true}),
   R('r2','Reading list <b>check</b>',{status:'running',provider:null,model:null}),
   R('r2c','Researcher',{status:'running',provider:'codex',model:null,parent_task_id:'r2',role:'researcher'}),
   R('r3','Old question',{status:'idle',provider:'codex',model:null,archived:true}),
   {id:'broken',title:'Unavailable saved task',status:'unavailable'}];
  let active=null;
  // No `projects` key at all: the state reply is applied because it answers the state request.
  const state=()=>({version:4,task_id:null,task:null,research:{selected:false,selected_task_id:null,tasks:rows},active,connection:{message:'Synthetic fixture'},error:'',scheduler:{max_running:4,running:[{task_id:'r2',project_id:null,state:'running',parent_task_id:null,role:'orchestrator',provider:'codex',tokens:{used:10,budget:null}}],queued:[]}});
  const f=window.deskFixture={requests:[],state,setActive(v){active=v;window.glossatorReceive({type:'state',state:state()});}};
  window.webkit={messageHandlers:{glossator:{postMessage(r){
   f.requests.push(r);let result={};
   if(r.method==='state')result=state();
   if(r.method==='cancel'){active=null;result={cancellation_requested:true};}
   if(r.method==='task_events')result={events:[],last_seq:0,complete:true};
   if(r.method==='scope_get')result={scope:null,scope_digest:null,scope_approval:null};
   if(r.method==='providers_list')result={providers:[{name:'claude',title:'Claude',models:[],default_model:null,capabilities:{web_search:true}}],status:[],routing:null};
   if(r.method==='research_sources')result={sources:[]};
   queueMicrotask(()=>{if(r.method==='cancel')window.glossatorReceive({type:'state',state:state()});window.glossatorReceive({id:r.id,result});});
  }}}};
  window.glossatorBoot();
 });
 await page.waitForFunction(()=>document.querySelectorAll('#research-tasks .desk-task').length===3);
 // Research is the first page; nothing of Code mode is left anywhere.
 assert(await page.getByRole('heading',{name:'Research',exact:true}).isVisible()&&await page.locator('#research-desk').isVisible(),'The app must open on Research');
 assert((await page.locator('[data-view=research]').getAttribute('aria-pressed'))==='true','Research nav not current');
 assert(await page.locator('[data-view=tasks],.mode-switch,#project-picker,.project-nav,[data-action=choose],#task-desk,#desk-tasks,#task-detail,#review-view,#project-settings,#new-kind,#new-agent-project,#breadcrumb').count()===0,'A Code mode element is in the page');
 const sidebar=await text('aside');
 for(const gone of ['Observatory','Workspace advice','Project conversation','Notion','Zotero','Google Drive','Code','Project','New code task','Add project folder'])assert(!sidebar.includes(gone),'Removed surface in the sidebar: '+gone);
 const body=await text('body');
 for(const gone of ['New code task','Review changes','Earlier task','branch you merge','Project task'])assert(!body.includes(gone),'Code mode text in the page: '+gone);
 assert(await page.evaluate(()=>[...document.scripts].every(s=>!/workspace\.js|review\.js/.test(s.src))),'Code mode script loaded');

 // Rows: who runs each question, literal titles, no subagent or archived rows, a damaged row isolated.
 const desk=await text('#research-tasks');
 assert(desk.includes('Orchestrator on Claude · claude-opus-5-5')&&desk.includes('Orchestrator on your default provider'),'Row labels: '+desk);
 assert(await page.locator('#research-tasks .provider-badge[data-provider=claude]').count()===1,'Provider badge missing on the row');
 assert(desk.includes('Reading list <b>check</b>')&&await page.locator('#research-tasks b').count()===0,'Title inserted as markup');
 assert(!desk.includes('Researcher')&&!desk.includes('Old question')&&(await text('#research-count'))==='3 tasks'&&(await text('#research-nav-count'))==='3','Subagent or archived row on the desk: '+desk);
 assert(await page.locator('[data-open-task=broken]').isDisabled()&&(await text('[data-open-task=broken]')).includes('Saved data unavailable — other tasks remain usable'),'Damaged row not isolated');
 assert(await page.locator('[data-open-task=r1]').isEnabled(),'Damaged row disabled a healthy one');
 assert((await text('#running-count'))==='1','Running now count');
 await page.locator('[data-open-task=r1]').click();
 assert(await page.locator('#agent-view').isVisible()&&(await text('#heading'))==='Robust date parsing','Row did not open the task');
 await page.locator('#agent-back').click();
 assert((await text('#heading'))==='Research','Back did not return to Research');

 // New research question from the page's own button.
 await page.locator('#new-task').click();
 assert((await text('#heading'))==='New research question'&&await page.locator('#new-presets').isVisible()&&await page.getByRole('button',{name:'Review scope',exact:true}).isVisible(),'New research question form');

 // Settings: Providers, Research sources and Conversation display, no project section; the active banner stops.
 await page.locator('[data-view=settings]').click();
 assert(await page.getByRole('heading',{name:'Providers',exact:true}).isVisible(),'Providers settings missing');
 assert(await page.getByRole('heading',{name:'Project',exact:true}).count()===0&&!(await text('#settings')).includes('Project details'),'Project section in Settings');
 assert(await page.getByRole('button',{name:'Sign in with ChatGPT'}).count()===0&&await page.getByRole('button',{name:'Check connection'}).count()===0,'Old connection controls still shown');
 await page.evaluate(()=>window.deskFixture.setActive('Signing in'));
 assert(await page.locator('#active-owner').isVisible()&&(await text('#activity')).includes('Signing in'),'Active banner missing');
 await page.getByRole('button',{name:'Stop',exact:true}).first().click();
 await page.waitForFunction(()=>document.getElementById('active-owner').hidden);
 const methods=await page.evaluate(()=>window.deskFixture.requests.map(r=>r.method));
 assert(methods.includes('providers_list')&&methods.includes('cancel'),'Settings actions not sent: '+methods.join(','));
 assert(methods.every(m=>!['switch_project','select_task','choose_project','update_project','add_project','select_project','review_summary','review_merge','review_branches'].includes(m)),'A removed method was sent: '+methods.join(','));

 // Light/dark fit at every width for each page.
 const fits=[];
 for(const colorScheme of ['light','dark']){await page.emulateMedia({colorScheme});for(const width of [320,390,760,1024,1280]){await page.setViewportSize({width,height:1000});
  for(const surface of ['research','new','settings','running']){
   if(surface==='new'){await page.locator('[data-view=research]').click();await page.locator('#new-task').click();}
   else await page.locator('[data-view='+surface+']').click();
   const fit=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));assert(fit.scroll<=fit.width,'Overflow '+colorScheme+' '+width+' '+surface);fits.push(fit);
   if(width===1280&&colorScheme==='light'||width===320&&colorScheme==='dark')await page.screenshot({path:'workspace-data/task-desk-'+surface+'-'+colorScheme+'-'+width+'.png',fullPage:true});
  }
 }}
 await page.emulateMedia({colorScheme:'light'});await page.setViewportSize({width:1280,height:1000});
 assert(!errors.length,errors.join('\n'));
 return {checks:'opens on Research with no Code mode element, text or script, state applied without a projects key, research rows with provider and model, literal titles, subagents and archived rows left out, damaged row isolated, row opens the task and Back returns, New research question, Settings without a project section, active banner Stop, no removed method sent, light/dark 320-1280 fit',responsiveSurfaces:fits.length};
}
