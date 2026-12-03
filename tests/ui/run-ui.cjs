/* Isolated local Chrome; no account profile, source checkout or providers. live-ui runs the real backend with a fake runtime. */
const {chromium}=require('playwright');
const path=require('path');
const {pathToFileURL}=require('url');
const SUITES=['task-desk-ui','agent-ui','team-card-ui','subagents-ui','providers-ui','live-ui','hardening-ui','research-settings-ui','research-cards-ui','research-task-ui','corpus-ui','display-ui','reader-ui','manuscript-audit-ui','manuscript-studio-ui','sidebar-ui','manage-ui','claims-ui','evidence-ui','ideas-ui','experiment-plan-ui','research-e2e-ui','simple-view-ui'];
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
  for(const name of process.argv.slice(2).length?process.argv.slice(2):SUITES){
   const page=await browser.newPage({viewport:{width:1280,height:1000},colorScheme:'light'});
   await page.route(/^https?:/,route=>route.abort());
   const check=(await import(pathToFileURL(path.resolve('tests/ui/'+name+'.mjs')))).default;
   console.log(JSON.stringify({suite:name,...await check(page,pathToFileURL(path.resolve(process.env.GLOSSATOR_UI||'app/ui/index.html')).href)}));
   await page.close();
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
