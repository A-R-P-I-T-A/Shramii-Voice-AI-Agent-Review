const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'chrome'});
 try{
 const p=await b.newPage({viewport:{width:1440,height:970}});
 const base='http://127.0.0.1:8784';
 const events=[],errors=[];
 p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>d.accept());
 p.setDefaultTimeout(10000);p.setDefaultNavigationTimeout(20000);
 const go=id=>p.click('nav a[href="#'+id+'"]');
 const shot=f=>p.screenshot({path:'.local/'+f+'.png'});
 const state=async()=>await (await p.request.get(base+'/state')).json();
 async function post(selector){
   const start=Date.now();
   const [res]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST',{timeout:42000}),p.click(selector)]);
   const data=await res.json();
   assert.equal(res.status(),200,JSON.stringify(data).slice(0,120));
   await p.waitForSelector('#refresh:enabled');
   const event={at:new Date().toISOString(),path:new URL(res.url()).pathname,http:res.status(),elapsed:Date.now()-start,case:data.case,status:data.actual??data.history?.[1]?.status,route:data.history?.[1]?.route};
   console.log(event.path,event.case,event.status,event.elapsed);
   events.push(event);return data;
 }
 await p.goto(base);await p.waitForSelector('.visit');
 await go('settings');await post('#reset');await go('overview');await shot('overview');
 await go('assistant');await post('[data-key="1"]');await p.fill('#text','okay');
 const reply=await post('.primary');assert.equal(reply.history[1].status,'missing');
 assert(!reply.history[1].route.includes('detail'));assert(await p.isEnabled('#text'));
 await shot('assistant');
 const before=await state();await go('test');
 const cases=[];
 for(let i=1;i<=8;i++){
   const item=await post('#results article:nth-child('+i+') button');
   assert(item.passed);cases.push(item);
 }
 assert.deepEqual(await state(),before);
 fs.writeFileSync('acceptance/test-lab.json',JSON.stringify(cases,null,2));
 await go('assistant');
 await p.route('**/reply',route=>route.abort('failed'),{times:1});
 await p.fill('#text','okay');await p.click('.primary');
 await p.waitForSelector('#error:visible');await p.waitForSelector('#text:enabled');
 assert.match(await p.innerText('#error'),/not recorded/);
 events.push({controlled:'network failure',recovered:true});
 await p.route('**/reply',async route=>{await route.fetch();await route.abort('failed')},{times:1});
 await p.click('.primary');await p.waitForSelector('#text:enabled');
 assert.match(await p.innerText('#error'),/Saved status: missing/);
 events.push({controlled:'lost response after commit',recovered:true});
 await p.selectOption('#customer','2');await post('[data-key="2"]');
 assert(await p.isHidden('#form'));assert.match(await p.innerText('#end'),/ended/);
 await go('waiting');await shot('waiting');
 await go('assistant');await p.selectOption('#customer','3');await post('[data-key="1"]');
 await p.fill('#text','Actually, I will not be home');await post('.primary');
 await go('support');await p.click('#tickets .ticket');assert.match(await p.innerText('#chat'),/not be home/);
 await go('insights');await shot('insights');
 await p.setViewportSize({width:375,height:812});
 for(const key of ['overview','assistant','appointments','technicians','waiting','support','test','insights','settings']){
   await go(key);assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),key);
   if(key==='assistant')await shot('mobile');
 }
 await post('#reset');
 assert.deepEqual(errors,[]);
 fs.writeFileSync('acceptance/browser.json',JSON.stringify(events,null,2));
 console.log('All 8 isolated runs, receipt recovery, 9 mobile pages and terminal states passed');
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
