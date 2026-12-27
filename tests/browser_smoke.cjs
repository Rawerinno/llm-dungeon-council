const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const assert=require('node:assert/strict');
const ROOT=path.resolve(__dirname,'..');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'dungeon-smoke-'));
const port=18766,origin='http://127.0.0.1:'+port;
const server=spawn(process.env.PYTHON||'python',['-m','dungeon.server','--port',String(port),'--data',path.join(temp,'test.sqlite3')],{cwd:ROOT,stdio:['ignore','pipe','pipe']});
let browser;
(async()=>{
 try{
  for(let i=0;i<80;i++){try{const r=await fetch(origin);if(r.ok)break;}catch(_){}if(i===79)throw Error('Server not ready');await new Promise(r=>setTimeout(r,150));}
  browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(origin);await page.locator('body.ready').waitFor();
  assert.equal(await page.locator('.model-toggle').count(),6);
  await page.locator('#select-all').click();
  await page.locator('#create').click();
  await page.locator('#active').waitFor({state:'visible'});
  assert.equal(await page.locator('.branch-card').count(),6);
  await page.locator('#action-kind').selectOption('investigate');
  await page.locator('#action-text').fill('I investigate the bridge.');
  await page.locator('#send').click();
  await page.waitForFunction(()=>document.querySelector('#turn-count').textContent==='1');
  assert.equal(await page.locator('.turn-entry').count(),6);
  const outcomes=await page.locator('.turn-entry .outcome').allTextContents();
  assert.equal(new Set(outcomes.filter(x=>x.startsWith('d20'))).size,1);
  assert.match(await page.locator('#campaign-mode').textContent(),/Scripted demo/);
  await page.locator('#action-kind').selectOption('rest');await page.locator('#action-text').fill('I rest by the fire.');await page.locator('#send').click();
  await page.waitForFunction(()=>document.querySelector('#turn-count').textContent==='2');
  await page.locator('#toggle-history').click();assert.equal(await page.locator('.turn-entry').count(),12);
  const download=page.waitForEvent('download');await page.locator('#export').click();
  const file=await download;const content=JSON.parse(fs.readFileSync(await file.path(),'utf8'));
  assert.equal(content.turn,2);assert.equal(content.mode,'demo');assert.equal(Object.keys(content.branches).length,6);
  await page.reload();await page.locator('#active').waitFor({state:'visible'});assert.equal(await page.locator('#turn-count').textContent(),'2');
  await page.setViewportSize({width:390,height:844});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  fs.mkdirSync(path.join(ROOT,'test-artifacts'),{recursive:true});await page.screenshot({path:path.join(ROOT,'test-artifacts','dungeon-mobile-demo.png'),fullPage:true});
  await page.setViewportSize({width:1440,height:1000});await page.screenshot({path:path.join(ROOT,'test-artifacts','dungeon-desktop-demo.png'),fullPage:true});
  assert.deepEqual(errors,[]);
  console.log('Demo browser smoke test passed.');
 }finally{if(browser)await browser.close();server.kill();fs.rmSync(temp,{recursive:true,force:true});}
})().catch(err=>{console.error(err);process.exitCode=1;});
