/* Archive and delete of research tasks (docs/superpowers/specs/2026-11-20-archive-delete-design.md), from fixture data
   only: archive moves a task to the sidebar's Archived list and Restore brings it back; delete asks first, says what
   goes (conversation, report and corpus, subagents), and lands on the Research page with a note; a working task cannot
   be archived or deleted. */
import {install,requests,assert,text,resetSeq} from './research-fixture.mjs';
const r=(id,title,status,extra={})=>({id,mode:'agent',kind:'research',project_id:null,title,status,provider:'codex',model:null,role:'orchestrator',...extra});

export default async function check(page,url){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 resetSeq();
 await install(page,url,{researchRows:[r('q1','Fallback evidence','idle'),r('q2','Second question','idle'),r('q2a','Researcher','completed',{parent_task_id:'q2',role:'researcher'}),
  r('q2b','Citation checker','completed',{parent_task_id:'q2',role:'citation_checker'}),r('q3','Busy question','running')],history:{},
  deleteChecks:{q2:{working:false,subagents:2,kind:'research'}}});
 const side=page.locator('#sidebar-tasks'),menu=page.locator('.task-menu'),dialog=page.locator('#delete-dialog');
 const openMenu=async id=>{await side.locator('[data-sidebar-task='+id+']').click({button:'right'});await menu.waitFor();};

 // The details panel has no archive or delete controls.
 await page.locator('[data-view=research]').click();
 await side.locator('[data-sidebar-task=q1]').click();
 assert(await page.locator('#agent-manage').count()===0&&await page.locator('#task-delete').count()===0,'No controls in the panel');

 // Right-click: Open, Archive, Delete; Archive moves the task to the Archived list; Restore from its menu.
 await openMenu('q1');
 assert(JSON.stringify(await menu.locator('[role=menuitem]').allTextContents())===JSON.stringify(['Open','Archive','Delete…']),'Menu items');
 await menu.locator('[data-action=archive]').click();
 await page.waitForFunction(()=>document.querySelector('#sidebar-tasks .side-archived-toggle'));
 assert(JSON.stringify((await requests(page,'task_archive')).at(-1))===JSON.stringify({task_id:'q1',archived:true}),'Archive request');
 assert((await text(page.locator('#info'))).includes('Archived “Fallback evidence”'),'Archive note');
 assert((await text(side.locator('[data-sidebar-task=q1]'))).includes('Archived')&&await side.locator('.side-group.done [data-sidebar-task=q1]').count()===0,'In the Archived list');
 // Keyboard: Shift+F10 on the focused task, arrows, Enter.
 await side.locator('[data-sidebar-task=q1]').focus();await page.keyboard.press('Shift+F10');await menu.waitFor();
 assert(await page.evaluate(()=>document.activeElement?.dataset.action)==='open','Menu focuses its first item');
 await page.keyboard.press('ArrowDown');assert((await page.evaluate(()=>document.activeElement?.textContent))==='Restore','Arrow moves');
 await page.keyboard.press('Enter');
 await page.waitForFunction(()=>!document.querySelector('#sidebar-tasks .side-archived-toggle'));
 await openMenu('q1');await page.keyboard.press('Escape');
 assert(await menu.count()===0&&await page.evaluate(()=>document.activeElement?.dataset.sidebarTask)==='q1','Escape closes and returns focus');

 // A working task: Stop is offered; Archive and Delete are disabled.
 await openMenu('q3');
 assert(JSON.stringify(await menu.locator('[role=menuitem]').allTextContents())===JSON.stringify(['Open','Stop','Archive','Delete…']),'Working menu');
 assert((await menu.locator('[data-action=delete]').getAttribute('aria-disabled'))==='true'&&(await text(menu)).includes('Stop this task to archive or delete it.'),'Working locked');
 await menu.locator('[data-action=delete]').click({force:true});
 assert(await dialog.evaluate(d=>!d.open),'Disabled delete does nothing');
 await page.mouse.click(900,600);

 // The dialog says what goes, with no branch or merge choice, and focuses Cancel.
 await openMenu('q2');await menu.locator('[data-action=delete]').click();
 await page.waitForFunction(()=>document.querySelector('#delete-dialog #delete-confirm'));
 const card=await text(dialog);
 assert(card.includes('Delete “Second question”?')&&card.includes('its conversation, its report and corpus and 2 subagents')&&card.includes('cannot be undone'),'What goes: '+card);
 assert(!/branch|merge|project/i.test(card),'Code words in the dialog: '+card);
 assert(JSON.stringify(await dialog.locator('button').allTextContents())===JSON.stringify(['Delete permanently','Cancel']),'Buttons');
 assert(await page.evaluate(()=>document.activeElement?.id)==='delete-cancel','Cancel focused');
 await page.keyboard.press('Enter');
 assert(await dialog.evaluate(d=>!d.open)&&(await requests(page,'task_delete')).length===0,'Cancel deletes nothing');

 // Delete permanently: the exact request, a note, and the task leaves the sidebar with its subagents.
 await openMenu('q2');await menu.locator('[data-action=delete]').click();
 await page.waitForFunction(()=>document.querySelector('#delete-dialog #delete-confirm'));
 await dialog.locator('#delete-confirm').click();
 await page.waitForFunction(()=>(document.getElementById('info').textContent||'').includes('Deleted'));
 assert(JSON.stringify((await requests(page,'task_delete')).at(-1))===JSON.stringify({task_id:'q2'}),'Delete request');
 assert((await text(page.locator('#info')))==='Deleted “Second question”.','Note: '+await text(page.locator('#info')));
 await page.waitForFunction(()=>!document.querySelector('[data-sidebar-task=q2]'));
 assert(await page.evaluate(()=>window.rFixture.research.every(x=>!['q2','q2a','q2b'].includes(x.id))),'Subagents left behind');

 // Deleting the task on screen lands on the Research page with the note.
 await side.locator('[data-sidebar-task=q1]').click();await page.waitForFunction(()=>!document.getElementById('agent-view').hidden);
 await openMenu('q1');await menu.locator('[data-action=delete]').click();
 await page.waitForFunction(()=>document.querySelector('#delete-dialog #delete-confirm'));
 assert((await text(dialog)).includes('its conversation and its report and corpus.'),'No subagents named: '+await text(dialog));
 await dialog.locator('#delete-confirm').click();
 await page.waitForFunction(()=>document.getElementById('agent-view').hidden&&!document.getElementById('research-desk').hidden);
 assert((await text(page.locator('#heading')))==='Research'&&(await text(page.locator('#info')))==='Deleted “Fallback evidence”.'&&await page.locator('[data-sidebar-task=q1]').count()===0,'Landed on Research');
 assert(!errors.length,'Page errors: '+errors.join('; '));
 return {checks:'no controls in the panel; right-click menu Open/Archive/Delete; archive to the Archived list and restore by keyboard (Shift+F10, arrows, Enter); Escape returns focus; working task offers Stop and disables Archive/Delete; delete dialog lists conversation, report and corpus and subagents with no branch or merge choice, Cancel focused and deletes nothing; exact delete request, note, subagents gone; deleting the open task lands on Research'};
}
