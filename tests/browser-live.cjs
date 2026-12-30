// Use only with authorized free model access on a clean local review desk.
const {chromium}=require('playwright'), fs=require('fs'), assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'chrome'});
 try{
  const page=await b.newPage();
  const base='http://127.0.0.1:8784';
  await page.goto(base+'/#assistant'); await page.waitForSelector('#customer option',{state:'attached'});
  const current=await (await page.request.get(base+'/state')).json();
  assert.equal(current.history[1],undefined);
  await page.route('**/reply',async route=>{await new Promise(r=>setTimeout(r,22500));await route.abort().catch(()=>{});},{times:1});
  const start=Date.now();
  await page.fill('#text','okay');await page.click('.primary');
  await page.waitForSelector('#error:visible');await page.waitForSelector('#text:enabled');
  const timeout=await page.innerText('#error');assert.match(timeout,/timed out.*not recorded/);
  const deadlineMs=Date.now()-start;
  console.log('Browser deadline recovered',deadlineMs);
  await page.fill('#text','I would like to confirm tomorrow. Washer leaking near Blue Gate at 9 am');
  const [response]=await Promise.all([page.waitForResponse(r=>r.request().method()==='POST'),page.click('.primary')]);
  const result=await response.json(); const turn=result.history[1];
  console.log(turn.status,turn.route);
  assert.equal(turn.status,'confirmed');assert.equal(turn.details.slot,9);
  assert.equal(result.visits.find(v=>v.customer===1).status,'confirmed');
  await page.reload();await page.waitForSelector('#end:visible');
  assert(await page.isHidden('#form'));
  fs.writeFileSync('acceptance/browser-live.json',JSON.stringify({at:new Date().toISOString(),controlled:'22.5s network delay before sending',deadlineMs,timeout,model:result.provider,turn},null,2));
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})
