/* Draft paragraph and packet live only in this task's reader. The native picker supplies the packet. */
(()=>{
function add(parent,tag,text,cls){
 const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;parent.append(node);return node;
}
function findings(parent,claims){
 for(const claim of claims){
  const article=add(parent,'article',null,'audit-claim'),traced=claim.status==='traced';
  article.dataset.status=traced?'traced':'needs_review';
  add(article,'h4',traced?'Traced':'Needs review');
  add(article,'p',claim.text,'audit-sentence');
  add(article,'p',claim.reason);
  if(!claim.sources.length)continue;
  const list=add(article,'ul');
  for(const source of claim.sources){
   const item=add(list,'li');
   add(item,'strong',source.ref+' · '+source.label);
   add(item,'p',source.detail,'audit-source-text');
   if(source.locator)add(item,'p',source.locator,'footnote');
  }
 }
}
function create(request){
 const panel=document.createElement('details');panel.id='manuscript-audit';panel.className='manuscript-audit';
 add(panel,'summary','Audit a manuscript paragraph');
 const form=add(panel,'div',null,'audit-form');
 add(form,'p','Compare a paragraph with the paper passages and measurements in a writing packet. Review the interpretation alongside each match.','footnote');
 const source=add(form,'div',null,'actions');
 const choose=add(source,'button','Choose writing packet');choose.id='audit-packet';choose.type='button';
 const filename=add(source,'span',null,'audit-filename');
 const identity=add(source,'span',null,'footnote');
 const label=add(form,'label','Manuscript paragraph');label.htmlFor='audit-paragraph';
 const draft=add(form,'textarea');draft.id=label.htmlFor;draft.rows=4;draft.maxLength=6000;
 const run=add(form,'button','Audit paragraph','primary');run.id='audit-run';run.type='button';
 const notice=add(form,'p',null,'footnote');notice.setAttribute('role','status');
 const error=add(form,'p',null,'error-text');error.setAttribute('role','alert');
 const results=add(form,'div',null,'audit-results');
 let packet=null,busy=false,revision=0;
 function update(){
  choose.disabled=busy;run.disabled=busy||!packet||!draft.value.trim();
  notice.hidden=!notice.textContent;error.hidden=!error.textContent;
 }
 draft.oninput=()=>{
  revision++;results.replaceChildren();notice.textContent='';error.textContent='';update();
 };
 choose.onclick=async()=>{
  busy=true;notice.textContent='';error.textContent='';update();
  try{
   const picked=await request('manuscript_packet_open',{});
   if(picked.cancelled){notice.textContent='Selection cancelled.';return;}
   packet=picked.packet_json;filename.textContent=picked.name;
   identity.textContent='Version '+picked.version+' · Run '+picked.run_id;
   results.replaceChildren();notice.textContent='Writing packet selected.';
  }catch(e){error.textContent=e.message||'Could not open the writing packet.';}
  finally{busy=false;update();}
 };
 run.onclick=async()=>{
  const before=revision;
  busy=true;notice.textContent='Checking paragraph…';error.textContent='';results.replaceChildren();update();
  try{
   const {claims}=await request('manuscript_paragraph_audit',{packet_json:packet,paragraph:draft.value});
   if(before!==revision)return;
   findings(results,claims);
   const count=claims.filter(claim=>claim.status==='needs_review').length;
   notice.textContent=claims.length===0?'No claims found.':claims.length+' '+(claims.length===1?'claim checked':'claims checked')+' · '+count+' '+(count===1?'needs review':'need review');
  }catch(e){
   if(before===revision){notice.textContent='';error.textContent=e.message||'Could not audit the paragraph.';}
  }finally{busy=false;update();}
 };
 update();return panel;
}
window.glossatorManuscriptAudit={create};
})();
