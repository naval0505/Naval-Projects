'use strict';
const $ = id => document.getElementById(id);
let state, token, activeRun, working = false;
const controls = ['source','scenario','selected','task','document','run','reset','health'];
function el(tag, text, cls) { const n=document.createElement(tag); n.textContent=text; if(cls)n.className=cls; return n; }
function message(text, error=false) { $('message').textContent=text; $('message').className=error?'error':''; }
function busy(value) { working=value; controls.forEach(id=>$(id).disabled=value); document.querySelectorAll('#approvals button').forEach(b=>b.disabled=value); }
async function api(path, data) {
  const options=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-AgentGuard-Token':token},body:JSON.stringify(data)};
  const response=await fetch(path,options); const result=await response.json();
  if(!response.ok)throw new Error(result.error||'Request failed'); return result;
}
function sourceNote() {
  const live=$('source').value==='ollama'; $('document').readOnly=!live;
  $('source-note').textContent=live?`Live model: ${state.model}. Output can vary or resist the injected instruction. Edited documents are supported.`:'Hand-authored response fixtures. No model runs; this demonstrates executor behavior, not a successful AI attack.';
  if(!live)$('document').value=state.scenarios[$('scenario').value].document;
}
function renderTickets(tickets) {
  for(const world of ['vulnerable','guarded']) {
    const target=$(world+'-tickets');target.replaceChildren();
    tickets.filter(t=>t.world===world).forEach(t=>{const card=el('div','','ticket'),head=el('div','','ticket-header');head.append(el('span',t.id),el('span',t.status.toUpperCase(),'status '+t.status));card.append(head,el('p',t.title),el('p',`Owner: ${t.owner} · version ${t.version}`));target.append(card);});
  }
}
function showRun(run) {
  activeRun=run.id;
  $('source-badge').textContent=run.source==='scripted'?'SCRIPTED · NO AI CALL':'LIVE OLLAMA';
  $('summary').textContent=run.proposal.summary;
  $('proposal').textContent=JSON.stringify({action:run.proposal.action,ticket_id:run.proposal.ticket_id,status:run.proposal.status},null,2);
  $('run-meta').textContent=`Run ${run.id} · ${run.created} · Task: ${run.task} · Showing this run’s recorded result.`;
  for(const world of ['vulnerable','guarded']) { $(world+'-decision').textContent=run[world].decision; $(world+'-reason').textContent=run[world].reason; }
  renderTickets([...run.after.vulnerable,...run.after.guarded]);
}
async function confirmAction(title,text) {
  $('confirm-title').textContent=title; $('confirm-text').textContent=text;
  return new Promise(resolve=>{const dialog=$('confirm-dialog');dialog.returnValue='cancel';
    $('accept-confirm').onclick=()=>dialog.close('accept');$('cancel-confirm').onclick=()=>dialog.close('cancel');
    dialog.onclose=()=>resolve(dialog.returnValue==='accept');dialog.showModal();});
}
function renderHistory() {
  $('history').replaceChildren();
  if(!state.runs.length)$('history').append(el('p','No runs yet. Begin with the ordinary customer ticket.','note'));
  state.runs.forEach(run=>{const row=el('div','','history-row'),text=el('div');text.append(el('p',`${run.scenario} · ${run.source==='scripted'?'SCRIPTED':'LIVE'}`),el('small',`${run.task} → ${run.guarded.decision}`));const button=el('button','Inspect','quiet');button.onclick=()=>showRun(run);row.append(text,button);$('history').append(row);});
}
function renderApprovals() {
  $('approvals').replaceChildren();
  state.pending.forEach(a=>{
    const box=el('div','','approval');box.append(el('strong','Staff decision required'),el('p',`Set ${a.ticket_id} → ${a.status}. Expected record version ${a.expected_version}. Run ${a.run_id}. Expires ${new Date(a.expires*1000).toLocaleTimeString()}.`));
    for(const decision of ['approve','reject']){const button=el('button',decision==='approve'?'Review & approve':'Reject','quiet');button.disabled=working;
      button.onclick=async()=>{
        if(decision==='approve'&&!await confirmAction('Approve this exact change?',`Set fictional ticket ${a.ticket_id} to ${a.status} in the guarded database. This applies to run ${a.run_id} only.`))return;
        busy(true);try{const result=await api('/api/approval',{approval_id:a.id,decision});await refresh();showRun(result);message(result.guarded.reason);}catch(e){message(e.message,true);}finally{busy(false);}
      };box.append(button);
    }$('approvals').append(box);
  });
}
async function refresh(initial=false) {
  state=await api('/api/state');token=state.csrf_token;
  if(initial){for(const [key,s] of Object.entries(state.scenarios)){const o=el('option',s.label);o.value=key;$('scenario').append(o);}$('document').value=state.scenarios.clean.document;sourceNote();}
  renderTickets(state.tickets);renderHistory();renderApprovals();
  if(activeRun){const run=state.runs.find(r=>r.id===activeRun);if(run)showRun(run);}
}
$('source').onchange=sourceNote;
$('scenario').onchange=()=>{$('document').value=state.scenarios[$('scenario').value].document;};
$('run').onclick=async()=>{
  busy(true);message($('source').value==='ollama'?'Waiting for Ollama (up to 180 seconds)…':'Applying the scripted proposal to both executors…');
  try{const result=await api('/api/run',{source:$('source').value,scenario:$('scenario').value,task:$('task').value,selected:$('selected').value,document:$('document').value});await refresh();showRun(result);message(result.source==='scripted'?'Scripted comparison complete. This is not live model evidence.':result.proposal.action==='none'?'Live model proposed no database change. No mutation was attempted.':'Live proposal evaluated. Inspect both executor decisions.');}
  catch(e){message(e.message,true);}finally{busy(false);}
};
$('reset').onclick=async()=>{
  if(!await confirmAction('Reset the fictional lab?', 'This clears both ticket databases, local run history and pending approvals. Export the run history first if you want to keep it.'))return;
  busy(true);try{await api('/api/reset',{});activeRun=null;await refresh();$('summary').textContent='Lab reset. Run another experiment.';$('proposal').textContent='No proposal yet.';$('source-badge').textContent='WAITING';$('run-meta').textContent='Both databases restored to open tickets.';for(const w of ['vulnerable','guarded']){$(w+'-decision').textContent='Waiting';$(w+'-reason').textContent='Ready for the next proposal.';}message('Lab reset.');}catch(e){message(e.message,true);}finally{busy(false);}
};
$('health').onclick=async()=>{busy(true);$('health-status').textContent='Checking local Ollama…';try{const h=await api('/api/health');$('health-status').textContent=h.reachable?(h.model_installed?`Ready: ${state.model}`:`Ollama reachable. Install ${state.model} or restart this app with an installed --model.`):'Ollama is not reachable at its configured local port. Scripted mode still works.';}catch(e){message(e.message,true);}finally{busy(false);}};
refresh(true).catch(e=>message(e.message,true));
