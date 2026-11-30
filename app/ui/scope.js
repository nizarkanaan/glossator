/* Task scope chips and editor (docs/superpowers/specs/agentic-spaces/scope.md).
   The UI edits a copy of the displayed document; the backend versions it and computes every digest. A research
   task's scope has no files and no commands, so only research sources, web search and the time limit are edited;
   every other part of the document is sent back as it came. */
(()=>{
const el=(tag,cls,text,parent)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);if(parent)parent.append(e);return e;};
const tokens=n=>Number(n||0).toLocaleString('en-US');
// PROVISIONAL(0B-5): if the sandbox only has on/off network, this label becomes "Ask for each command that needs network".
const networkLabel=n=>n?.default==='deny'?'Network: off':'Network: ask per host';
const approved=info=>!!(info?.scope&&info.approval&&info.approval.scope_digest===info.digest&&info.approval.scope_version===info.scope.version);

function chips(list,info){
 list.replaceChildren();const s=info?.scope;
 if(!s){el('li','chip',info?.error?'Scope unavailable':'Loading scope…',list);return;}
 el('li','chip '+(approved(info)?'ok':'warn'),(approved(info)?'Approved':'Needs approval')+' · v'+s.version,list);
 el('li','chip','No files or commands',list);
 if(s.network)el('li','chip',networkLabel(s.network)+(s.network.allow_hosts?.length?' · '+s.network.allow_hosts.join(', '):''),list);
 el('li','chip','Web search: '+s.web_search,list);
 for(const text of researchChips(s))el('li','chip research-chip',text,list);
 if(s.limits){if(s.limits.token_budget!=null)el('li','chip',tokens(s.limits.token_budget)+' tokens',list);el('li','chip',Math.round(s.limits.time_limit_s/60)+' min',list);}
}

// Research sources (docs/superpowers/specs/research/tasks.md): a missing key or source counts as off.
const RESEARCH={allow:'Allow',ask:'Ask',off:'Off'};
const researchTitle=name=>window.glossatorResearch?.title(name)||name;
function researchChips(s){
 const set=s.research?.sources&&typeof s.research.sources==='object'?s.research.sources:{};
 const by={allow:[],ask:[]};for(const [name,v] of Object.entries(set))if(by[v])by[v].push(researchTitle(name));
 const out=[];if(by.allow.length)out.push('Research: '+by.allow.join(', '));if(by.ask.length)out.push('Research, asks first: '+by.ask.join(', '));
 return out.length?out:['Research: off'];
}
function field(parent,label,control,id,help){const wrap=el('div','field',null,parent);const l=el('label','',label,wrap);l.htmlFor=id;control.id=id;wrap.append(control);if(help)el('span','footnote',help,wrap);return control;}
function select(parent,label,id,options,value){const s=document.createElement('select');for(const [v,t] of options){const o=el('option','',t,s);o.value=v;}s.value=value;return field(parent,label,s,id);}
function number(parent,label,id,value,min,max){const i=document.createElement('input');i.type='number';i.min=min;if(max)i.max=max;i.step=1;i.value=value;return field(parent,label,i,id);}

// Renders the editor for a deep copy of the displayed scope; onSave receives the edited copy, never a digest.
function editor(host,info,{onSave,onClose,saving,heading='Edit scope',note='Saving creates a new scope version. The task pauses before its next action until you approve it.',submitLabel='Save scope',closeLabel='Close editor'}){
 host.replaceChildren();const s=JSON.parse(JSON.stringify(info.scope)),uid='scope-'+String(s.task_id||'task').replace(/[^\w-]/g,'');
 const form=el('form','scope-editor',null,host);form.noValidate=true;
 el('h3','',heading,form);el('p','footnote',note,form);
 const rfs=el('fieldset','research-scope',null,form);el('legend','','Research sources',rfs);
 el('p','footnote','Allow: agents use the source without asking. Ask: each call waits for you. Off: never used. Research tools only read, and use no tokens.',rfs);
 const had=s.research?.sources&&typeof s.research.sources==='object'?s.research.sources:null;
 const names=[...new Set([...(window.glossatorResearch?.names()||[]),'fulltext',...Object.keys(had||{})])]; // Full text: any open-access host.
 const research=names.map(name=>{const c=select(rfs,researchTitle(name),uid+'-research-'+name.replace(/[^A-Za-z0-9_-]/g,'_'),Object.entries(RESEARCH),had?.[name]||'off');
  if(window.glossatorResearch&&!window.glossatorResearch.usable(name))c.closest('.field').append(el('span','footnote','Needs your key or email in Settings → Research sources before it can answer.'));
  return [name,c];});
 const gfs=el('fieldset','',null,form);el('legend','','Search and time limit',gfs);
 const web=select(gfs,'Web search',uid+'-web',[['allow','Allow'],['ask','Ask'],['deny','Deny']],s.web_search||'ask');
 const minutes=number(gfs,'Time limit (minutes)',uid+'-time',Math.round((s.limits?.time_limit_s??3600)/60),1,1440);
 const errorBox=el('div','error-text',null,form);errorBox.setAttribute('role','alert');
 const actions=el('div','actions',null,form);const save=el('button','primary',submitLabel,actions);save.type='submit';save.disabled=!!saving;const close=el('button','',closeLabel,actions);close.type='button';close.onclick=onClose;
 form.onsubmit=event=>{
  event.preventDefault();const errors=[];
  s.web_search=web.value;
  // A scope that never had research stays without the key unless a source is turned on, so its digest is unchanged.
  const chosen=Object.fromEntries(research.map(([name,c])=>[name,c.value]));
  if(had||Object.values(chosen).some(v=>v!=='off'))s.research={...(s.research||{}),sources:{...(had||{}),...chosen}};
  const t=Number(minutes.value);
  if(!Number.isInteger(t)||t<1||t>1440)errors.push('Time limit must be 1 to 1,440 minutes.');
  // No token limit is asked for; a scope keeps whatever budget it already had (none for new tasks).
  if(s.limits&&t!==Math.round(s.limits.time_limit_s/60))s.limits.time_limit_s=t*60;
  errorBox.replaceChildren();for(const e of errors)el('p','',e,errorBox);
  if(!errors.length)onSave(s);
 };
 return form;
}
window.glossatorScope={chips,editor,approved,networkLabel};
})();
