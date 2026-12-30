const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'chrome'});
 try{
 const p=await b.newPage();const base='http://127.0.0.1:8782';
 await p.goto(base+'/#assistant');await p.waitForSelector('#customer option',{state:'attached'});
 const post=(id,text,version,uuid)=>p.request.post(base+'/reply',{headers:{Origin:base},data:{customer:id,text,version,id:uuid}});
 const {randomUUID}=require('crypto');
 await p.click('[data-key="1"]');await p.waitForSelector('#text:enabled');
 const start=Date.now();
 await p.fill('#text','my washer is noisy');
 const response=p.waitForResponse(r=>r.url().endsWith('/reply'));
 await p.click('.primary');await p.waitForSelector('#progress:visible');
 assert(await p.isDisabled('#text'));
 const other=await post(2,'7',0,randomUUID());
 assert.equal(other.status(),200);
 const concurrentMs=Date.now()-start;
 const same=await post(1,'2',1,randomUUID());assert.equal(same.status(),409);
 const data=await (await response).json();assert.equal(data.history[1].status,'retry');
 await p.waitForSelector('#text:enabled');
 const elapsed=Date.now()-start;
 assert(concurrentMs<elapsed);
 const key=randomUUID();
 const ok=await post(1,'okay',2,key);
 assert.equal(ok.status(),200);
 const dup=await post(1,'okay',3,key);assert.equal(dup.status(),409);
 const stat=await (await p.request.get(base+'/state')).json();
 assert.equal(stat.history[1].transcript.length,4);
 const report={utc:new Date().toISOString(),injection:'4s sleeping provider, 2s test deadline',elapsed,concurrentMs,status:data.history[1].status,sameCustomer:same.status(),duplicate:dup.status(),otherCustomer:other.status(),restored:true};
 console.log(report);fs.writeFileSync('acceptance/faults.json',JSON.stringify(report,null,2));
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
