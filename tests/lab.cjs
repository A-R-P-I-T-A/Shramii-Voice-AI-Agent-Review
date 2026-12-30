const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
   const page=await browser.newPage({viewport:{width:1280,height:860}});
   page.setDefaultTimeout(9000);page.on('dialog',d=>d.accept());
   page.on('pageerror',e=>console.error(e.message));
   await page.goto('http://127.0.0.1:8765');
   await page.click('nav a[href="#settings"]');await page.click('#settings a[href="/lab"]');
   await page.waitForSelector('#visits tr');
   async function click(selector){
     const [res]=await Promise.all([page.waitForResponse(r=>r.request().method()==='POST'),page.click(selector)]);
     assert.equal(res.status(),200);
     await page.waitForSelector('#reset:enabled');
     return res.json();
   }
   await click('#reset');
   assert.match((await click('#incoming button')).result,/pending/);
   await page.selectOption('[name=intent]','2');
   await page.check('[name=approved]');
   const first=await click('#incoming button');
   assert.equal(first.offers[0].customer,11);
   const next=await click('#staffForm button');
   assert.equal(next.offers[0].customer,13);
   await page.screenshot({path:'.local/lab.png'});
   await page.fill('[name=message]','Smoke');
   const urgent=await click('#incoming button');
   assert.equal(urgent.alerts[0].responder,'Asha');
   await page.fill('[name=target]','5');
   assert.equal((await click('#staffForm button')).alerts[0].responder,'Joy');
   await page.selectOption('[name=actor]','Joy');
   await page.selectOption('[name=action]','ack');
   await page.fill('[name=target]','1');
   assert.equal((await click('#staffForm button')).alerts[0].acknowledged,true);
   await page.setViewportSize({width:375,height:812});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   await click('#reset');
   console.log('Operations passed: enquiry, approved cancellation, FIFO expiry, smoke interrupt, backup, acknowledgement, mobile width.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
