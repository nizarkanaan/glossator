/* Corpus tab (docs/design/specs/2026-11-20-task-corpus-design.md): every paper a research task found, merged,
   with its citation verdict, plus the references that could not be verified. Values come from sources and agents and
   are untrusted: every one is set with textContent, and links are https only (research.js `link`). Status is said in
   words; colour only repeats it. */
(()=>{
const R=window.glossatorResearch,RC=window.glossatorResearchCards;
const el=(tag,cls,text,parent)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);if(parent)parent.append(e);return e;};
const count=n=>Number(n||0).toLocaleString('en-US');
const plural=(n,one,many)=>count(n)+' '+(n===1?one:many||one+'s');
const str=v=>typeof v==='string'?v:v==null?'':String(v);
const SHOWN=50;
const MAX_SELECTED=50;
const VERDICT={verified:'Verified',retracted:'Retracted: do not cite'};
const OPEN={mismatch:'Not verified: differs from the published record',not_found:'Not verified: not found in the sources checked',unchecked:'Not checked'};
const FIELD={title:'title',year:'year',authors:'authors',doi:'DOI',arxiv_id:'arXiv ID'};
const TOOL={research_search:'search',research_citations:'citations of',research_paper:'lookup',verify_citations:'citation check',bibtex_import:'BibTeX import',carry_forward:'carried forward'};
const FILTERS=[['all','All'],['verified','Checked'],['unchecked','Not checked'],['open','Open access'],['included','Included'],['excluded','Excluded']];
const SORTS=[['found','Order found'],['newest','Newest'],['cited','Most cited']];
const secure=u=>typeof u==='string'&&/^https:\/\//i.test(u);

const papersOf=data=>Array.isArray(data?.papers)?data.papers.filter(p=>p&&p.paper&&typeof p.paper==='object'):[];
const unverifiedOf=data=>Array.isArray(data?.unverified)?data.unverified.filter(u=>u&&typeof u==='object'):[];
const checked=p=>p.check&&VERDICT[p.check.status]?p.check.status:null;
const test={all:()=>true,verified:p=>!!checked(p),unchecked:p=>!checked(p),open:p=>secure(p.paper.oa_url),included:p=>p.screening?.decision==='include',excluded:p=>p.screening?.decision==='exclude'};
function matches(p,q){
 if(!q)return true;const r=p.paper;
 return [r.title,r.venue,...(Array.isArray(r.authors)?r.authors:[])].some(v=>str(v).toLowerCase().includes(q));
}
function sorted(list,how){
 const at=list.map((p,i)=>[p,i]);
 const key={newest:p=>-(Number.isInteger(p.paper.year)?p.paper.year:-1e9),cited:p=>-(Number.isSafeInteger(p.paper.citation_count)?p.paper.citation_count:-1)}[how];
 if(key)at.sort((a,b)=>key(a[0])-key(b[0])||a[1]-b[1]);
 return at.map(x=>x[0]);
}
function provenance(found,parent){
 const list=Array.isArray(found)?found.filter(f=>f&&typeof f==='object'):[];if(!list.length)return;
 const line=el('p','corpus-found footnote',null,parent);
 line.append(list.slice(0,3).map(f=>'Found by '+(str(f.member)||'an agent')+' ('+(TOOL[f.tool]||'research')+(f.query?' “'+str(f.query)+'”':'')+')').join('; ')+(list.length>3?'; and '+plural(list.length-3,'more time')+'.':'.'));
}
function referenceText(r){
 const a=Array.isArray(r?.authors)?r.authors.filter(x=>typeof x==='string'):[];
 const lead=[a.length>3?a.slice(0,3).join(', ')+' et al.':a.join(', '),Number.isInteger(r?.year)?'('+r.year+')':''].filter(Boolean).join(' ');
 const bits=[lead,str(r?.title)||str(r?.raw)].filter(Boolean).map(x=>/[.?!]$/.test(x)?x:x+'.');
 if(r?.doi)bits.push('doi:'+str(r.doi));if(r?.arxiv_id)bits.push('arXiv:'+str(r.arxiv_id));
 return bits.join(' ')||'Reference';
}
function unverifiedSection(parent,list){
 if(!list.length)return;
 const box=el('section','corpus-unverified',null,parent);box.setAttribute('aria-labelledby','corpus-unverified-title');
 el('h3','','References not verified ('+count(list.length)+')',box).id='corpus-unverified-title';
 el('p','footnote','Cited by the agents but not confirmed by the citation checker. Check these before you rely on them.',box);
 const ol=el('ol','reference-list',null,box);
 for(const u of list){
  const cls={mismatch:'mismatch',not_found:'not-found',unchecked:'unchecked'}[u.status]||'unknown';
  const li=el('li','reference '+cls,null,ol);
  const head=el('p','reference-status',null,li);el('strong','',OPEN[u.status]||'Not verified',head);
  const f=(Array.isArray(u.fields)?u.fields:[]).filter(x=>typeof x==='string').map(x=>FIELD[x]||x);
  if(u.status==='mismatch'&&f.length)head.append(' in '+f.join(', '));
  if(u.status==='unchecked'&&u.reason)head.append(': '+str(u.reason));
  el('p','reference-input',referenceText(u.reference),li);
  if(u.closest&&typeof u.closest==='object'){const line=el('p','footnote reference-match',null,li);line.append('Closest record: ');const name=str(u.closest.title)||'Untitled';if(!R.link(u.closest.url,name,line))line.append(name);line.append('. '+referenceText({authors:u.closest.authors,year:u.closest.year,doi:u.closest.doi}).replace(/^Reference$/,''));}
 }
}

function render(container,data,ui,{refresh,loading,error,actionError,actionKind,onClearActionError,onCompare,compareBlocked,retry,onImportBibtex,onExportPrisma,onAttachPdf,onRemovePdf,onScreen,onCarryForward,taskTitle,taskProvider,taskModel,busy,note}){
 const keep=document.activeElement&&container.contains(document.activeElement)?{id:document.activeElement.id,start:document.activeElement.selectionStart}:null;
 container.replaceChildren();
 el('h2','visually-hidden','Corpus',container);
 el('p','tab-guide footnote','Every paper found or imported for this study. Screen papers with Include/Exclude, attach local PDFs for full-text reading, compare selected papers in Evidence, or carry them into a follow-up study.',container);
 if(error){
  const box=el('div','corpus-error-box',null,container);
  el('p','error-text',error,box).setAttribute('role','alert');
  const again=el('button','link-button','Retry loading the Corpus',box);again.type='button';again.disabled=!!loading;again.onclick=retry;
 }
 if(actionError){
  const box=el('div','corpus-error-box',null,container);
  el('p','error-text',actionError,box).setAttribute('role','alert');
  const hint={
   import:'Check that the file is a valid UTF-8 .bib file with entries like @article{...} or @inproceedings{...}, then try another file.',
   export:'Make sure you have permission to save to the chosen folder and try exporting again.',
   pdf:'Choose a text-readable PDF (scanned image-only PDFs have no extractable text).',
   screen:'Your Corpus is still loaded. You can try updating the screening decision again.',
   carry:'Select 1 to 50 papers and enter a study title, then try creating the follow-up study again.'
  }[actionKind]||'';
  if(hint)el('p','footnote',hint,box);
  const acts=el('div','corpus-error-actions',null,box);
  if(actionKind==='import'&&onImportBibtex){const tryBib=el('button','link-button','Choose another .bib file',acts);tryBib.type='button';tryBib.disabled=!!busy;tryBib.onclick=onImportBibtex;}
  if(onClearActionError){const dis=el('button','link-button','Dismiss',acts);dis.type='button';dis.onclick=onClearActionError;}
 }
 if(!data){el('p','muted',loading?'Loading the corpus…':'The corpus is not loaded yet.',container);return;}
 const papers=papersOf(data),unverified=unverifiedOf(data),verified=papers.filter(p=>checked(p)==='verified').length;
 const summary=el('p','corpus-summary',null,container);
 summary.textContent=plural(papers.length,'paper')+' · '+count(verified)+' verified'+(unverified.length?' · '+plural(unverified.length,'reference')+' not verified':'');
 if(onImportBibtex||onExportPrisma){
  const lib=el('div','corpus-tools corpus-library',null,container);
  if(onImportBibtex){
   const imp=el('button','','Import BibTeX (.bib)',lib);imp.type='button';imp.id='corpus-import-bibtex';
   imp.disabled=!!(busy||loading);imp.onclick=onImportBibtex;
  }
  if(onExportPrisma){
   const exp=el('button','','Export PRISMA-S log',lib);exp.type='button';exp.id='corpus-export-prisma';
   exp.disabled=!!(busy||loading);exp.onclick=onExportPrisma;
  }
 }
 if(note){const n=el('p','footnote corpus-note',note,container);n.setAttribute('role','status');}
 if(data.incomplete>0)el('p','notice','Some earlier results could not be read, so this list may be incomplete.',container);
 if(data.full)el('p','notice','This task found more papers than the corpus keeps. Later papers are not listed.',container);
 unverifiedSection(container,unverified);
 const selection=ui.selected,byId=new Map(papers.map(p=>[p.selection_id,p]));
 const missing=[...selection].filter(id=>!byId.has(id));
 if(missing.length){
  const note=el('p','notice',plural(missing.length,'selected paper is','selected papers are')+' no longer in the Corpus. ',container);
  const remove=el('button','link-button','Remove unavailable papers',note);remove.type='button';
  remove.onclick=()=>{for(const id of missing)selection.delete(id);refresh();container.querySelector('#corpus-search')?.focus();};
 }
 if(!papers.length){el('p','empty muted','No papers yet. Papers appear here as agents search, or import a Zotero / BibTeX reading list.',container);return;}

 const tools=el('div','corpus-tools',null,container);
 const sl=el('label','corpus-search',null,tools);el('span','visually-hidden','Search the corpus',sl);
 const input=el('input',null,null,sl);input.type='search';input.id='corpus-search';input.placeholder='Search titles, authors and venues';input.value=ui.q||'';input.autocomplete='off';
 input.oninput=()=>{ui.q=input.value;ui.all=false;refresh();};
 const so=el('label','corpus-sort',null,tools);so.append('Sort ');const sel=el('select',null,null,so);sel.id='corpus-sort';
 for(const [v,t] of SORTS){const o=el('option',null,t,sel);o.value=v;}sel.value=ui.sort||'found';sel.onchange=()=>{ui.sort=sel.value;refresh();};
 const group=el('div','corpus-filters',null,container);group.setAttribute('role','group');group.setAttribute('aria-label','Show');
 for(const [k,t] of FILTERS){const b=el('button','',t+' '+count(papers.filter(test[k]).length),group);b.type='button';b.id='corpus-filter-'+k;b.setAttribute('aria-pressed',String((ui.filter||'all')===k));b.onclick=()=>{ui.filter=k;ui.all=false;refresh();};}

 const q=str(ui.q).trim().toLowerCase();
 const shown=sorted(papers.filter(p=>test[ui.filter||'all'](p)&&matches(p,q)),ui.sort||'found');
 const live=el('p','footnote corpus-count',(shown.length===papers.length?'Showing all ':'Showing '+count(shown.length)+' of ')+plural(papers.length,'paper'),container);live.setAttribute('role','status');
 const checks=[];
 const bar=el('div','corpus-tools',null,container);
 const compare=el('button','','Compare selected papers',bar);compare.type='button';compare.id='corpus-compare';
 compare.onclick=()=>onCompare(new Map([...selection].map(id=>{
  const p=byId.get(id),flag=checked(p)==='retracted'||p.paper.retracted===true;
  return [id,RC.paperTitle(p.paper)+(flag?' (retracted)':'')];
 })));
 let carryBtn=null;
 if(onCarryForward){
  carryBtn=el('button','quiet','Carry selected to new study',bar);carryBtn.type='button';carryBtn.id='corpus-carry-forward';
  carryBtn.onclick=()=>{ui.carryOpen=!ui.carryOpen;if(ui.carryOpen&&!ui.carryTitle)ui.carryTitle='Follow-up: '+(taskTitle||'Research study');refresh();};
 }
 const total=el('span','footnote',null,bar);total.setAttribute('role','status');
 const clear=el('button','link-button','Clear selection',bar);clear.type='button';
 clear.onclick=()=>{selection.clear();ui.carryOpen=false;refresh();container.querySelector('#corpus-search')?.focus();};
 if(onCarryForward&&ui.carryOpen&&selection.size&&!missing.length){
  const cf=el('div','corpus-carry-form',null,container);
  const lbl=el('label','','Follow-up study title',cf);
  const inp=el('input',null,null,cf);inp.id='corpus-carry-title';lbl.htmlFor=inp.id;inp.maxLength=200;inp.value=ui.carryTitle||'';inp.disabled=!!(busy||loading);
  inp.oninput=()=>{ui.carryTitle=inp.value;};
  const P=window.glossatorProviders;
  const currentProv=taskProvider||P?.routeFor?.('orchestrator')?.provider||'claude';
  if(!ui.carryProvider)ui.carryProvider=currentProv;
  const provList=P?.list?.().length?P.list():[{name:'claude',title:'Claude'},{name:'codex',title:'Codex'}];
  const plbl=el('label','','Follow-up Orchestrator provider',cf);
  const psel=el('select',null,null,cf);psel.id='corpus-carry-provider';plbl.htmlFor=psel.id;psel.disabled=!!(busy||loading);
  for(const item of provList){
   const isSame=item.name===currentProv;
   const opt=el('option','',item.title+(isSame?' (same as this study'+(taskModel?' · '+taskModel:'')+')':''),psel);
   opt.value=item.name;
  }
  psel.value=provList.some(x=>x.name===ui.carryProvider)?ui.carryProvider:currentProv;
  psel.onchange=()=>{ui.carryProvider=psel.value;refresh();};
  if(psel.value!==currentProv){
   el('p','footnote provider-warn','Heads up: this follow-up study will use '+(P?.title?.(psel.value)||psel.value)+' instead of this study’s '+(P?.title?.(currentProv)||currentProv)+'.',cf);
  }else{
   el('p','footnote','Inherits this study’s provider'+(taskModel?' ('+taskModel+')':'')+'. You will review and approve the new study’s scope before it runs.',cf);
  }
  const acts=el('div','actions',null,cf);
  const go=el('button','primary','Create follow-up study',acts);go.type='button';go.id='corpus-carry-submit';go.disabled=!!(busy||loading);
  go.onclick=()=>{const t=str(ui.carryTitle).trim();if(!t)return;const ids=[...selection];const chosenProv=psel.value||currentProv;const chosenModel=chosenProv===currentProv?(taskModel||null):null;ui.carryOpen=false;onCarryForward(ids,t,{provider:chosenProv,model:chosenModel});};
  const cancel=el('button','quiet','Cancel',acts);cancel.type='button';
  cancel.onclick=()=>{ui.carryOpen=false;refresh();};
 }
 function updateSelection(){
  compare.disabled=!selection.size||!!missing.length||compareBlocked;clear.hidden=!selection.size;
  if(carryBtn)carryBtn.disabled=!selection.size||!!missing.length||!!(busy||loading);
  total.textContent=count(selection.size)+' of '+MAX_SELECTED+' selected';
  for(const check of checks){
   check.checked=selection.has(check.value);
   check.disabled=!check.checked&&selection.size>=MAX_SELECTED;
  }
 }
 if(!shown.length){el('p','empty muted','No papers match. Clear the search or choose All.',container);}
 const ol=el('ol','paper-list corpus-list',null,container);ol.setAttribute('aria-label','Papers');
 for(const p of shown.slice(0,ui.all?shown.length:SHOWN)){
  const li=RC.paper(p.paper,ol,{abstract:true}),v=checked(p);
  li.classList.add('corpus-paper',v?'is-'+v:'is-unchecked');
  const head=li.querySelector('.paper-title');
  if(p.selection_id){
   const title=head.firstElementChild.textContent,check=el('input');check.type='checkbox';
   check.value=p.selection_id;check.id='corpus-pick-'+p.selection_id;check.setAttribute('aria-label','Select '+title);
   check.onchange=()=>{
    if(check.checked)selection.add(check.value);
    else selection.delete(check.value);
    updateSelection();
   };
   head.prepend(check);checks.push(check);
  }
  el('span','paper-verdict',v?VERDICT[v]:'Not checked',head);
  if(p.possible_duplicate_of&&typeof p.possible_duplicate_of==='object'){
   const dup=p.possible_duplicate_of;
   const noteLine=el('p','footnote corpus-dup-note',null,li);
   noteLine.append('Possible duplicate (incomplete metadata) of “'+(str(dup.title)||'another record')+'”'+(dup.doi?' (doi:'+str(dup.doi)+')':'')+(dup.verified?' — verified record already in Corpus':'')+'. Review before including.');
  }
  provenance(p.found,li);
  if(p.selection_id&&onScreen){
   const scr=p.screening&&typeof p.screening==='object'?p.screening:null;
   const dec=scr?.decision||'unscreened';
   const sRow=el('div','corpus-screen-row',null,li);
   const inc=el('button','quiet','Include',sRow);inc.type='button';inc.setAttribute('aria-pressed',String(dec==='include'));inc.disabled=!!(busy||loading);
   inc.onclick=()=>onScreen(p.selection_id,dec==='include'?'unscreened':'include','');
   const exc=el('button','quiet','Exclude',sRow);exc.type='button';exc.setAttribute('aria-pressed',String(dec==='exclude'));exc.disabled=!!(busy||loading);
   exc.onclick=()=>onScreen(p.selection_id,dec==='exclude'?'unscreened':'exclude',scr?.reason||'');
   if(dec==='exclude'){
    const rInp=el('input','corpus-screen-reason',null,sRow);rInp.type='text';rInp.maxLength=240;rInp.placeholder='Exclusion reason (e.g., Wrong population)';
    rInp.setAttribute('aria-label','Exclusion reason');rInp.value=str(scr?.reason||'');rInp.disabled=!!(busy||loading);
    const saveR=el('button','link-button','Save reason',sRow);saveR.type='button';saveR.disabled=!!(busy||loading);
    saveR.onclick=()=>onScreen(p.selection_id,'exclude',rInp.value);
   }
  }
  if(p.selection_id&&(onAttachPdf||onRemovePdf)){
   const pdfRow=el('div','corpus-pdf-row',null,li);
   if(p.local_pdf&&typeof p.local_pdf==='object'){
    el('span','footnote','PDF attached: '+str(p.local_pdf.filename||'paper.pdf'),pdfRow);
    if(onRemovePdf){
     const rem=el('button','link-button','Remove PDF',pdfRow);rem.type='button';rem.disabled=!!(busy||loading);
     rem.onclick=()=>onRemovePdf(p.selection_id);
    }
   }else if(onAttachPdf){
    const att=el('button','link-button','Attach PDF',pdfRow);att.type='button';att.disabled=!!(busy||loading);
    att.onclick=()=>onAttachPdf(p.selection_id);
   }
  }
 }
 updateSelection();
 if(shown.length>SHOWN){const b=el('button','link-button',ui.all?'Show fewer':'Show all '+plural(shown.length,'paper'),container);b.type='button';b.id='corpus-more';b.setAttribute('aria-expanded',String(!!ui.all));b.onclick=()=>{ui.all=!ui.all;refresh();};}
 if(keep?.id){const again=document.getElementById(keep.id);if(again){again.focus();if(keep.start!=null&&again.setSelectionRange)try{again.setSelectionRange(keep.start,keep.start);}catch{}}}
}

window.glossatorCorpus={render};
})();
