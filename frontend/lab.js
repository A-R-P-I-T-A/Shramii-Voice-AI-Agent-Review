const byId=id=>document.getElementById(id);
const hints={advance:['Minutes','Manager · Advance 60 minutes from reset to send the first requests. Advance 1,140 from reset for the first cancellation cutoff.'],fail:['Customer ID','Manager · Toggle failures before delivery.'],leave:['Technician ID','Manager or the affected technician · Anu 1, Dev 2, Ria 3.'],support:['Customer ID','Manager · Open a support case.'],claim:['Ticket ID','Mira or Ravi · The owner pauses routine conversation.'],resolve:['Ticket ID','Only the current owner can resolve a ticket.'],ack:['Alert ticket ID','Asha responds first. Joy takes over after five minutes.'],approve:['Customer ID','Manager · Cancel an unresolved visit with a written reason.'],retain:['Customer ID','Manager · Leave the visit unresolved and record why.']};
function hint(){
 const [target,description]=hints[byId('staffForm').elements.action.value];
 byId('hint').textContent=description;byId('target').textContent=target;
}
function render(data){
 const hour=Math.floor(data.minute%1440/60), min=data.minute%60;
 byId('clock').textContent=['Today','Tomorrow','Day 3'][Math.floor(data.minute/1440)]+' · '+String(hour).padStart(2,'0')+':'+String(min).padStart(2,'0')+' IST';
 byId('outcome').textContent=data.result||'Ready for simulated requests';
 for(const id of ['visits','staff','offers','queue','tickets','alerts','delivery','audit']){
   const rows=data[id], root=byId(id);
   root.replaceChildren();
   if(!rows.length){root.textContent='No '+id+' yet.';continue}
   const table=document.createElement('table');root.append(table);
   const head=table.insertRow();
   for(const key of Object.keys(rows[0])){const th=document.createElement('th');th.textContent=key;head.append(th)}
   for(const record of rows){
     const tr=table.insertRow();
     if(['failed','unresolved'].includes(record.status)||record.priority==='urgent')tr.className='hot';
     if(['held','open'].includes(record.status))tr.className='hold';
     if(record.status==='confirmed')tr.className='good';
     for(const value of Object.values(record))tr.insertCell().textContent=value??'—';
   }
 }
 byId('history').textContent=JSON.stringify(data.history,null,2);
}
async function request(payload){
 const buttons=document.querySelectorAll('button');buttons.forEach(b=>b.disabled=true);
 try{
   const res=await fetch('/operations',payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
   const data=await res.json(); if(!res.ok)throw Error(data.error||'Unable to complete request');
   render(data);
 }catch(e){byId('outcome').textContent=e.message}
 finally{buttons.forEach(b=>b.disabled=false)}
}
byId('staffForm').elements.action.onchange=hint;
byId('incoming').onsubmit=e=>{e.preventDefault();const r=Object.fromEntries(new FormData(e.target));request({...r,action:'incoming',intent:+r.intent,hour:+r.hour,reject:!!r.reject,approved:!!r.approved});e.target.elements.approved.checked=false;e.target.elements.reject.checked=false};
byId('staffForm').onsubmit=e=>{e.preventDefault();const r=Object.fromEntries(new FormData(e.target));request({...r,target:+r.target})};
byId('reset').onclick=()=>{if(confirm('Replace only the operations fixture?'))request({action:'reset'})};
hint();request();
