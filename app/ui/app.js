/* Native research desk. Every intention goes through the enumerated local bridge. */
(()=>{
const $=id=>document.getElementById(id);
let state=null,view='research',sequence=0,selectionEpoch=0,newDraft={goal:''};
const pending=new Map();
const node=(tag,text,parent)=>{const e=document.createElement(tag);e.textContent=text;if(parent)parent.append(e);return e;};
const P=window.glossatorProviders,R=window.glossatorResearch;
function error(text){$('error').hidden=!text;$('error').textContent=text||'';}
// A one-time note after an action that leaves the page (a deleted task), cleared on the next navigation.
function info(text){$('info').hidden=!text;$('info').textContent=text||'';}
function request(method,params={},options={}){return new Promise((resolve,reject)=>{
 const id=String(++sequence);if(!window.webkit?.messageHandlers?.glossator){reject(Error('Open Glossator.app to use the local backend.'));return;}
 pending.set(id,{resolve,reject,method,params,epoch:selectionEpoch,...options});window.webkit.messageHandlers.glossator.postMessage({id,method,params});
});}
window.glossatorReceive=message=>{
 if(message.type==='event'){window.glossatorStream.receive(message.event);return;}
 if(message.type==='fatal'){error(message.error);return;}
 if(message.type==='state'){apply(message.state);return;}
 if(message.type==='auth'){$('auth').hidden=false;$('auth').textContent=message.text;return;}
 const call=pending.get(String(message.id));if(!call)return;pending.delete(String(message.id));
 const stale=call.manual||call.epoch!==selectionEpoch;
 if(message.error){if(!stale)error(message.error);call.reject(Error(message.error));}
 // Only the state request answers with the whole app state; every other reply belongs to its caller.
 else{if(call.method==='state'&&message.result&&!stale)apply(message.result);call.resolve(message.result);}
};
function apply(next){P.fromState(next.provider_status);window.glossatorDisplay.set(next.display);state=next;error(state.error);render();}
function navigate(next,note){selectionEpoch++;info(note||'');view=next;if(next==='settings'||next==='new'){P.load();R.load();}render();}
function openAgent(id){selectionEpoch++;window.glossatorAgent.open(id);navigate('agent');}
function render(){if(!state)return;
 document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(view===b.dataset.view)));
 // The task view first: the sidebar, the heading and the Research page read their rows through it.
 window.glossatorAgent.render(state,view);
 renderSidebar();
 $('heading').textContent=view==='agent'?window.glossatorAgent.title():({research:'Research',new:'New research question',settings:'Settings',running:'Running tasks'}[view]||'Research');
 $('heading-note').textContent=view==='research'?'Each citation report shows which references were checked and which were verified.':'';
 $('new-task').hidden=view==='new';
 $('research-desk').hidden=view!=='research';$('new-task-panel').hidden=view!=='new';$('settings').hidden=view!=='settings';
 $('active-owner').hidden=!state.active;$('activity').textContent=state.active?state.active+' · working':'';$('stop').disabled=!state.active;
 if(view==='new')renderNew();
 if(view==='settings'){P.renderSettings($('providers-settings'));R.renderSettings($('research-settings'));window.glossatorDisplay.renderSettings($('display-settings'));}
 renderResearch();
}
// The sidebar: New research question, then the research tasks grouped by what they need.
function renderSidebar(){
 const A=window.glossatorAgent;
 const running=(state?.scheduler?.running||[]).filter(t=>!t.parent_task_id).length;$('running-count').textContent=running?String(running):'';
 // A subagent has no row of its own: while it is shown, its root task's row stays current.
 const current=view==='agent'?A.rootOf(A.current()):null;
 window.glossatorSidebar.renderUsage($('sidebar-usage'),state.provider_limits||{});
 window.glossatorSidebar.render($('sidebar-tasks'),{rows:A.researchRows(),currentId:current,open:openAgent,stateOf:id=>A.stateOf(id),menu:(id,at)=>window.glossatorTaskMenu.open(id,at)});
 // The collapsed rail counts what needs you, so hiding the sidebar never hides it.
 window.glossatorSidebar.renderRail($('sidebar-expand'),{rows:A.researchRows(),stateOf:id=>A.stateOf(id)});
}
// The Research page: every open research question (research/tasks.md).
function renderResearch(){
 const rows=window.glossatorAgent.researchRows().filter(t=>!t.archived);
 $('research-nav-count').textContent=rows.length?String(rows.length):'';
 const create=$('new-task'),host=view==='research'&&!rows.length?$('research-empty'):document.querySelector('main>.heading');
 if(create.parentElement!==host)host.append(create);
 if(view!=='research')return;
 $('research-count').textContent=rows.length+' task'+(rows.length===1?'':'s');$('research-empty').hidden=!!rows.length;
 const list=$('research-tasks');list.replaceChildren();
 for(const t of rows){const row=node('button','',list);row.className='desk-task';row.dataset.openTask=t.id;row.disabled=t.status==='unavailable';
  row.append($('desk-document').content.cloneNode(true));
  const title=node('div','',row);node('strong',t.title,title);
  const sub=node('small','',title);if(t.status==='unavailable')sub.textContent='Saved data unavailable — other tasks remain usable';else{sub.append('Orchestrator on ');if(t.provider)P.badge(t.provider,sub);else sub.append('your default provider');if(t.model)sub.append(' · '+t.model);}
  const [group,words]=window.glossatorSidebar.place(t,row.disabled?null:window.glossatorAgent.stateOf(t.id));
  row.dataset.group=group;
  node('span',words,row).className='desk-status';
  row.onclick=()=>openAgent(t.id);}
}
// New research question: one draft, kept while you look elsewhere and cleared once its task exists.
function renderNew(){$('new-goal').value=newDraft.goal||'';window.glossatorAgentNew.fill(newDraft);window.glossatorAgentNew.render();}
function saveNew(){if(state)newDraft={goal:$('new-goal').value,...window.glossatorAgentNew.read()};}
function agentCreated({task_id,goal}){
 newDraft={goal:''};if(goal)window.glossatorAgent.setDraft(task_id,goal);
 if(view==='new')openAgent(task_id);
}

document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>navigate(b.dataset.view));
$('sidebar-collapse').onclick=()=>window.glossatorSidebar.set(true);
$('sidebar-expand').onclick=()=>window.glossatorSidebar.set(false);
// Cmd+\ on macOS, Ctrl+\ elsewhere; ignored while typing in a field.
document.addEventListener('keydown',e=>{
 const mac=/Mac|iPhone|iPad/.test(navigator.platform||'');
 if(e.key!=='\\'||e.altKey||e.shiftKey||(mac?!e.metaKey||e.ctrlKey:!e.ctrlKey||e.metaKey))return;
 const t=e.target;if(t&&(/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)||t.isContentEditable))return;
 if(matchMedia('(max-width:600px)').matches)return;
 // Focus hides the sidebar; toggling it then would only change the saved choice, unseen.
 if(window.glossatorAgent.isFocused())return;
 e.preventDefault();window.glossatorSidebar.set(!window.glossatorSidebar.collapsed());
});
$('sidebar-new').onclick=()=>navigate('new');
$('new-task').onclick=()=>navigate('new');
$('new-task-form').onsubmit=e=>{e.preventDefault();window.glossatorAgentNew.review();};
$('new-title').oninput=()=>{$('new-title').setCustomValidity('');saveNew();};
$('new-provider').addEventListener('change',saveNew);
window.glossatorAgentNew.init({request,refresh:()=>{if(state&&view==='new')renderNew();},changed:saveNew,created:agentCreated});
window.glossatorAgent.init({request,navigate,openAgent});
// Task actions from the sidebar (taskmenu.js): Open, Stop, Archive or Restore, Delete.
window.glossatorTaskMenu.init({request,error,notice:text=>info(text),open:openAgent,
 rowOf:id=>(state?.research?.tasks||[]).find(t=>t&&t.id===id)||null,
 stateOf:id=>window.glossatorAgent.stateOf(id),
 deleted:(id,note)=>{window.glossatorStream.forget(id);const showing=view==='agent'&&window.glossatorAgent.current()===id;if(showing)navigate('research',note);else{info(note);render();}}});
P.init({request,changed:()=>{if(state)render();}});
R.init({request,changed:()=>{if(state)render();}});
window.glossatorDisplay.init({request,changed:()=>{if(state)window.glossatorAgent.render(state,view);}});
$('stop').onclick=()=>request('cancel').catch(()=>{});
document.addEventListener('keydown',e=>{
 if(!e.metaKey||e.ctrlKey||e.altKey)return;
 if(document.querySelector('dialog[open]'))return;
 const k=e.key.toLowerCase();
 if(k==='n'&&!e.shiftKey){e.preventDefault();navigate('new');return;}
 const tag=document.activeElement?.tagName;
 if(view==='agent'&&!e.shiftKey&&tag!=='INPUT'&&tag!=='TEXTAREA'&&tag!=='SELECT'){
  const tabs=['conversation','report','corpus','evidence','manuscript'];
  const idx=Number(k)-1;
  if(idx>=0&&idx<tabs.length){
   const tab=document.querySelector('#agent-tabs [data-agent-tab="'+tabs[idx]+'"]');
   if(tab&&!tab.hidden){e.preventDefault();tab.click();}
  }
 }
});
window.glossatorBoot=()=>request('state').then(()=>P.load()).catch(e=>error(e.message));
})();
