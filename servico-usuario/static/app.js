'use strict';
const $ = id => document.getElementById(id);
const state = { token: sessionStorage.getItem('vetToken'), user: null, animals: [], allAnimals: [], appointments: [], users: [], vets: [], services: [], register: false };
const staff = () => ['administrador','recepcionista'].includes(state.user?.role);
const statuses = { PENDENTE_VALIDACAO:'Aguardando pagamento', AGENDADA:'Confirmada', CANCELADA:'Cancelada', CONCLUIDA:'Concluída' };
const paymentStatuses = { pending:'Pendente', paid:'Pago (simulado)', cancelled:'Cancelado', refunded:'Estornado (simulado)' };
let feedbackTimer, refreshTimer;
function scheduleRefresh() {clearTimeout(refreshTimer);const token=state.token;refreshTimer=setTimeout(()=>{if(state.token===token&&state.user)refresh().catch(e=>notify(e.message,true));},4500);}
function notify(message, error=false) { $('feedback').textContent=message; $('feedback').className=error?'error':''; $('feedback').hidden=false; clearTimeout(feedbackTimer); feedbackTimer=setTimeout(()=>$('feedback').hidden=true,7000); }
async function api(path, method='GET', data) {
  const requestToken=state.token;
  // Correlation-id: o mesmo id aparece nos logs de todos os serviços por onde a requisição passar
  const requestId=(crypto.randomUUID?crypto.randomUUID():String(Date.now())+Math.random()).replace(/-/g,'').slice(0,16);
  const response=await fetch(path,{method,headers:{'Content-Type':'application/json','X-Request-ID':requestId,...(state.token?{Authorization:`Bearer ${state.token}`}:{})},body:data===undefined?undefined:JSON.stringify(data)});
  const result=await response.json().catch(()=>({message:'Não foi possível processar a resposta'}));
  console.debug(`[rid=${requestId}] ${method} ${path} -> ${response.status}`);
  if(requestToken!==state.token)throw new Error('A sessão foi alterada. Atualize a tela.');
  if(!response.ok) { if(response.status===401 && state.user) logout(); throw new Error(`${result.message||'Não foi possível concluir a operação'} (id: ${requestId})`); }
  return result;
}
async function busy(form, action) { const buttons=[...form.querySelectorAll('button')];buttons.forEach(b=>b.disabled=true);try {await action();} catch(e){notify(e.message,true);} finally {buttons.forEach(b=>b.disabled=false);} }
function element(tag,text,cls) {const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;}
function action(text,fn,cls='quiet') {const b=element('button',text,cls);b.type='button';b.onclick=()=>Promise.resolve(fn()).catch(e=>notify(e.message,true));return b;}
function options(select,items,label,value,placeholder) {select.replaceChildren();if(placeholder)select.add(new Option(placeholder,''));items.forEach(item=>select.add(new Option(label(item),String(value(item)))));}
function date(value) {return new Date(value).toLocaleString('pt-BR',{dateStyle:'short',timeStyle:'short'});}
function money(value) {return Number(value).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});}
function empty(parent,text) {parent.append(element('div',text,'empty'));}
function show(view) {document.querySelectorAll('.view').forEach(e=>e.hidden=e.id!==view);document.querySelectorAll('nav button').forEach(e=>e.classList.toggle('selected',e.dataset.view===view));}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>show(b.dataset.view));
$('goBook').onclick=()=>show('appointments');$('allAppointments').onclick=()=>show('appointments');
function logout() {clearTimeout(refreshTimer);sessionStorage.removeItem('vetToken');state.token=null;state.user=null;for(const key of ['animals','allAnimals','appointments','users','vets','services'])state[key]=[];for(const id of ['animalCards','appointmentCards','upcoming','usersList'])$(id).replaceChildren();for(const id of ['animalCount','appointmentCount'])$(id).textContent='0';$('authForm').reset();$('appView').hidden=true;$('authView').hidden=false;$('account').hidden=true;$('academic').hidden=false;}
$('logout').onclick=logout;
function authMode(register) {state.register=register;$('nameLabel').hidden=!register;$('phoneLabel').hidden=!register;$('authForm').elements.name.required=register;$('loginTab').classList.toggle('selected',!register);$('registerTab').classList.toggle('selected',register);$('authTitle').textContent=register?'Uma nova história de cuidado.':'Bom ter você por aqui.';$('authSubmit').textContent=register?'Criar minha conta →':'Entrar na minha conta →';$('authForm').elements.password.autocomplete=register?'new-password':'current-password';}
$('loginTab').onclick=()=>authMode(false);$('registerTab').onclick=()=>authMode(true);
$('authForm').onsubmit=e=>{e.preventDefault();busy(e.target,async()=>{const data=Object.fromEntries(new FormData(e.target));if(state.register)await api('/users','POST',{...data,role:'PATIENT'});const result=await api('/users/authenticate','POST',data);state.token=result.token;sessionStorage.setItem('vetToken',state.token);await enter(result.user);notify('Bem-vindo à Clínica Viva.');});};
function greeting() {const first=state.user.name.trim().split(/\s+/)[0].replace(/[^\p{L}\p{M}\p{N}]+$/gu,'');$('welcome').textContent=`Olá, ${first||'bem-vindo'}.`;}
function dashboardText() {
  const team=staff(), reception=state.user.role==='recepcionista';
  const texts={overviewSubtitle:team?(reception?'Organize os atendimentos e acompanhe os tutores da clínica.':'Acompanhe os animais e a agenda de toda a clínica.'):'Uma agenda organizada para uma vida mais saudável.',animalLabel:team?'Total de animais':'Meus animais',animalHint:team?'Todos os tutores cadastrados':'Companhia para todos os dias',appointmentLabel:team?'Consultas em andamento':'Minhas consultas em andamento',appointmentHint:team?'Agenda de toda a clínica':'O próximo cuidado está marcado',careLabel:team?'Acompanhe os atendimentos':'Um lembrete de carinho',careTitle:team?(reception?'Recepção organizada.':'Cuidado em equipe.'):'Prevenir também é cuidar.',careHint:team?'Consulte os horários e acompanhe os pagamentos na área de consultas.':'Mantenha os atendimentos do seu animal em dia.',upcomingTitle:team?'Próximos atendimentos da clínica':'Meus próximos atendimentos'};
  for(const [id,text] of Object.entries(texts))$(id).textContent=text;
}
async function enter(user) {state.user=user;show('overview');$('authView').hidden=true;$('appView').hidden=false;$('account').hidden=false;$('academic').hidden=true;$('accountName').textContent=user.name;greeting();dashboardText();$('teamNav').hidden=!staff();$('adminCreate').hidden=user.role!=='administrador';$('bookingTutorLabel').hidden=!staff();$('scopeLabel').hidden=!staff();for(const key of ['name','email','phone'])$('profileForm').elements[key].value=user[key]||'';document.querySelectorAll('nav button:not(#teamNav)').forEach(b=>b.hidden=user.role==='veterinario'&&b.dataset.view!=='profile');if(user.role==='veterinario'){show('profile');return;}await refresh();}
async function refresh() {
  const catalog=await api('/api/veterinarios');state.vets=catalog.veterinarios;state.services=catalog.servicos;
  const selectedVet=$('bookingVet').value, selectedService=$('bookingService').value;
  options($('bookingVet'),state.vets,v=>`${v.name} • ${v.specialty||'Clínica geral'}`,v=>v.id,'Escolha o veterinário');
  options($('bookingService'),state.services,s=>`${s.nome} • ${money(s.preco)}`,s=>s.nome,'Escolha o serviço');
  options($('slotVet'),state.vets,v=>v.name,v=>v.id,'Escolha o veterinário');
  options($('slotService'),state.services,s=>s.nome,s=>s.nome,'Escolha o serviço');
  $('bookingVet').value=selectedVet;$('bookingService').value=selectedService;
  if(staff()) {state.users=(await api('/users')).users;const tutors=state.users.filter(u=>u.role==='tutor'&&u.active);for(const id of ['scopeTutor','bookingTutor']){const previous=$(id).value;options($(id),tutors,u=>u.name,u=>u.id);if(tutors.some(u=>String(u.id)===previous))$(id).value=previous;}renderUsers();}
  await loadAnimals();await loadBookingAnimals();state.appointments=await api('/api/agendamentos');renderAppointments();await loadSlots();
}
async function loadAnimals() {state.allAnimals=(await api('/animals')).animals;state.animals=staff()?state.allAnimals.filter(a=>String(a.tutor_id)===$('scopeTutor').value):state.allAnimals;renderAnimals();$('animalCount').textContent=state.allAnimals.length;if(state.appointments.length)renderAppointments();}
async function loadBookingAnimals() {const scope=staff()?`?tutor_id=${$('bookingTutor').value}`:'';const animals=(await api('/animals'+scope)).animals;options($('bookingAnimal'),animals,a=>`${a.name} • ${a.species}`,a=>a.id,'Selecione o animal');}
$('scopeTutor').onchange=()=>loadAnimals().catch(e=>notify(e.message,true));$('bookingTutor').onchange=()=>loadBookingAnimals().catch(e=>notify(e.message,true));
function renderAnimals() {const parent=$('animalCards');parent.replaceChildren();state.animals.forEach(a=>{const card=element('article',undefined,'card');card.append(element('span',a.species,'badge'),element('h3',a.name),element('p',a.breed||'Raça não informada'),element('p',[a.sex,a.weight?`${a.weight} kg`:null].filter(Boolean).join(' • ')||'Complete as informações do animal'));card.append(action('Editar informações',()=>openAnimal(a)));parent.append(card);});if(!state.animals.length)empty(parent,staff()?'Este tutor ainda não possui animais cadastrados.':'Sua família ainda não está por aqui. Cadastre o primeiro animal para agendar.');}
function openAnimal(animal={}) {const form=$('animalForm');form.reset();for(const key of ['id','name','species','breed','birth_date','sex','weight'])if(animal[key]!=null)form.elements[key].value=animal[key];form.elements.birth_date.max=new Date().toISOString().slice(0,10);$('animalTitle').textContent=animal.id?'Editar animal':'Cadastrar animal';$('animalDialog').showModal();}
$('newAnimal').onclick=()=>openAnimal();$('closeAnimal').onclick=()=>$('animalDialog').close();
$('animalForm').onsubmit=e=>{e.preventDefault();busy(e.target,async()=>{const data=Object.fromEntries(new FormData(e.target));const id=data.id;delete data.id;if(staff())data.tutor_id=Number($('scopeTutor').value);await api(id?`/animals/${id}`:'/animals',id?'PUT':'POST',data);$('animalDialog').close();await loadAnimals();await loadBookingAnimals();notify('Animal salvo com sucesso.');});};
async function loadSlots() {options($('bookingSlot'),[],()=>'',()=>'', 'Selecione o veterinário e o serviço');const vet=$('bookingVet').value,service=$('bookingService').value;if(!vet||!service)return;const slots=await api(`/api/agendamentos/horarios?veterinarioId=${vet}&servico=${encodeURIComponent(service)}`);options($('bookingSlot'),slots,h=>date(h.dataHora),h=>h.dataHora,slots.length?'Escolha o horário':'Sem horários para este atendimento');}
for(const id of ['bookingVet','bookingService'])$(id).onchange=()=>loadSlots().catch(e=>notify(e.message,true));
$('bookingForm').onsubmit=e=>{e.preventDefault();busy(e.target,async()=>{await api('/api/agendamentos','POST',{tutorId:staff()?Number($('bookingTutor').value):state.user.id,animalId:Number($('bookingAnimal').value),veterinarioId:Number($('bookingVet').value),servico:$('bookingService').value,dataHora:$('bookingSlot').value});notify('Consulta criada. Preparando o pagamento de demonstração.');await refresh();scheduleRefresh();});};
function appointmentCard(c) {
  const card=element('article',undefined,'card');const vet=state.vets.find(v=>v.id===c.veterinarioId);const animal=state.allAnimals.find(a=>a.id===c.animalId);
  card.append(element('span',statuses[c.status]||c.status,`badge ${c.status==='CANCELADA'?'cancelled':c.status==='PENDENTE_VALIDACAO'?'pending':''}`),element('h3',c.servico),element('p',date(c.dataHora)),element('p',`${animal?.name||`Animal #${c.animalId}`} • ${vet?.name||`Veterinário #${c.veterinarioId}`}`),element('p',`Consulta #${c.id} • ${paymentStatuses[c.pagamentoStatus]||(c.pagamentoId?'Pagamento disponível':'Preparando pagamento…')}`));
  const actions=element('div',undefined,'actions');
  if(c.pagamentoId)actions.append(action('Ver pagamento',async()=>{const p=await api(`/payments/${c.pagamentoId}`);notify(`Consulta #${p.agendamento_id}: ${money(p.total)} • ${paymentStatuses[p.status]||p.status}`);}));
  if(c.status==='PENDENTE_VALIDACAO'&&c.pagamentoId)actions.append(action('Simular pagamento',async()=>{const r=await api(`/payments/${c.pagamentoId}`,'POST');notify(r.message||'Pagamento simulado confirmado.');await refresh();if(!r.consulta_confirmada)scheduleRefresh();},'primary'));
  if(!['CANCELADA','CONCLUIDA'].includes(c.status))actions.append(action('Cancelar consulta',async()=>{if(!window.confirm('Cancelar esta consulta e liberar o horário?'))return;await api(`/api/agendamentos/${c.id}`,'DELETE');notify('Consulta cancelada. O pagamento será atualizado.');await refresh();scheduleRefresh();},'quiet danger'));
  card.append(actions);return card;
}
function renderAppointments() {const active=state.appointments.filter(c=>!['CANCELADA','CONCLUIDA'].includes(c.status));$('appointmentCount').textContent=active.length;$('appointmentHint').textContent=staff()?'Agenda de toda a clínica':active.length?'Acompanhe os cuidados agendados':'Sua agenda está pronta para novos cuidados';const upcoming=$('upcoming');upcoming.replaceChildren();active.filter(c=>new Date(c.dataHora)>=new Date()).sort((a,b)=>a.dataHora.localeCompare(b.dataHora)).slice(0,3).forEach(c=>upcoming.append(appointmentCard(c)));if(!upcoming.children.length)empty(upcoming,staff()?'Nenhum próximo atendimento na agenda da clínica.':'Nenhum próximo atendimento. Que tal reservar um horário?');const parent=$('appointmentCards');parent.replaceChildren();const list=state.appointments.filter(c=>!$('statusFilter').value||c.status===$('statusFilter').value);list.sort((a,b)=>b.id-a.id).forEach(c=>parent.append(appointmentCard(c)));if(!list.length)empty(parent,'Nenhuma consulta encontrada.');}
$('statusFilter').onchange=renderAppointments;$('refresh').onclick=()=>busy($('bookingForm'),refresh);
function renderUsers() {const parent=$('usersList');parent.replaceChildren();state.users.forEach(u=>{const card=element('article',undefined,'card');card.append(element('span',u.role,'badge'),element('h3',u.name),element('p',u.email),element('p',u.active?'Conta ativa':'Conta desativada'));if(state.user.role==='administrador'&&u.id!==state.user.id&&u.active)card.append(action('Desativar conta',async()=>{if(window.confirm(`Desativar a conta de ${u.name}?`)){await api(`/users/${u.id}`,'DELETE');await refresh();}},'quiet danger'));parent.append(card);});}
$('userForm').onsubmit=e=>{e.preventDefault();busy(e.target,async()=>{await api('/users','POST',Object.fromEntries(new FormData(e.target)));e.target.reset();await refresh();notify('Cadastro criado. Publique os horários do profissional nesta página.');});};
$('slotForm').onsubmit=e=>{e.preventDefault();busy(e.target,async()=>{await api('/api/agendamentos/horarios','POST',{veterinarioId:Number($('slotVet').value),servico:$('slotService').value,dataHora:e.target.elements.dataHora.value});e.target.reset();await refresh();notify('Horário publicado com sucesso.');});};
$('profileForm').onsubmit=e=>{e.preventDefault();busy(e.target,async()=>{const result=await api(`/users/${state.user.id}`,'PUT',Object.fromEntries(new FormData(e.target)));state.user=result.user;$('accountName').textContent=result.user.name;greeting();notify('Dados atualizados.');});};
if(state.token)api('/users/verify-token','POST',{token:state.token}).then(result=>api(`/users/${result.payload.user_id}`)).then(result=>enter(result.user)).catch(error=>{logout();notify(error.message,true);});
