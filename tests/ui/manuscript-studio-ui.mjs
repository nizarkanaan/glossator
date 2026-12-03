/* In-app Manuscript Studio UI suite (docs/design/specs/2026-12-03-manuscript-studio-design.md). */
import {install,requests,assert,text,fit,ev,resetSeq} from './research-fixture.mjs';

export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 resetSeq();
 const history=[ev('r1','status',{state:'idle',detail:'',queue_position:null,reason:null}),ev('r1','message',{role:'assistant',text:'Done.',final:true},'m1')];
 const task={id:'r1',mode:'agent',kind:'research',project_id:null,title:'Cache Warming Study',status:'idle',provider:'claude',model:null};
 await install(page,url,{researchRows:[task],history:{r1:history}});
 await page.evaluate(()=>{
  const f=window.rFixture,post=window.webkit.messageHandlers.glossator.postMessage;
  const templates=[
   {id:'neurips_latex',label:'NeurIPS / ICML (LaTeX)',format:'latex',entry_file:'main.tex',sections:[{id:'abstract',heading:'Abstract'},{id:'experiments',heading:'Experiments'}]},
   {id:'markdown_preprint',label:'Markdown Preprint (.md)',format:'markdown',entry_file:'manuscript.md',sections:[{id:'abstract',heading:'Abstract'},{id:'results',heading:'Results'}]},
  ];
  const available=[{
   brief_id:'b'.repeat(32),question:'When does cache warming help?',version:1,
   run_id:'1'.repeat(12)+'4abc8123'+'a'.repeat(12),run_status:'completed',run_summary:'Main run completed.',
   revision:1,assessment:'supported',decision:'advance',
   siblings:[{id:'2'.repeat(12)+'4abc8123'+'b'.repeat(12),status:'completed',summary:'Ablation run completed.'}],
  }];
  const refs={
   citations:[{ref:'E1',bibtex_key:'glossator1',title:'Query latency under warming',year:2021,insert:'\\cite{glossator1}'}],
   measurements:[{ref:'R1.M1',name:'Median change',amount:'4.2 ms',output:'metrics.csv#row=1',run_status:'completed',insert:'Median change was 4.2 ms [R1.M1].'}],
   exhibits:[{ref:'R1.F1',kind:'figure',path:'figures/latency.png',caption:'Latency plot.',insert:'\\includegraphics{figures/latency.png}'}],
  };
  let ms=null,sug={status:'idle',section_id:null,body:null,error:'',manuscript_revision:null,audit_summary:null};
  const makeAudit=()=>({
   format:'latex',
   sections:ms&&ms.sections.some(s=>s.body.trim())?[{title:'Experiments',claims:[{text:'Median change was 4.2 ms [R1.M1].',status:'traced',reason:'Traces to R1.M1.',sources:[{ref:'R1.M1',label:'Median change',detail:'4.2 ms',locator:'R1 · metrics.csv#row=1'}]}]}]:[],
   figures:[],
   summary:ms&&ms.sections.some(s=>s.body.trim())?{total_claims:1,traced:1,needs_review:0,figures_checked:0,missing_figures:0}:{total_claims:0,traced:0,needs_review:0,figures_checked:0,missing_figures:0},
  });
  const view=()=>({manuscript:ms?JSON.parse(JSON.stringify(ms)):null,audit:ms?makeAudit():null,refs:ms?refs:null,suggestion:JSON.parse(JSON.stringify(sug)),available,templates});
  window.webkit.messageHandlers.glossator.postMessage=function(r){
   if(!r.method.startsWith('manuscript_')||r.method==='manuscript_packet_open'||r.method==='manuscript_paragraph_audit'||r.method==='manuscript_draft_audit')return post(r);
   f.requests.push(JSON.parse(JSON.stringify(r)));const p=r.params||{};let result;
   if(r.method==='manuscript_get')result=view();
   else if(r.method==='manuscript_bind'){
    const tpl=templates.find(t=>t.id===p.template)||templates[0];
    ms={v:1,revision:1,template:tpl.id,title:'Cache Warming Study',authors:[],sections:tpl.sections.map(s=>({...s,body:''})),binding:p,run_count:1+(p.extra_run_ids||[]).length};
    result=view();
   }else if(r.method==='manuscript_save'){
    ms={...ms,revision:ms.revision+1,title:p.title,authors:p.authors,sections:p.sections};
    result=view();
   }else if(r.method==='manuscript_section_suggest'){
    sug={status:'completed',section_id:p.section_id,body:'Latency dropped to 11 ms \\cite{glossator1}.',error:'',manuscript_revision:ms.revision,audit_summary:{total_claims:1,traced:1,needs_review:0,figures_checked:0,missing_figures:0}};
    result={suggestion:JSON.parse(JSON.stringify(sug))};
   }else if(r.method==='manuscript_export_bundle'){
    result={saved:true,entry_file:'main.tex',summary:makeAudit().summary};
   }
   queueMicrotask(()=>f.respond(r,result));
  };
 });

 await page.locator('[data-view=research]').click();
 await page.locator('[data-open-task=r1]').click();
 await page.locator('[data-agent-tab=manuscript]').click();
 const box=page.locator('#agent-manuscript');
 await page.locator('#manuscript-bind').waitFor();
 // Include sibling run and bind.
 await box.locator('.exhibit-check input[type=checkbox]').first().check();
 await page.locator('#manuscript-bind').click();
 await box.locator('.manuscript-note').filter({hasText:'Manuscript bound to reviewed evidence.'}).waitFor();

 // Insert a verified measurement chip into Experiments and save.
 await page.locator('#manuscript-sec-experiments').focus();
 await box.locator('.manuscript-chips summary').click();
 await box.locator('.manuscript-chip').filter({hasText:'R1.M1'}).click();
 assert((await page.locator('#manuscript-sec-experiments').inputValue()).includes('R1.M1'),'Chip inserted into active section');
 await page.locator('#manuscript-save').click();
 await box.locator('.manuscript-note').filter({hasText:'Manuscript saved and audited.'}).waitFor();
 assert((await text(box.locator('.manuscript-audit-bar'))).includes('1 traced'),'Live audit summary updated');

 // Export submission bundle.
 await page.locator('#manuscript-export').click();
 await box.locator('.manuscript-note').filter({hasText:'Saved submission bundle (main.tex).'}).waitFor();

 // Responsive fit check down to 320px.
 const fits=await fit(page,'manuscript',null,false);
 assert(!errors.length,'Page errors: '+errors.join('; '));
 return {checks:'manuscript studio tab, multi-run evidence binding, verified quick-insert chips, save & live audit summary, submission bundle ZIP export, responsive 320-1280 fit',fits:fits.length};
}
