const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 const p=await browser.newPage({viewport:{width:1440,height:970}});
 p.on('dialog',d=>d.accept());
 await p.goto('http://127.0.0.1:8765');await p.waitForSelector('.visit');
 await p.waitForSelector('#insights .traceRefs a',{state:'attached',timeout:4500});
 assert.equal(await p.locator('#insights .traceRefs a').count(),2);
 await p.waitForTimeout(500);
 await p.screenshot({path:'.local/desk-final.png'});
 console.log(await p.innerText('#date'),await p.innerText('#metrics'));
 await p.click('nav a[href="#assistant"]');assert(await p.isEnabled('#text'));
 const base='http://127.0.0.1:8784';
 await p.goto(base+'/#settings');await p.waitForSelector('.visit',{state:'attached'});
 async function click(selector){
   const [res]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'),p.click(selector)]);
   assert(res.ok());await p.waitForSelector('#refresh:enabled');return res.json();
 }
 await click('#reset');await p.click('nav a[href="#assistant"]');
 const turns=[];
 for(const input of ['1','okay',"doesn't work",'school','near Riverside School','Washing machine se paani leak ho raha hai, kal subah 9 baje','change','17','okay','ys']){
   if(input!=='change')await p.fill('#text',input);
   const data=await click(input==='change'?'#change':'.primary'),s=data.history[1];
   console.log(input,s.status,s.reason,s.metrics.model_calls);
   turns.push({input,s,visit:data.visits.find(v=>v.customer===1),standby:data.standby});
   fs.writeFileSync('acceptance/dialogue.json',JSON.stringify(turns,null,2));
   if(input==='school')assert.match(s.reason,/school/);
   if(input.includes('leak'))assert.equal(s.status,'confirmed');
   if(input==='okay')assert.equal(s.metrics.model_calls,0);
 }
 assert.equal(turns.at(-2).visit.hour,9);
 assert.equal(turns.at(-1).visit.hour,17);
 assert.equal(turns.at(-1).visit.status,'confirmed');
 assert(turns.at(-1).standby.length>=2);
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
