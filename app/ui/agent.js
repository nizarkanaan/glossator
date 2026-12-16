/* Agent task view and running-tasks view. Dispatches only the enumerated agent_* and scope_* intentions
   (scheduler.md, scope.md); every scope digest it sends was displayed from a backend reply. */
(()=>{
const S=window.glossatorStream,Scope=window.glossatorScope,P=window.glossatorProviders;
const scopes=new Map(),drafts=new Map();
let host=null,state=null,view='research',current=null,shownDraftFor=null,clientCount=0;
const $=id=>document.getElementById(id);
const el=(tag,cls,text,parent)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);if(parent)parent.append(e);return e;};
const tokens=n=>Number(n||0).toLocaleString('en-US');

// Every task, subagents included, is listed in state.research.tasks.
const allRows=()=>(Array.isArray(state?.research?.tasks)?state.research.tasks:[]).filter(t=>t&&typeof t.id==='string');
const row=id=>allRows().find(t=>t.id===id);
const scheduled=id=>[...(state?.scheduler?.running||[]),...(state?.scheduler?.queued||[])].find(t=>t.task_id===id);
const title=id=>row(id)?.title||'Agent task '+String(id).slice(0,8);
// A subagent is a child task: its parent comes from the task row, the scheduler entry or the parent's events.
const parentOf=id=>row(id)?.parent_task_id||scheduled(id)?.parent_task_id||S.parentOf(id)||null;
// Back from a child opens its parent, but only one whose row still exists and is usable: a parent that is gone (or
// unavailable) would open an empty "Agent task …" view, so Back then goes to the list as it does for a root task.
const backTo=id=>{const p=id&&parentOf(id),r=p&&row(p);return r&&r.status!=='unavailable'?p:null;};
const rootOf=id=>{let t=id;for(let i=0;t&&i<8;i++){const p=parentOf(t);if(!p)break;t=p;}return t;};
const safe=s=>String(s).replace(/[^A-Za-z0-9_-]/g,'_');
// The parent's place for a child: its subagent card, or the work line whose Open button names the child.
const anchorOf=(stream,child)=>stream.querySelector('[data-child="'+CSS.escape(child)+'"]')?.closest('.card')||null;
// Where the user left a parent to open one of its children: the child card's offset from the top of the scrolling
// column, the raw scroll position for when the card is gone, and the focused control when it was that child's own Open
// button (a work line also holds Details, which a mouse click on Open in WKWebView leaves focused).
const returns=new Map();
const subOf=id=>{const p=parentOf(id);return p?S.children(p).find(c=>c.task_id===id)||null:null;};
const providerOf=id=>row(id)?.provider||scheduled(id)?.provider||subOf(id)?.provider||null;
const roleOf=id=>row(id)?.role||scheduled(id)?.role||subOf(id)?.role||(parentOf(id)?'subagent':'orchestrator');
function status(id){const s=S.status(id);if(s)return s;const q=scheduled(id);if(q)return {state:q.state||'queued',queue_position:q.position??null,detail:'',reason:null};const r=row(id);return r&&r.status&&r.status!=='draft'?{state:r.status,detail:'',queue_position:null,reason:null}:null;}
const stoppable=id=>{const s=status(id);return !!s&&!S.terminal(s)&&!['idle','cancelling'].includes(s.state);};

function scopeInfo(id){if(!scopes.has(id))scopes.set(id,{scope:null,digest:null,approval:null,error:'',editing:false,saving:false,rev:0});return scopes.get(id);}
function touch(id){scopeInfo(id).rev++;refresh();}
function loadScope(id){const info=scopeInfo(id);info.loading=true;host.request('scope_get',{task_id:id},{manual:true}).then(r=>{info.scope=r?.scope||null;info.digest=r?.scope_digest||null;info.approval=r?.scope_approval||null;info.error=info.scope?'':'This task has no scope yet.';}).catch(e=>{info.error=e.message;}).finally(()=>{info.loading=false;touch(id);});}
function saveScope(id,doc){const info=scopeInfo(id);info.saving=true;info.error='';touch(id);host.request('scope_update',{task_id:id,base_version:info.scope.version,scope:doc},{manual:true}).then(r=>{info.scope=r.scope;info.digest=r.scope_digest;info.approval=null;info.editing=false;}).catch(e=>{info.error=e.message;}).finally(()=>{info.saving=false;touch(id);});}
function approveScope(id){const info=scopeInfo(id);if(!info.scope||Scope.approved(info))return;info.saving=true;info.error='';touch(id);host.request('scope_approve',{task_id:id,scope_version:info.scope.version,scope_digest:info.digest},{manual:true}).then(r=>{info.approval=r.scope_approval;}).catch(e=>{info.error=e.message;}).finally(()=>{info.saving=false;touch(id);});}
function cancel(id){host.request('agent_cancel',{task_id:id},{manual:true}).catch(e=>{const info=scopeInfo(id);info.error=e.message;touch(id);});}

// Composer gate: a turn runs to completion before the next message; the scope must be approved.
function gate(id){const s=status(id),info=scopeInfo(id);if(s?.state==='paused_team')return 'Approve or decline the proposed team first.';if(S.busy(s))return 'The agent is working. You can send when this turn finishes.';if(info.scope&&!Scope.approved(info))return 'Approve the scope before sending.';return '';}
// A message sent by a task action, leaving any draft in the composer alone.
function post(id,text,method='agent_message',params={}){
 const clientId='c-'+Date.now().toString(36)+'-'+(++clientCount);S.optimistic(id,text,clientId);
 const sent=host.request(method,{...params,task_id:id,text,client_id:clientId},{manual:true});
 sent.catch(e=>{S.failed(id,clientId,e.message);});return sent;
}
function send(text){
 const id=current;if(!id||gate(id))return;
 const clientId='c-'+Date.now().toString(36)+'-'+(++clientCount);
 drafts.set(id,'');$('agent-message').value='';S.optimistic(id,text,clientId);
 host.request('agent_message',{task_id:id,text,client_id:clientId},{manual:true}).catch(e=>{S.failed(id,clientId,e.message);if(!drafts.get(id)){drafts.set(id,text);if(current===id)$('agent-message').value=text;}});
}
const commands=()=>[
 {name:'scope',hint:'Edit this task’s scope',run:()=>{scopeInfo(current).editing=true;openEditor(current);touch(current);}},
 {name:'approve',hint:'Approve the displayed scope',run:()=>approveScope(current)},
 {name:'stop',hint:'Stop this task',run:()=>cancel(current)},
 {name:'running',hint:'Show every running task',run:()=>host.navigate('running')},
 {name:'research',hint:'Back to your research questions',run:()=>host.navigate('research')}
];

function head(container,id,compact){
 container.replaceChildren();
 const st=status(id);el('p','agent-status',S.statusText(st),container).setAttribute('role','status');
 // After a restart nothing resumes by itself: say so plainly, and offer no resume action.
 if(st?.state==='interrupted'&&!compact)el('p','interrupted-note','The app closed while this '+(parentOf(id)?'subagent':'task')+' was working. Nothing resumed, and nothing will on its own.'+(parentOf(id)?'':' Send a message to start a new turn.'),container);
 const b=S.budget(id),q=scheduled(id);el('p','agent-budget footnote',b?S.budgetText(b):q?.tokens?'Tokens '+tokens(q.tokens.used)+(q.tokens.budget==null?' used':' / '+tokens(q.tokens.budget)):'',container);
 const usage=window.glossatorResearchCards.usageText(S.usage(id));if(usage)el('p','research-usage footnote',usage,container);
 const provider=providerOf(id),parent=parentOf(id),model=row(id)?.model||subOf(id)?.model||null;
 const line=el('p','footnote runtime-line',null,container);
 line.append((parent?P.roleTitle(roleOf(id))+' subagent':'Orchestrator')+' on ');
 if(provider)P.badge(provider,line);else line.append('your default provider');
 line.append(model?' · '+model:' · default model');
 const home=backTo(id);if(home&&!compact){const up=el('button','link-button','Part of “'+title(home)+'”',container);up.type='button';up.onclick=()=>host.openAgent(home);}
}
function scopeArea(id){
 const info=scopeInfo(id),box=$('agent-scope');if(box.dataset.rev===id+':'+info.rev)return;box.dataset.rev=id+':'+info.rev;
 const list=box.querySelector('.scope-chips');Scope.chips(list,info);
 const actions=box.querySelector('.scope-actions');actions.replaceChildren();
 if(info.scope){const edit=el('button','',info.editing?'Close editor':'Edit scope',actions);edit.type='button';edit.disabled=info.saving;edit.setAttribute('aria-expanded',String(info.editing));edit.onclick=()=>{info.editing=!info.editing;if(info.editing)openEditor(id);touch(id);};
  if(!Scope.approved(info)){const ok=el('button','primary','Approve scope',actions);ok.type='button';ok.disabled=info.saving;ok.onclick=()=>approveScope(id);}}
 if(info.error)el('p','error-text',info.error,actions).setAttribute('role','alert');
 const editor=$('agent-scope-editor');
 if(info.editing&&info.scope){if(editor.dataset.for!==id+':'+info.scope.version){editor.dataset.for=id+':'+info.scope.version;Scope.editor(editor,info,{saving:info.saving,onSave:doc=>saveScope(id,doc),onClose:()=>{info.editing=false;touch(id);}});}else editor.querySelector('button[type=submit]').disabled=info.saving;}
 else{editor.replaceChildren();delete editor.dataset.for;}
}
function renderAgent(){
 const id=current;$('agent-view').hidden=view!=='agent'||!id;
 // Leaving the reader undoes the split: while `placed` stays true the page-level scroll guard keeps every other
 // page (Settings, the desks) pinned to the top. place(false) also leaves Focus, so leaving the task ends it.
 if($('agent-view').hidden){place(false);return;}
 head($('agent-head'),id);$('agent-stop').hidden=!stoppable(id);
 // A child's Back names its parent; the label is cut with an ellipsis, so the whole title is also its tooltip.
 const up=backTo(id),backButton=$('agent-back');backButton.textContent=up?'← '+title(up):'← Research';
 if(up)backButton.title=title(up);else backButton.removeAttribute('title');
 scopeArea(id);
 outputsArea(id);
 const {tab,talk,split}=layoutTabs(id);
 // Focus belongs to the task it started on: opening another task leaves it.
 if(focused&&focusTask!==id)setFocus(false);
 focusControls();
 $('agent-stream').hidden=!talk;$('agent-composer').hidden=!talk;detailToggle(talk);$('agent-scope-editor').hidden=split?tab!=='details':!talk;
 scopeNote(id,talk);
 // A newer scope than the one displayed (edited elsewhere) is reloaded before it can be approved.
 const ev=S.scopeEvent(id),info=scopeInfo(id);const seen=ev&&ev.scope_version+':'+ev.scope_digest;
 // At most one reload per scope event: a reply that still differs (or an event without a digest) never loops.
 if(ev&&info.digest&&ev.scope_digest!==info.digest&&!info.loading&&!info.saving&&ev.scope_version>=(info.scope?.version||0)&&info.reloadedFor!==seen){info.reloadedFor=seen;loadScope(id);}
 // In the split reader the conversation column scrolls on its own; elsewhere the window does.
 const stream=$('agent-stream'),chat=split?document.querySelector('#agent-view .agent-main'):null;
 const stick=chat?chat.scrollTop+chat.clientHeight>=chat.scrollHeight-80:innerHeight+scrollY>=document.documentElement.scrollHeight-80;
 // Coming back from a child (Back, Part of, the sidebar row): its place is restored once, instead of the bottom.
 const left=returns.get(id);returns.delete(id);
 S.render(stream,id);
 detailNote(id,talk);
 if(!stream.children.length&&!stream.querySelector('.empty'))el('p','empty muted','No activity yet. Describe what the agent should do.',stream);
 if(left&&talk)restore(stream,chat,left);
 else if(stick&&talk&&document.activeElement!==$('agent-message')){if(chat)chat.scrollTop=chat.scrollHeight;else scrollTo(0,document.documentElement.scrollHeight);}
 if(shownDraftFor!==id){shownDraftFor=id;$('agent-message').value=drafts.get(id)||'';}
 const reason=gate(id);$('agent-send').disabled=!!reason;
 $('agent-note').textContent=reason||'Enter sends · Shift+Enter adds a line · / for commands · @ to mention';
 if(tab==='corpus')corpusArea(id);
 if(tab==='report')reportArea(id);
 if(tab==='evidence')evidenceArea(id);
 if(tab==='manuscript')manuscriptArea(id);
}
// Remembers where the user left a parent to open one of its children, anchored to the child's card: the stream above
// the card can grow while the child is shown, so a saved pixel position alone would be wrong on return.
function leave(parent,child){
 const chat=placed?document.querySelector('#agent-view .agent-main'):null,anchor=anchorOf($('agent-stream'),child),active=document.activeElement;
 const top=chat?chat.getBoundingClientRect().top:0,laid=!!anchor&&anchor.getClientRects().length>0;
 returns.set(parent,{child,offset:laid?anchor.getBoundingClientRect().top-top:null,scroll:chat?chat.scrollTop:scrollY,focusId:anchor&&active?.id&&anchor.contains(active)&&(active.dataset.child===child||active.id==='sub-open-'+safe(child))?active.id:''});
}
// Puts the child's card back where it was, then focuses the control that opened the child without scrolling again. A
// mouse click in WKWebView never focuses the button, so the Open button is also found from the child's id.
function restore(stream,chat,left){
 const anchor=anchorOf(stream,left.child),top=chat?chat.getBoundingClientRect().top:0;
 if(anchor&&left.offset!=null&&anchor.getClientRects().length){const by=anchor.getBoundingClientRect().top-top-left.offset;if(chat)chat.scrollTop+=by;else scrollBy(0,by);}
 else if(chat)chat.scrollTop=left.scroll;else scrollTo(0,left.scroll);
 const key=safe(left.child),shown=n=>!!n&&stream.contains(n)&&n.getClientRects().length>0;
 let target=[left.focusId&&$(left.focusId),$('work-open-'+key),$('sub-open-'+key),anchor?.querySelector('.sub-details')].find(shown);
 if(!target&&shown(anchor)){anchor.tabIndex=-1;target=anchor;}
 if(target)target.focus({preventScroll:true});
}
// A task's outputs (report and BibTeX), from its latest `outputs` event.
function outputsArea(id){
 const box=$('agent-outputs'),data=S.outputs(id),key=id+':'+JSON.stringify(data)+':'+outputsRev;
 if(box.dataset.key===key)return;box.dataset.key=key;
 const keep=document.activeElement&&box.contains(document.activeElement)?document.activeElement.id:null;
 window.glossatorResearchCards.outputsPanel(box,id,data,{request:host.request,refresh:()=>{outputsRev++;refresh();},openReport:!parentOf(id)?()=>{tabs.set(id,'report');refresh();const t=$('agent-tabs');if(t)scrollTo(0,0);requestAnimationFrame(()=>{const f=$('agent-report');if(f)f.focus();});}:null});
 if(keep){const again=document.getElementById(keep);if(again)again.focus();}
}
let outputsRev=0;
// Corpus tab (2026-11-20-task-corpus-design.md): root research tasks only. Fetched when opened, and again (at most
// once a second) after a `corpus` event while it is open.
const tabs=new Map(),corpora=new Map();
// Task details (2026-11-20-details-panel-and-display-design.md): status, scope and outputs sit in a side panel; in a
// narrow window the panel is the Details tab. Corpus is for root research tasks only.
const narrowQuery=matchMedia('(max-width: 1099px)');
function layoutTabs(id){
 const nav=$('agent-tabs'),narrow=narrowQuery.matches,root=!parentOf(id),split=root&&!narrow;
 place(split);
 const report=root&&reportOutput(id)!=null;
 let tab=tabs.get(id)||'conversation';
 if(split){
  // Split reader (2026-11-20-split-reader-design.md): the conversation is always beside the results.
  const info=scopeInfo(id),waiting=!!info.scope&&!Scope.approved(info);
  if(tab==='conversation')tab=waiting?'details':report?'report':'corpus';
 }else{
  if((tab==='corpus'||tab==='evidence'||tab==='manuscript')&&!root||tab==='details'&&!narrow)tab='conversation';
  if(tab==='report'&&!root)tab='conversation';
 }
 const shown={conversation:!split,report:root,corpus:root,evidence:root,manuscript:root,details:split||narrow};
 for(const b of nav.querySelectorAll('[data-agent-tab]')){b.hidden=!shown[b.dataset.agentTab];b.setAttribute('aria-pressed',String(b.dataset.agentTab===tab));}
 nav.querySelector('[data-agent-tab=details]').textContent=split?'Scope and outputs':'Details';
 nav.hidden=Object.values(shown).filter(Boolean).length<2;
 $('agent-corpus').hidden=tab!=='corpus';$('agent-evidence').hidden=tab!=='evidence';$('agent-manuscript').hidden=tab!=='manuscript';$('agent-report').hidden=tab!=='report';$('agent-details').hidden=(split||narrow)&&tab!=='details';
 topbar(id,split);
 return {tab,talk:split||tab==='conversation',split};
}
// Moves the result sections between the side-panel layout and the split reader's results column.
let placed=false;
// Resizable split (2026-11-20): drag the divider, use the arrow keys on it, or double-click to reset. The width is a
// per-viewer convenience kept in localStorage, which can be unavailable; the default then applies.
const SPLIT_DEFAULT=420,SPLIT_MIN=300,RESULTS_MIN=420,SPLIT_STEP=24;
function splitLimits(){const w=document.querySelector('#agent-view .agent-layout')?.getBoundingClientRect().width||innerWidth;return [SPLIT_MIN,Math.max(SPLIT_MIN,w-RESULTS_MIN)];}
function splitWidth(next){
 let px=next;if(px==null){try{px=Number(localStorage.getItem('glossator.splitWidth'))||SPLIT_DEFAULT;}catch{px=SPLIT_DEFAULT;}}
 const [lo,hi]=splitLimits();px=Math.round(Math.min(hi,Math.max(lo,px)));
 $('agent-view').style.setProperty('--chat-width',px+'px');
 const h=$('split-handle');h.setAttribute('aria-valuemin',String(lo));h.setAttribute('aria-valuemax',String(hi));h.setAttribute('aria-valuenow',String(px));h.setAttribute('aria-valuetext',px+' pixels wide');
 if(next!=null){try{localStorage.setItem('glossator.splitWidth',String(px));}catch{}}
 return px;
}
function splitHandle(){
 const h=$('split-handle'),now=()=>Number(h.getAttribute('aria-valuenow'))||SPLIT_DEFAULT;
 h.addEventListener('pointerdown',e=>{
  if(e.button!==0)return;e.preventDefault();h.setPointerCapture(e.pointerId);document.body.classList.add('resizing');
  const left=document.querySelector('#agent-view .agent-layout').getBoundingClientRect().left;
  const move=ev=>splitWidth(ev.clientX-left);
  const up=()=>{h.removeEventListener('pointermove',move);h.removeEventListener('pointerup',up);h.removeEventListener('pointercancel',up);document.body.classList.remove('resizing');};
  h.addEventListener('pointermove',move);h.addEventListener('pointerup',up);h.addEventListener('pointercancel',up);
 });
 h.addEventListener('dblclick',()=>{try{localStorage.removeItem('glossator.splitWidth');}catch{}splitWidth(SPLIT_DEFAULT);try{localStorage.removeItem('glossator.splitWidth');}catch{}});
 h.addEventListener('keydown',e=>{
  const [lo,hi]=splitLimits(),map={ArrowLeft:now()-SPLIT_STEP,ArrowRight:now()+SPLIT_STEP,Home:lo,End:hi};
  if(e.key in map){e.preventDefault();splitWidth(map[e.key]);}
  else if(e.key==='Enter'){e.preventDefault();splitWidth(SPLIT_DEFAULT);try{localStorage.removeItem('glossator.splitWidth');}catch{}}
 });
 // A new window or sidebar width fits the saved width again (splitWidth(null) reads it and saves nothing), so a
 // width clamped for a narrower layout is never kept.
 addEventListener('resize',()=>{if(placed)splitWidth(null);});
}
function place(split){
 // Focus is a state on top of the split: leaving the split (a narrow window, a hidden reader) leaves Focus first.
 if(!split)setFocus(false);
 if(split===placed)return;placed=split;
 const main=document.querySelector('#agent-view .agent-main'),results=$('agent-results'),layout=document.querySelector('#agent-view .agent-layout');
 const parts=['agent-scope-editor','agent-report','agent-corpus','agent-evidence','agent-manuscript','agent-details'].map(x=>$(x));
 $('agent-view').classList.toggle('split',split);results.hidden=!split;$('agent-topbar').hidden=!split;$('split-handle').hidden=!split;if(split)splitWidth(null);
 // The tab row shares one sticky header with Focus's banner, so neither covers the other when the pane scrolls.
 if(split){$('agent-topbar').prepend($('agent-back'));$('agent-topbar-status').after($('agent-detail-toggle'),$('agent-detail-note'));$('agent-results-head').append($('agent-tabs'));results.append(...parts);}
 else{main.prepend($('agent-back'));$('agent-back').after($('agent-tabs'));$('agent-scope-note').after($('agent-scope-editor'));$('agent-stream').before($('agent-report'),$('agent-corpus'),$('agent-evidence'),$('agent-detail-toggle'),$('agent-detail-note'));layout.append($('agent-details'));}
 focusControls();
}
// Focus mode (2026-11-27-readable-workspace-design.md): in the split reader the results pane takes the whole window.
// The sidebar is hidden without saving that choice and comes back as it was. Esc or Exit focus returns.
let focused=false,focusTask=null,sidebarWas=false;
// `restore` puts keyboard focus back on the Focus button when it was in the banner; Go to conversation moves it itself.
function setFocus(on,{restore=true}={}){
 const next=!!on&&placed&&!!current;if(next===focused)return;
 const Side=window.glossatorSidebar,banner=$('agent-focus-banner'),lost=banner.contains(document.activeElement);
 focused=next;focusTask=next?current:null;
 $('agent-view').classList.toggle('focus',next);
 if(next){sidebarWas=Side.collapsed();Side.set(true,{persist:false});}
 // ⌘\ is ignored in Focus (app.js); a sidebar something else showed meanwhile stays shown.
 else if(Side.collapsed())Side.set(sidebarWas,{persist:false});
 focusControls();
 if(lost&&!next&&restore)$('agent-focus').focus();
}
// The Focus button, and the banner that names what needs the user (the sidebar's words for the task's live state).
// The button's text says its state (Focus or Exit focus), so it carries no aria-pressed.
function focusControls(){
 const b=$('agent-focus');b.hidden=!placed;b.textContent=focused?'Exit focus':'Focus';b.classList.toggle('is-on',focused);
 const need=focused?window.glossatorSidebar.needs(status(current)?.state):'',words=need?'Needs you: '+need:'';
 $('agent-focus-banner').hidden=!need;$('agent-focus-need').textContent=words;
 // The banner is shown and hidden, so a live region that is always there announces it; it changes only with the words.
 const live=$('agent-focus-live');if(live.textContent!==words)live.textContent=words;
}
// Go to conversation: leave Focus and show what needs the user: the latest team or question card, or the scope note.
function goToConversation(){
 const st=status(current)?.state,stream=$('agent-stream'),chat=document.querySelector('#agent-view .agent-main');
 setFocus(false,{restore:false});
 const last=sel=>[...stream.querySelectorAll(sel)].pop()||null,note=$('agent-scope-note');
 const target=st==='paused_team'?last('.card.team'):st==='paused_ask'?last('.card.ask'):st==='paused_scope'&&!note.hidden?note:null;
 if(!target){if(chat)chat.scrollTop=chat.scrollHeight;$('agent-message').focus({preventScroll:true});return;}
 target.scrollIntoView({block:'start'});
 if(!target.hasAttribute('tabindex'))target.tabIndex=-1;
 target.focus({preventScroll:true});
}
function topbar(id,split){
 if(!split)return;
 const st=status(id),b=S.budget(id),info=scopeInfo(id);
 $('agent-topbar-status').textContent=S.statusText(st)+(b?' · '+S.budgetText(b):'');
 const scope=$('agent-topbar-scope');scope.hidden=!info.scope;
 scope.textContent=info.scope?(Scope.approved(info)?'Scope approved · v'+info.scope.version:'Scope needs approval'):'';
 scope.className=info.scope&&!Scope.approved(info)?'scope-waiting':'';
 $('agent-topbar-stop').hidden=!stoppable(id);
}
// Simple or Detailed conversation (2026-11-27-readable-workspace-design.md): a two-option switch beside the
// conversation, the same setting as Settings → Conversation display. Both labels stay put and the current one is
// filled and pressed, so the view in use is never read from a label that flips.
function detailToggle(talk){
 const box=$('agent-detail-toggle'),now=window.glossatorDisplay?.get?.()?.detail==='detailed'?'detailed':'simple';
 box.hidden=!talk;for(const b of box.querySelectorAll('button[data-detail]'))b.setAttribute('aria-pressed',String(b.dataset.detail===now));
}
// Beside the switch, how many steps Simple folded in the conversation just rendered (2026-11-27-simple-chat-view-design.md).
// The switch group is described by it, so a hidden note keeps no text. Hidden in Detailed and at 0; CSS hides it in Focus.
function detailNote(id,talk){
 const n=S.folded(id),note=$('agent-detail-note'),detailed=window.glossatorDisplay?.get?.()?.detail==='detailed';
 note.hidden=!talk||detailed||!n;note.textContent=note.hidden?'':n+' step'+(n===1?'':'s')+' folded';
}
function scopeNote(id,talk){
 const info=scopeInfo(id),waiting=!!info.scope&&!Scope.approved(info)&&!info.editing;
 $('agent-scope-note').hidden=!talk||!waiting;
}
function openEditor(id){
 if(placed)tabs.set(id,'details');else if(narrowQuery.matches)tabs.set(id,'conversation');
 requestAnimationFrame(()=>{const e=$('agent-scope-editor');if(e&&!e.hidden)e.scrollIntoView({block:'start'});});
}
// Report tab (2026-11-20-report-reader-design.md): report.md at reading width, refetched when its output changes.
const reports=new Map();
const reportOutput=id=>(Array.isArray(S.outputs(id)?.outputs)?S.outputs(id).outputs:[]).find(o=>o&&o.name==='report.md')||null;
function reportInfo(id){if(!reports.has(id))reports.set(id,{text:null,truncated:false,loading:false,error:'',key:null,rev:0,saving:false,note:'',saveError:'',checkProvider:''});return reports.get(id);}
function reportArea(id){
 const r=reportInfo(id),o=reportOutput(id),key=JSON.stringify(o),c=corpusInfo(id);
 if(o&&!c.data&&!c.loading&&!c.error)loadCorpus(id);
 if(o&&r.key!==key&&!r.loading){r.key=key;r.loading=true;r.error='';r.rev++;
  host.request('task_output_read',{task_id:id,name:'report.md'},{manual:true}).then(x=>{if(typeof x?.text!=='string')throw Error('The report could not be read.');r.text=x.text;r.truncated=!!x.truncated;})
   .catch(e=>{r.error=e.message||'The report could not be read.';}).finally(()=>{r.loading=false;r.rev++;refresh();});}
 // Claim check (2026-11-20-claim-check-design.md): loaded when the tab opens and again after each `claims` event.
 const ev=JSON.stringify(S.claims(id));
 if(o&&r.claimsSeen!==ev&&!r.claimsLoading){r.claimsSeen=ev;r.claimsLoading=true;host.request('task_claims',{task_id:id},{manual:true}).then(x=>{r.claims=x;}).catch(()=>{}).finally(()=>{r.claimsLoading=false;r.rev++;refresh();});}
 const busy=['queued','starting','running','waiting_lock','cancelling'].includes(status(id)?.state);
 const box=$('agent-report'),k=id+':'+r.rev+':'+c.rev+':'+busy;if(box.dataset.key===k)return;box.dataset.key=k;
 box.tabIndex=-1;
 if(!r.audit)r.audit=window.glossatorManuscriptAudit.create((method,params)=>host.request(method,params,{manual:true}));
 if(box.firstElementChild!==r.audit)box.replaceChildren(r.audit,el('div','report-reader'));
 const body=box.lastElementChild;
 if(!o){
  body.replaceChildren();
  el('p','tab-guide footnote','The finished answer saved by the assistant appears here with clickable citations checked against your Corpus.',body);
  el('p','muted','No report has been saved for this study yet. Ask your question in Conversation — once the assistant finishes researching and saves a report, you can read it, run Check claims, and save it from here.',body);
  return;
 }
 const keep=body.contains(document.activeElement)?document.activeElement.id:null;
 const taskProv=providerOf(id);
 window.glossatorReader.render(body,{name:'report.md',bytes:o?.bytes,text:r.text,truncated:r.truncated,corpus:c.data,loading:r.loading,error:r.error,saving:r.saving,note:r.note,saveError:r.saveError,
  claims:r.claims,checking:r.checking,checkError:r.checkError,canCheck:!!r.text&&!busy,
  taskProvider:taskProv,checkProvider:r.checkProvider,
  onCheckProviderChange:prov=>{r.checkProvider=prov;r.rev++;refresh();},
  onCheck:chosenProv=>{r.checking=true;r.checkError='';r.rev++;refresh();
   host.request('claims_start',{task_id:id},{manual:true}).then(x=>{r.claims=x;const why=gate(id);if(why)throw Error(why);
    const msg=chosenProv?'Check the claims in the saved report using '+chosenProv+'.':'Check the claims in the saved report.';
    post(id,msg);})
    .catch(e=>{r.checkError=e.message||'The claim check could not start.';}).finally(()=>{r.checking=false;r.rev++;refresh();});},
  onSave:()=>{r.saving=true;r.note='';r.saveError='';r.rev++;refresh();host.request('task_output_save',{task_id:id,name:'report.md'},{manual:true}).then(x=>{r.note=x?.saved?'Saved.':'Not saved.';}).catch(e=>{r.saveError=e.message||'The report was not saved.';}).finally(()=>{r.saving=false;r.rev++;refresh();});}});
 if(keep){const again=document.getElementById(keep);if(again)again.focus();}
}
// Evidence tab (2026-11-20-evidence-table-design.md): loaded when opened and again after each `evidence` event.
const tables=new Map();
// The note about asking the Orchestrator (2026-11-27-readable-workspace-design.md) clears once any cell has a value, or
// once the task is no longer running: a status newer than the one shown when it was asked, neither working nor paused.
const ASKED='Asked the Orchestrator to fill the table with Claude and Codex. Approve the team in the conversation.';
const anyValue=table=>(table?.rows||[]).some(r=>Object.values(r.cells||{}).some(c=>c&&(c.resolved||Object.keys(c.values||{}).length)));
function tableInfo(id){
 if(!tables.has(id))tables.set(id,{data:null,loading:false,error:'',note:'',seen:undefined,busy:false,rev:0,ui:{},askedStatus:null});
 return tables.get(id);
}
function showResultTab(tab){
 const button=$('agent-tabs').querySelector('[data-agent-tab='+tab+']');button.click();button.focus();
}
function evidenceArea(id){
 const t=tableInfo(id),ev=S.evidence(id);
 const load=()=>{t.loading=true;host.request('task_table',{task_id:id},{manual:true}).then(x=>{t.data=x;t.error='';}).catch(e=>{t.error=e.message;}).finally(()=>{t.loading=false;t.rev++;refresh();});};
 if(t.seen!==ev&&!t.loading){t.seen=ev;load();}
 const ASKED_PREFIX='Asked the Orchestrator to fill the table';
 if(t.note&&t.note.startsWith(ASKED_PREFIX)&&(anyValue(t.data?.table)||(S.status(id)!==t.askedStatus&&!S.busy(status(id))))){t.note='';t.rev++;}
 const fillBlocked=scopeInfo(id).scope?gate(id):'The task scope must be loaded and approved before filling a table.';
 if(!t.ideas)t.ideas=window.glossatorIdeas.create({
  request:(method,params={})=>host.request(method,{...params,task_id:id},{manual:true}),
  changed:()=>{t.rev++;refresh();},
  tableLoaded:data=>{t.data=data;t.error='';},
  challenge:async(briefId,idea,criterion)=>{
   const text=window.glossatorAgentNew.challengeIdea(idea,criterion),why=gate(id);
   if(!scopeInfo(id).scope||why)throw Error(why||'Approve the task scope to send the challenge.');
   if(text.length>6000)throw Error('Shorten the chosen idea or criterion to fit the conversation’s message limit.');
   await post(id,text,'idea_brief_challenge',{brief_id:briefId});
   if(current===id&&view==='agent'&&tabs.get(id)==='evidence'&&t.ideas.active()){
    if(!placed)showResultTab('conversation');goToConversation();
   }
  }});
 t.ideas.sync(S.status(id),S.corpus(id));
 const box=$('agent-evidence'),k=id+':'+t.rev+':'+fillBlocked;if(box.dataset.key===k)return;box.dataset.key=k;
 if(t.ideas.active()){box.classList.remove('has-table');t.ideas.render(box,t.data?.table,scopeInfo(id).scope?gate(id):'Approve the task scope to generate ideas.');return;}
 window.glossatorEvidence.render(box,t.data,t.ui,{busy:t.busy,fillBlocked,error:t.error,note:t.note,taskProvider:providerOf(id),
  onIdeas:()=>{t.ui.drawer=null;t.ideas.open(t.data?.table);},
  onCancelSelection:()=>{t.ui.selection=null;t.ui.editing=false;t.error='';t.rev++;showResultTab('corpus');},
  onFill:(columns,rows,extractors='both')=>{if(fillBlocked||t.busy)return;t.busy=true;t.error='';t.rev++;refresh();
   const params={task_id:id,columns,rows};
   if(rows==='selected')params.paper_ids=[...t.ui.selection.keys()];
   host.request('table_start',params,{manual:true}).then(x=>{t.data=x;t.ui.editing=false;t.ui.selection=null;const why=gate(id);if(why)throw Error(why);t.askedStatus=S.status(id);
    const single=extractors&&extractors!=='both';
    post(id,single?'Fill the evidence table using only '+extractors+'.':'Fill the evidence table.');
    t.note=single?'Asked the Orchestrator to fill the table using only '+(P.title(extractors)||extractors)+'. Approve the team in the conversation.':ASKED;})
    .catch(e=>{t.error=e.message||'The table could not start.';}).finally(()=>{t.busy=false;t.rev++;refresh();});},
  onResolve:(row,column,value)=>{host.request('table_resolve',{task_id:id,row,column,value},{manual:true}).then(x=>{t.data=x;}).catch(e=>{t.error=e.message;}).finally(()=>{t.rev++;refresh();});},
  onExport:()=>{t.note='';host.request('table_export',{task_id:id},{manual:true}).then(()=>host.request('task_output_save',{task_id:id,name:'evidence.csv'},{manual:true})).then(r=>{t.note=r?.saved?'Saved evidence.csv.':'Not saved.';}).catch(e=>{t.error=e.message;}).finally(()=>{t.rev++;refresh();});}});
}
const manuscripts=new Map();
function manuscriptInfo(id){
 if(!manuscripts.has(id)){
  const entry={rev:0,seenStatus:null};
  entry.ctrl=window.glossatorManuscript.create({
   request:(method,params={})=>host.request(method,{...params,task_id:id},{manual:true}),
   changed:()=>{entry.rev++;refresh();},
  });
  manuscripts.set(id,entry);
 }
 return manuscripts.get(id);
}
function manuscriptArea(id){
 const m=manuscriptInfo(id),st=status(id)?.state||null;
 if(m.ctrl.isRunning()&&st&&st!==m.seenStatus&&!S.busy(status(id))){m.seenStatus=st;m.ctrl.load();}
 else m.seenStatus=st;
 const draftBlocked=scopeInfo(id).scope?gate(id):'The task scope must be loaded and approved before drafting with the assistant.';
 const box=$('agent-manuscript'),key=id+':'+m.rev+':'+draftBlocked;
 if(box.dataset.key===key)return;box.dataset.key=key;
 m.ctrl.render(box,{draftBlocked,onOpenEvidence:()=>showResultTab('evidence')});
}
function corpusInfo(id){if(!corpora.has(id))corpora.set(id,{data:null,loading:false,busy:false,error:'',actionError:'',actionKind:'',note:'',loadedFor:undefined,timer:null,ui:{q:'',filter:'all',sort:'found',all:false,selected:new Set()},rev:0});return corpora.get(id);}
function loadCorpus(id){
 const c=corpusInfo(id);if(c.loading)return;c.loading=true;c.rev++;c.loadedFor=S.corpus(id);
 host.request('task_corpus',{task_id:id},{manual:true}).then(r=>{c.data=r&&typeof r==='object'?r:null;c.error='';}).catch(e=>{c.error=e.message||'The corpus could not be loaded.';}).finally(()=>{c.loading=false;c.rev++;refresh();});
}
function corpusArea(id){
 const c=corpusInfo(id),ev=S.corpus(id);
 if(!c.data&&!c.loading&&!c.error)loadCorpus(id);
 // Each event is a new object, even when a changed title or retraction leaves the counts identical.
 else if(!c.loading&&ev!==c.loadedFor&&!c.timer)c.timer=setTimeout(()=>{c.timer=null;if(current===id&&tabs.get(id)==='corpus')loadCorpus(id);},1000);
 const compareBlocked=c.loading||c.busy||ev!==c.loadedFor||!!c.error||!!tables.get(id)?.busy;
 const box=$('agent-corpus'),key=id+':'+c.rev+':'+compareBlocked+':'+c.busy;if(box.dataset.key===key)return;box.dataset.key=key;
 const taskRow=row(id);
 window.glossatorCorpus.render(box,c.data,c.ui,{loading:c.loading,busy:c.busy,error:c.error,actionError:c.actionError,actionKind:c.actionKind,
  onClearActionError:()=>{c.actionError='';c.actionKind='';c.rev++;refresh();},
  note:c.note,compareBlocked,taskTitle:taskRow?.title||'',taskProvider:providerOf(id),taskModel:taskRow?.model||null,
  retry:()=>{loadCorpus(id);refresh();},refresh:()=>{c.rev++;refresh();},
  onImportBibtex:()=>{
   if(c.busy)return;c.busy=true;c.actionError='';c.actionKind='';c.note='';c.rev++;refresh();
   host.request('corpus_import_bibtex',{task_id:id},{manual:true}).then(r=>{
    if(r?.cancelled){c.note='BibTeX import cancelled.';return;}
    if(r?.corpus&&typeof r.corpus==='object')c.data=r.corpus;
    const parts=[];
    if(r?.imported)parts.push(r.imported+' '+(r.imported===1?'paper added':'papers added'));
    if(r?.merged)parts.push(r.merged+' already in corpus');
    if(r?.skipped)parts.push(r.skipped+' skipped');
    c.note=(parts.length?'Imported '+parts.join(', '):'No new papers added')+(r?.name?' from '+r.name:'')+'.';
   }).catch(e=>{c.actionError=e.message||'Could not import the BibTeX file.';c.actionKind='import';}).finally(()=>{c.busy=false;c.rev++;refresh();});
  },
  onExportPrisma:()=>{
   if(c.busy)return;c.busy=true;c.actionError='';c.actionKind='';c.note='';c.rev++;refresh();
   host.request('prisma_log_export',{task_id:id},{manual:true}).then(r=>{
    c.note=r?.saved?'Saved PRISMA-S search log.':'PRISMA-S log export cancelled.';
   }).catch(e=>{c.actionError=e.message||'Could not export the PRISMA-S search log.';c.actionKind='export';}).finally(()=>{c.busy=false;c.rev++;refresh();});
  },
  onAttachPdf:selectionId=>{
   if(c.busy)return;c.busy=true;c.actionError='';c.actionKind='';c.note='';c.rev++;refresh();
   host.request('corpus_pdf_attach',{task_id:id,selection_id:selectionId},{manual:true}).then(r=>{
    if(r?.cancelled){c.note='PDF attachment cancelled.';return;}
    if(r?.corpus&&typeof r.corpus==='object')c.data=r.corpus;
    c.note='Attached PDF'+(r?.local_pdf?.filename?' ('+r.local_pdf.filename+')':'')+' for full-text reading.';
   }).catch(e=>{c.actionError=e.message||'Could not attach the PDF.';c.actionKind='pdf';}).finally(()=>{c.busy=false;c.rev++;refresh();});
  },
  onRemovePdf:selectionId=>{
   if(c.busy)return;c.busy=true;c.actionError='';c.actionKind='';c.note='';c.rev++;refresh();
   host.request('corpus_pdf_remove',{task_id:id,selection_id:selectionId},{manual:true}).then(r=>{
    if(r?.corpus&&typeof r.corpus==='object')c.data=r.corpus;
    c.note='Removed attached PDF.';
   }).catch(e=>{c.actionError=e.message||'Could not remove the attached PDF.';c.actionKind='pdf';}).finally(()=>{c.busy=false;c.rev++;refresh();});
  },
  onScreen:(selectionId,decision,reason)=>{
   if(c.busy)return;c.busy=true;c.actionError='';c.actionKind='';c.note='';c.rev++;refresh();
   host.request('corpus_screen',{task_id:id,selection_id:selectionId,decision,reason},{manual:true}).then(r=>{
    if(r?.corpus&&typeof r.corpus==='object')c.data=r.corpus;
    c.note=decision==='unscreened'?'Cleared screening decision.':decision==='include'?'Marked paper Included.':'Marked paper Excluded'+(reason?' ('+reason+')':'')+'.';
   }).catch(e=>{c.actionError=e.message||'Could not update screening decision.';c.actionKind='screen';}).finally(()=>{c.busy=false;c.rev++;refresh();});
  },
  onCarryForward:(paperIds,title,opts={})=>{
   if(c.busy)return;c.busy=true;c.actionError='';c.actionKind='';c.note='';c.rev++;refresh();
   const reqParams={task_id:id,paper_ids:paperIds,title};
   if(opts.provider)reqParams.provider=opts.provider;
   if(opts.model)reqParams.model=opts.model;
   host.request('corpus_carry_forward',reqParams,{manual:true}).then(r=>{
    const provLabel=r?.provider?' on '+(P.title(r.provider)||r.provider)+(r.model?' · '+r.model:''):'';
    c.note='Created follow-up study “'+(r?.title||title)+'”'+provLabel+' with '+(r?.carried||paperIds.length)+' paper'+((r?.carried||paperIds.length)===1?'':'s')+'.';
   }).catch(e=>{c.actionError=e.message||'Could not create follow-up study.';c.actionKind='carry';}).finally(()=>{c.busy=false;c.rev++;refresh();});
  },
  onCompare:selection=>{
   const t=tableInfo(id);t.ideas?.close();t.ui.selection=selection;t.ui.confirmNew=false;t.ui.drawer=null;t.ui.typing=null;t.error='';t.note='';t.rev++;
   showResultTab('evidence');
  }});
}
// Children are grouped under their parent's column; a child whose parent is unknown still gets the parent's column.
function children(id){
 const out=new Map();
 for(const t of [...(state?.scheduler?.running||[]),...(state?.scheduler?.queued||[])])if(t.parent_task_id===id)out.set(t.task_id,{task_id:t.task_id,role:t.role,provider:t.provider,state:t.state||'queued',tokens_used:t.tokens?.used});
 for(const c of S.children(id)){const was=out.get(c.task_id)||{};out.set(c.task_id,{...c,...Object.fromEntries(Object.entries(was).filter(([,v])=>v!=null))});}
 return [...out.values()];
}
function childRows(list,id){
 list.replaceChildren();list.setAttribute('aria-label','Subagents');
 for(const c of children(id)){
  const li=el('li','child-row',null,list);li.dataset.child=c.task_id;
  if(c.provider)P.badge(c.provider,li);el('strong','',P.roleTitle(c.role||'subagent'),li);
  el('span','footnote',S.statusText(S.childStatus(c.task_id,c.state))+(c.tokens_used!=null?' · '+tokens(c.tokens_used)+' tokens':''),li);
  const b=el('button','quiet','Open',li);b.type='button';b.setAttribute('aria-label','Open '+P.roleTitle(c.role||'subagent')+' subagent');b.onclick=()=>host.openAgent(c.task_id);
 }
 list.hidden=!list.children.length;
}
function columnIds(){
 const ids=[];const add=raw=>{const id=parentOf(raw)||raw;if(id&&!ids.includes(id))ids.push(id);};
 for(const t of state?.scheduler?.running||[])add(t.task_id);for(const t of state?.scheduler?.queued||[])add(t.task_id);
 for(const t of allRows())if(t&&(t.mode==='agent'||t.kind==='research'))add(t.id);for(const id of S.ids())if(row(id)||scheduled(id))add(id);
 return ids;
}
function renderRunning(){
 const box=$('running-view');box.hidden=view!=='running';if(box.hidden)return;
 const grid=$('running-grid'),ids=columnIds();$('running-empty').hidden=!!ids.length;
 const s=state?.scheduler;$('running-note').textContent=s?(s.running?.length||0)+' running of '+s.max_running+' at once · '+(s.queued?.length||0)+' queued':'';
 const columns=new Map([...grid.children].map(c=>[c.dataset.task,c]));
 ids.forEach((id,i)=>{
  let col=columns.get(id);
  if(!col){col=el('section','task-column');col.dataset.task=id;col.setAttribute('aria-label',title(id));const top=el('div','column-head',null,col);el('h2','',null,top);el('div','column-status',null,col);const acts=el('div','actions',null,col);
   el('ul','child-rows',null,col);const open=el('button','','Open',acts);open.type='button';open.onclick=()=>host.openAgent(id);const stop=el('button','','Stop',acts);stop.type='button';stop.className='stop';stop.onclick=()=>cancel(id);el('div','stream compact',null,col);}
  col.querySelector('h2').textContent=title(id);head(col.querySelector('.column-status'),id,true);childRows(col.querySelector('.child-rows'),id);col.querySelector('.stop').hidden=!stoppable(id);
  S.render(col.querySelector('.stream'),id,{compact:true});
  if(grid.children[i]!==col)grid.insertBefore(col,grid.children[i]||null);
 });
 for(const c of [...grid.children])if(!ids.includes(c.dataset.task))c.remove();
}
function refresh(){if(!state)return;renderAgent();renderRunning();}

window.glossatorAgent={
 init(options){
  host=options;S.init({request:options.request,open:id=>host.openAgent(id),rowStatus:id=>row(id)?.status||null,changed:id=>{if(view==='agent'&&(id===current||parentOf(id)===current)||view==='running')refresh();},
   showTab:tab=>{const b=$('agent-tabs').querySelector('[data-agent-tab='+tab+']');b?.click();b?.focus();},isRoot:id=>!parentOf(id)});
  window.glossatorComposer.attach({input:$('agent-message'),menu:$('agent-menu'),form:$('agent-composer'),commands,onSend:send,onInput:text=>{if(current)drafts.set(current,text);}});
  for(const b of $('agent-tabs').querySelectorAll('[data-agent-tab]'))b.onclick=()=>{if(!current)return;const nav=$('agent-tabs'),stuck=nav.getBoundingClientRect().top<=1;tabs.set(current,b.dataset.agentTab);if(b.dataset.agentTab==='corpus'){const c=corpusInfo(current);if(c.data)loadCorpus(current);}refresh();
   // Conversation opens at its latest message; Corpus opens at its top when the tab row is pinned.
   if(placed)$('agent-results').scrollTop=0;
   else if(b.dataset.agentTab==='conversation')scrollTo(0,document.documentElement.scrollHeight);
   else if(stuck){let p=nav.previousElementSibling;while(p&&p.hidden)p=p.previousElementSibling;scrollTo(0,p?p.getBoundingClientRect().bottom+scrollY:0);}};
  $('agent-scope-review').onclick=()=>{if(!current)return;if(narrowQuery.matches||placed){tabs.set(current,'details');refresh();}const b=$('agent-scope').querySelector('.primary')||$('agent-scope').querySelector('button');if(b)b.focus();};
  narrowQuery.addEventListener('change',()=>refresh());
  splitHandle();
  // In the split reader only the columns scroll. Focus and scrollIntoView can still scroll the page itself, which
  // shifted the whole view up and left a blank band; any such scroll is undone at once.
  addEventListener('scroll',()=>{if(placed&&(scrollX||scrollY))scrollTo(0,0);},{passive:true});
  $('agent-stop').onclick=()=>cancel(current);
  $('agent-detail-toggle').onclick=e=>{const b=e.target.closest('button[data-detail]');if(b&&b.getAttribute('aria-pressed')!=='true')window.glossatorDisplay.setDetail(b.dataset.detail);};
  $('agent-focus').onclick=()=>setFocus(!focused);
  $('agent-focus-go').onclick=goToConversation;
  // One Esc listener: it closes the evidence drawer first (evidence.js, once it has one), then leaves Focus.
  document.addEventListener('keydown',e=>{
   if(e.key!=='Escape'||e.defaultPrevented||e.isComposing)return;
   // An open dialog (Delete) takes Esc for itself: the drawer and Focus behind it stay as they are.
   if(e.target?.closest?.('dialog')||document.querySelector('dialog[open]'))return;
   if(window.glossatorEvidence?.closeDrawer?.()===true){e.preventDefault();return;}
   if(focused){e.preventDefault();setFocus(false);}
  });
  $('agent-topbar-stop').onclick=()=>cancel(current);
  $('agent-topbar-scope').onclick=()=>{if(!current)return;tabs.set(current,'details');refresh();$('agent-results').scrollTop=0;};
  // Back from a child opens its parent; a root task, or a child whose parent is gone, goes back to its list.
  $('agent-back').onclick=()=>{const up=current&&backTo(current);if(up)host.openAgent(up);else host.navigate('research');};
 },
 stateOf:id=>S.status(id)?.state||null,researchRows:()=>(Array.isArray(state?.research?.tasks)?state.research.tasks:[]).filter(t=>t&&typeof t.id==='string'&&!t.parent_task_id&&!parentOf(t.id)),title:()=>title(current),current:()=>current,parentOf,rootOf,
 setDraft(id,text){drafts.set(id,text);if(current===id)shownDraftFor=null;},
 focus(on){setFocus(on);},isFocused:()=>focused,
 open(id){if(view==='agent'&&current&&current!==id&&parentOf(id)===current)leave(current,id);current=id;S.sync(id);if(!scopes.has(id)||!scopeInfo(id).scope)loadScope(id);},
 render(nextState,nextView){state=nextState;view=nextView;refresh();}
};
})();
