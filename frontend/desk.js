const $=id=>document.getElementById(id);
const pages={overview:'Overview',assistant:'AI Assistant',appointments:'Appointments',technicians:'Technicians',waiting:'Waiting List',support:'Support Desk',test:'Test Lab',insights:'Developer Insights',settings:'Settings'};
const icons=['▦','◌','▤','♙','◷','◇','✓','⌘','⚙'];
let data, selected=1,busy=false;
function put(parent,tag,text,cls=''){
  const node=document.createElement(tag);
  node.textContent=text;node.className=cls;parent.append(node);return node;
}
function empty(id){const node=$(id);node.replaceChildren();return node}
Object.entries(pages).forEach(([key,title],i)=>{
  const a=put($('nav'),'a','');a.href='#'+key;put(a,'span',icons[i]);put(a,'b',title);
});
function navigate(){
  const key=Object.hasOwn(pages,location.hash.slice(1))?location.hash.slice(1):'overview';
  $('title').textContent=pages[key];
  for(const id in pages)$(id).hidden=id!==key;
  for(const a of $('nav').children)a.classList.toggle('active',a.hash==='#'+key);
  if(key==='assistant')$('chat').scrollTop=$('chat').scrollHeight;
  window.scrollTo(0,0);
}
window.onhashchange=navigate;navigate();
function choose(id){selected=Number(id);$('text').value='';location.hash='assistant';render()}
const time=x=>String(x).padStart(2,'0')+':00';
function row(parent,values,onclick){
  const r=put(parent,onclick?'button':'div','','line');
  if(onclick)r.onclick=onclick;
  for(const v of values)put(r,'span',v);
  return r;
}
function render(){
  const active=data.visits.filter(v=>v.status!=='cancelled');
  const names=new Map(data.visits.map(v=>[v.customer,v.name]));
  $('date').textContent=(data.explicit_date?'MOCK SERVICE DAY   /   ':'VISITS   /   ')+new Date(data.visits[0].day+'T12:00:00').toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long'}).toUpperCase()+'   ·   IST';
  const counters=empty('metrics');
  for(const [label,num] of [['Scheduled',active.length],['Confirmed',active.filter(x=>x.status==='confirmed').length],['Waiting',data.queue.filter(x=>x.status==='waiting').length],['Handoffs',data.tickets.length]]){
    const m=put(counters,'div','');put(m,'span',label);put(m,'b',num);
  }
  const board=empty('schedule'), staff=empty('staff'), appointments=empty('visits'), select=empty('customer');
  for(const v of data.visits){
    put(select,'option',v.name).value=v.customer;
    row(appointments,[time(v.hour),v.name,v.tech,v.status],()=>choose(v.customer));
  }
  select.value=selected;
  for(const tech of new Set(data.visits.map(v=>v.tech))){
    const col=put(board,'div',''), visits=active.filter(v=>v.tech===tech);
    put(col,'h3',tech+'  ·  '+visits.length+' visits');
    row(staff,[tech,visits.length+' / 5 blocks',visits.map(v=>time(v.hour)).join('   ')]);
    for(const hour of [9,11,13,15,17]){
      const v=visits.find(x=>x.hour===hour);
      if(!v){put(col,'div',time(hour)+'    Open','slot open');continue}
      const status=v.opted_out?'Opted out':data.history[v.customer]?.human?'Review':v.status;
      const b=put(col,'button','','visit slot '+status);put(b,'small',time(hour));put(b,'b',v.name);put(b,'em',status);b.onclick=()=>choose(v.customer);
    }
  }
  const queue=empty('queue'), next=empty('next');
  data.queue.forEach((q,i)=>{row(queue,[i+1,q.name,q.appliance,q.area,q.status]);if(q.status==='waiting'&&next.childElementCount<2)row(next,[q.name,q.area])});
  const offers=empty('offers');
  for(const e of data.standby||[])row(offers,[data.queue.find(x=>x.customer===e.customer)?.name||'Standby',time(e.hour),e.event,e.message]);
  if(!offers.childElementCount)put(offers,'p','No offers yet.');
  if(!next.childElementCount)put(next,'p','No customers waiting.');
  for(const id of ['tickets','attention']){
    const box=empty(id);if(!data.tickets.length)put(box,'p','No open handoffs.');
    for(const t of data.tickets.slice(0,id==='tickets'?undefined:2)){
      const b=put(box,'button',names.get(t.customer)+' · '+t.priority+' — '+t.reason,'ticket '+t.priority);
      b.onclick=()=>choose(t.customer);
    }
  }
  const v=data.visits.find(x=>x.customer===selected),s=data.history[selected];
  $('model').textContent=data.model?data.provider+' · Key configured':'Model key needed for open text. Menu controls still work.';
  $('who').textContent=v.name;
  const details=empty('details');
  for(const [label,value] of Object.entries({Technician:v.tech,Time:time(v.hour),Status:v.status,Problem:s?.details?.problem,Landmark:s?.details?.landmark,Preference:s?.details?.slot}))row(details,[label,value??'—']);
  const chat=empty('chat');
  for(const turn of s?.transcript??(v.opted_out?[]:[{agent:data.menu}])){
    if('customer' in turn)put(chat,'div',turn.customer||'No answer','bubble mine');
    put(chat,'div',turn.agent,'bubble');
  }
  chat.scrollTop=chat.scrollHeight;
  const closed=v.opted_out||v.status==='cancelled'||['confirmed','cancelled','unanswered','urgent','handoff','stop'].includes(s?.status);
  $('form').hidden=closed;
  $('change').hidden=!(s?.status==='confirmed'&&!v.opted_out&&v.status==='confirmed');
  $('end').textContent=closed?'Conversation ended. Select another customer to start a different call.':'';
  $('status').textContent=(closed?'Closed':'Active')+' · '+(({missing:'Collecting repair details',approval:'Awaiting explicit approval',retry:'Try again',handoff:'Sent to support'})[s?.status]||s?.status||'Waiting for a reply');
  $('inspectTitle').textContent=v.name+' · Decision record';
  const metrics=s?.metrics;
  $('timing').textContent=metrics?metrics.graph_to_audit_ms+' ms to audit · '+metrics.model_calls+' model calls'+(metrics.tokens?' · '+metrics.tokens.total_tokens+' provider tokens':''):'No measurements for this turn.';
  $('debug').textContent=JSON.stringify({channel:'Simulated text',route:s?.route,action:s?.action,intent:s?.intent,details:s?.details||{},retrieved:s?.evidence||[],customerMessage:s?.reason,decisionReason:s?.decision_reason,metrics,postgres:{visit:v,call_response_id:s?.response_id,tickets:data.tickets.filter(t=>t.customer===selected)},mongo:{collection:'conversations',document:s?.mongo_id},request:s?.request_id},null,2);
}
async function api(path,payload,limit=20000){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),limit);
  try{
    const response=await fetch(path,{signal:controller.signal,...(payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{})});
    const result=await response.json();
    if(!response.ok)throw Error(result.error||'Request rejected');
    return result;
  }finally{clearTimeout(timer)}
}
async function request(path,payload){
  if(busy)return;
  busy=true;$('error').textContent='';$('progress').textContent=path==='/reply'?'Processing your reply…':'Loading appointments…';
  const controls=document.querySelectorAll('#change,#form button,#text,#customer,#refresh,#reset,.visit,.line,.ticket');
  controls.forEach(b=>b.disabled=true);
  try{
    data=await api(path,payload);
    if(path==='/reset')selected=1;
    $('text').value='';render();
  }catch(e){
    $('error').textContent=e.name==='AbortError'?'The request timed out.':e.message;
    if(payload?.id){
      $('progress').textContent='Checking the saved request…';
      try{
        const receipt=await api('/receipt/'+payload.id,null,4000);
        data=await api('/state',null,5000);render();
        $('error').textContent+=' Saved status: '+receipt.status+'. Review the conversation before retrying.';
        if(data.history[payload.customer]?.request_id===payload.id)$('text').value='';
      }catch{$('error').textContent+=' Status unknown. Refresh before retrying.'}
    }
  }finally{
    busy=false;controls.forEach(b=>b.disabled=false);$('progress').textContent='';
    if(location.hash==='#assistant'&&!$('form').hidden)$('text').focus();
  }
}
function send(text){
  request('/reply',{customer:selected,text,id:crypto.randomUUID(),version:(data.history[selected]?.transcript.length||1)-1});
}
$('change').onclick=()=>send('3');
$('customer').onchange=e=>choose(e.target.value);
$('form').onsubmit=e=>{e.preventDefault();send($('text').value)};
document.querySelectorAll('[data-key]').forEach(b=>b.onclick=()=>send(b.dataset.key));
$('reset').onclick=()=>{if(confirm('Replace only this desk’s mock visits and conversations?'))request('/reset',{reset:true})};
$('refresh').onclick=()=>request('/state');
$('compact').checked=localStorage.compact==='true';
$('compact').onchange=()=>{document.body.classList.toggle('compact',$('compact').checked);localStorage.compact=$('compact').checked};
$('compact').onchange();
['Invalid key 7','No answer','Contradiction after confirmation','Ambiguous afternoon','Fully booked block','Burning smell','Unknown repair price','Contact opt-out'].forEach((title,i)=>{
  const card=put($('results'),'article',''),bar=put(card,'div','','bar');
  put(bar,'h2','0'+(i+1)+'  ·  '+title);
  const b=put(bar,'button','Run case'),out=put(card,'div','');
  b.onclick=async()=>{
    const controls=$('results').querySelectorAll('button');controls.forEach(x=>x.disabled=true);b.textContent='Running…';out.textContent='Running graph and checking both databases…';
    try{
      const r=await api('/test',{case:i+1},39000);
      b.textContent=r.passed?'Passed · Run again':'Failed · Retry';out.replaceChildren();put(out,'p',(r.passed?'Passed':'Failed')+' · '+r.actual+' · '+r.at);
      put(out,'p',r.latency_ms+' ms including fixture · '+r.model_calls+' model calls · '+r.responses+' SQL replies · '+r.documents+' MongoDB documents');
      for(const turn of r.turns){
        put(out,'b',turn.route.join(' → '));
        put(out,'p',turn.reason);
      }
      const details=put(out,'details','');put(details,'summary','Inspect JSON, decisions and database changes');
      put(details,'pre',JSON.stringify(r,null,2));
    }catch(e){b.textContent='Retry';out.textContent=e.message}
    finally{controls.forEach(x=>x.disabled=false)}
  };
});
request('/state');

api('/verified').then(links=>{
 for(const box of document.querySelectorAll('.traceRefs')){
  put(box,'p','Verified LangSmith examples · Private workspace · Separate from this turn');
  for(const [status,url] of Object.entries(links)){
    const link=put(box,'a','Open '+status+' run ↗');
    link.href=url;link.target='_blank';link.rel='noopener noreferrer';
  }
  if(!Object.keys(links).length)put(box,'span','Private links unavailable on this installation.');
 }
}).catch(()=>{});


// Animate only actual changes to the displayed data.
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
function alignNav(){
 const nav=$('nav'), link=nav.querySelector('.active');
 if(!link)return;
 for(const [k,v] of Object.entries({x:link.offsetLeft,y:link.offsetTop,w:link.offsetWidth,h:link.offsetHeight}))nav.style.setProperty('--'+k,v+'px');
}
addEventListener('resize',alignNav);addEventListener('hashchange',alignNav);alignNav();
for(const id of ['metrics','chat','schedule','queue','offers']){
 const box=$(id);let previous=[];
 new MutationObserver(()=>{
   const nodes=[...box.querySelectorAll(id==='metrics'?'b':':scope > *')];
   const values=nodes.map(node=>node.textContent);
   if(previous.length&&!reduced.matches)nodes.forEach((node,i)=>{
     if(values[i]!==previous[i])node.animate([{opacity:.35,transform:id==='metrics'?'scale(.89)':'translateY(7px)'},{opacity:1,transform:'none'}],{duration:290,easing:'ease-out'});
   });
   previous=values;
 }).observe(box,{childList:true});
}
document.addEventListener('click',event=>{
 const summary=event.target.closest('summary');
 if(!summary||reduced.matches)return;
 event.preventDefault();
 const box=summary.parentElement;
 if(box.getAnimations().length)return;
 const closing=box.open, start=box.offsetHeight;
 box.open=true;box.classList.toggle('closing',closing);box.style.overflow='hidden';
 const end=closing?summary.offsetHeight:box.scrollHeight;
 box.animate([{height:start+'px'},{height:end+'px'}],{duration:325,easing:'ease-in-out'}).onfinish=()=>{
   box.open=!closing;box.style.overflow='';box.classList.remove('closing');
 };
});
