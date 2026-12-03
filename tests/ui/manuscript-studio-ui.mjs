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
  let referee={status:'idle',provider:null,model:null,manuscript_revision:null,report:null,error:'',created_at:null};
  let rebuttals={v:1,items:[]};
  let rebuttalDraft={status:'idle',item_id:null,response:null,error:'',audit_summary:null};
  let rebSeq=0;
  const makeAudit=()=>({
   format:'latex',
   sections:ms&&ms.sections.some(s=>s.body.trim())?[{title:'Experiments',claims:[{text:'Median change was 4.2 ms [R1.M1].',status:'traced',reason:'Traces to R1.M1.',sources:[{ref:'R1.M1',label:'Median change',detail:'4.2 ms',locator:'R1 · metrics.csv#row=1'}]}]}]:[],
   figures:[],
   summary:ms&&ms.sections.some(s=>s.body.trim())?{total_claims:1,traced:1,needs_review:0,figures_checked:0,missing_figures:0}:{total_claims:0,traced:0,needs_review:0,figures_checked:0,missing_figures:0},
  });
  const view=()=>({
   manuscript:ms?JSON.parse(JSON.stringify(ms)):null,audit:ms?makeAudit():null,refs:ms?refs:null,
   suggestion:JSON.parse(JSON.stringify(sug)),referee:JSON.parse(JSON.stringify(referee)),
   rival_provider:'codex',rebuttals:JSON.parse(JSON.stringify(rebuttals)),
   rebuttal_draft:JSON.parse(JSON.stringify(rebuttalDraft)),available,templates,
  });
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
   }else if(r.method==='manuscript_referee_start'){
    referee={
     status:'completed',provider:'codex',model:null,manuscript_revision:ms.revision,error:'',created_at:'2026-12-03T16:00:00Z',
     report:{
      overall_recommendation:'weak_accept',
      summary:'Clean paired cache-warming evaluation; add a cold-start baseline note.',
      scores:{
       soundness:{score:4,rationale:'Paired replay is solid.'},
       novelty_vs_corpus:{score:3,rationale:'Builds cleanly on Lovelace (2021).'},
       protocol_fidelity:{score:5,rationale:'Matches frozen protocol.'},
       baselines_and_ablation:{score:3,rationale:'Could discuss cold-start bursts.'},
      },
      critiques:[{id:'C1',severity:'major',target_section:'Experiments',reference:'R1.M1',comment:'Clarify p99 tail latency scope.',suggestion:'Note median-only scope in Experiments.'}],
     },
    };
    result={referee:JSON.parse(JSON.stringify(referee))};
   }else if(r.method==='manuscript_rebuttal_save'){
    const hasResp=!!(p.response&&p.response.trim());
    const audit=hasResp?{summary:{total_claims:1,traced:1,needs_review:0,figures_checked:0,missing_figures:0},sections:[]}:null;
    const id=p.item_id||('reb-'+(++rebSeq));
    const item={id,reviewer:p.reviewer,comment:p.comment,response:p.response||'',status:p.status||(hasResp?'drafted':'open'),audit,updated_at:'2026-12-03T16:01:00Z'};
    const idx=rebuttals.items.findIndex(x=>x.id===id);
    if(idx>=0)rebuttals.items[idx]=item;else rebuttals.items.push(item);
    result={rebuttals:JSON.parse(JSON.stringify(rebuttals)),item};
   }else if(r.method==='manuscript_rebuttal_delete'){
    rebuttals.items=rebuttals.items.filter(x=>x.id!==p.item_id);
    result={rebuttals:JSON.parse(JSON.stringify(rebuttals))};
   }else if(r.method==='manuscript_rebuttal_draft'){
    rebuttalDraft={status:'completed',item_id:p.item_id,response:'Median change was 4.2 ms [R1.M1].',error:'',audit_summary:{total_claims:1,traced:1,needs_review:0,figures_checked:0,missing_figures:0}};
    result={rebuttal_draft:JSON.parse(JSON.stringify(rebuttalDraft))};
   }else if(r.method==='manuscript_rebuttal_export'){
    result={saved:true,items:rebuttals.items.length,filename:'rebuttal-cache-warming-study.md'};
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

 // Rival-provider Referee Report subview (requires approved scope).
 await page.locator('#manuscript-view-referee').click();
 assert(await page.locator('#manuscript-referee-run').isDisabled(),'Referee run gated until scope approved');
 await page.locator('[data-agent-tab=details]').click();
 await page.locator('#agent-scope').getByRole('button',{name:'Approve scope',exact:true}).click();
 await page.locator('[data-agent-tab=manuscript]').click();
 await page.locator('#manuscript-referee-run').click();
 await box.locator('.referee-critique').first().waitFor();
 assert((await text(box)).includes('Recommendation: Weak accept')&&(await box.locator('.referee-score-card').count())===4,'Referee report recommendation and 4 score cards rendered');

 // Copy critique to Rebuttal Studio, save audited response, and export rebuttal Markdown.
 await box.locator('.referee-critique').first().getByRole('button',{name:'Copy to Rebuttal',exact:true}).click();
 await box.locator('.rebuttal-card').first().waitFor();
 await page.locator('#rebuttal-resp-reb-1').fill('Median change was 4.2 ms [R1.M1].');
 await page.locator('#rebuttal-save-reb-1').click();
 await box.locator('.manuscript-note').filter({hasText:'Saved and audited rebuttal response.'}).waitFor();
 assert((await text(box.locator('.rebuttal-card').first())).includes('1 traced'),'Rebuttal item audited inline');
 await page.locator('#rebuttal-export').click();
 await box.locator('.manuscript-note').filter({hasText:'Saved rebuttal letter (1 item).'}).waitFor();

 // Responsive fit check down to 320px.
 const fits=await fit(page,'manuscript',null,false);
 assert(!errors.length,'Page errors: '+errors.join('; '));
 return {checks:'manuscript studio tab, multi-run evidence binding, verified quick-insert chips, save & live audit summary, submission bundle ZIP export, rival-provider referee report, rebuttal studio & export, responsive 320-1280 fit',fits:fits.length};
}
