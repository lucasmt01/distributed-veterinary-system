'use strict';
const {chromium,expect}=require('playwright/test');
const fs=require('fs'),path=require('path');
const base=process.env.WEB_URL||'http://localhost:5002';
if(new URL(base).port!=='5002' && process.env.ALLOW_AUDIT_UI!=='true')throw new Error('Use a instalação isolada :5002 ou autorize explicitamente ALLOW_AUDIT_UI');
const output=path.resolve(process.env.RESULTS_DIR||path.join(__dirname,'../test-results/auditoria'));
const evidence=path.resolve(process.env.EVIDENCE_DIR||path.join(__dirname,'../docs/evidencias'));
for(const dir of [output,evidence])fs.mkdirSync(dir,{recursive:true});
const checks=[],errors=[];
const password=process.env.DEMO_PASSWORD||'DemoVet123!';
function record(test){checks.push({test,status:'passed'});console.log('PASS',test);}
async function api(route,method='GET',data,token){const r=await fetch(base+route,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:data===undefined?undefined:JSON.stringify(data)});const body=await r.json();if(!r.ok)throw new Error(`${method} ${route}: ${r.status} ${JSON.stringify(body)}`);return body;}
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
 const page=await browser.newPage({viewport:{width:1366,height:920}});page.on('pageerror',e=>errors.push(e.message));
 const suffix=Date.now(),email=`auditoria.ui.${suffix}@example.test`;
 const shot=async (name,fullPage=true)=>page.screenshot({path:path.join(evidence,name+'.png'),fullPage});
 async function login(email){await page.goto(base);await page.locator('#authForm [name=email]').fill(email);await page.locator('#authForm [name=password]').fill(password);await page.locator('#authSubmit').click();await expect(page.locator('#feedback')).toContainText('Bem-vindo à Clínica Viva.');}
 try{
  await page.goto(base);await shot('01-login');
  await page.locator('#registerTab').click();await page.locator('#authForm [name=name]').fill('Clara, Andrade');
  await page.locator('#authForm [name=email]').fill(email);await page.locator('#authForm [name=password]').fill(password);
  await page.locator('#authSubmit').click();await expect(page.locator('#feedback')).toContainText('Bem-vindo');
  await expect(page.locator('#welcome')).toHaveText('Olá, Clara.');await expect(page.locator('#animalCount')).toHaveText('0');
  record('Cadastro real e saudação sem pontuação duplicada');
  for(const [name,species] of [['Lua','Gato'],['Biscoito','Coelho']]){
   await page.getByRole('button',{name:'Animais',exact:true}).click();await page.locator('#newAnimal').click();
   await page.locator('#animalForm [name=name]').fill(name);await page.locator('#animalForm [name=species]').selectOption(species);
   if(name==='Lua')await shot('02-cadastro-animal');
   await page.locator('#animalForm').getByRole('button',{name:'Salvar animal',exact:true}).click();await expect(page.locator('#animalCards .card').filter({hasText:name})).toBeVisible();
  }
  await expect(page.locator('#animalCards .card')).toHaveCount(2);await shot('03-animais');record('Dois animais de espécies diferentes pela interface');
  const pet=page.locator('#animalCards .card').filter({hasText:'Lua'});
  await pet.getByRole('button',{name:'Editar informações'}).click();
  const markup='<img src=x onerror="window.auditXss=true">';
  await page.locator('#animalForm [name=breed]').fill(markup);await page.locator('#animalForm').getByRole('button',{name:'Salvar animal',exact:true}).click();
  await expect(pet).toContainText(markup);await expect(pet.locator('img')).toHaveCount(0);expect(await page.evaluate(()=>window.auditXss)).toBeUndefined();
  await pet.getByRole('button',{name:'Editar informações'}).click();await page.locator('#animalForm [name=breed]').fill('SRD');await page.locator('#animalForm').getByRole('button',{name:'Salvar animal',exact:true}).click();
  record('Edição de animal e conteúdo HTML tratado como texto, sem executar XSS');
  await page.getByRole('button',{name:'Visão geral',exact:true}).click();await expect(page.locator('#animalCount')).toHaveText('2');
  await expect(page.locator('#animalLabel')).toHaveText('Meus animais');await shot('04-dashboard-tutor');record('Dashboard do tutor com quantidade própria');
  await page.reload();await expect(page.locator('#welcome')).toHaveText('Olá, Clara.');await expect(page.locator('#animalCount')).toHaveText('2');record('Sessão restaurada após recarregar');
  await page.getByRole('button',{name:'Consultas',exact:true}).click();await page.locator('#bookingAnimal').selectOption({label:'Lua • Gato'});
  await expect(page.locator('#bookingVet option')).not.toHaveCount(1);await expect(page.locator('#bookingService option')).toHaveCount(6);
  const vets=await page.locator('#bookingVet option').evaluateAll(nodes=>nodes.filter(n=>n.value).map(n=>n.value));
  await page.locator('#bookingVet').selectOption(vets[0]);await page.locator('#bookingService').selectOption('Vacinação');
  await expect(page.locator('#bookingSlot option')).not.toHaveCount(1);
  const slots=await page.locator('#bookingSlot option').evaluateAll(nodes=>nodes.filter(n=>n.value).map(n=>n.value));
  await page.locator('#bookingSlot').selectOption(slots[0]);await shot('05-agendamento');
  await page.locator('#bookingForm').getByRole('button',{name:'Confirmar agendamento'}).click();
  const card=page.locator('#appointmentCards .card').filter({hasText:'Lua'});await expect(card).toBeVisible();
  for(let i=0;i<15 && !(await card.getByRole('button',{name:'Simular pagamento'}).count());i++){await page.locator('#refresh').click();await page.waitForTimeout(1000);}
  await card.getByRole('button',{name:'Ver pagamento'}).click();await expect(page.locator('#feedback')).toContainText('R$');await shot('06-pagamento');
  await card.getByRole('button',{name:'Simular pagamento'}).click();await expect(card).toContainText('Confirmada');record('Catálogo, vaga, agendamento, detalhes e pagamento real simulado');
  await page.locator('#logout').click();await expect(page.locator('#authView')).toBeVisible();
  expect(await page.evaluate(()=>sessionStorage.getItem('vetToken'))).toBeNull();record('Logout remove a sessão do navegador');
  const admin=await api('/users/authenticate','POST',{email:'admin@example.test',password});
  const animalTotal=(await api('/animals','GET',undefined,admin.token)).animals.length;
  const appointments=await api('/api/agendamentos','GET',undefined,admin.token);
  const activeTotal=appointments.filter(c=>!['CANCELADA','CONCLUIDA'].includes(c.status)).length;
  await login('admin@example.test');await expect(page.locator('#animalCount')).toHaveText(String(animalTotal));await expect(page.locator('#appointmentCount')).toHaveText(String(activeTotal));
  await expect(page.locator('#animalLabel')).toHaveText('Total de animais');await expect(page.locator('#upcoming')).toContainText('Lua');
  await expect(page.locator('#upcoming')).not.toContainText(/Animal #/);await expect(page.locator('#adminCreate')).toBeHidden();
  await shot('07-dashboard-administrativo');record('Administrador: totais globais e nomes de animais de outros tutores');
  await page.getByRole('button',{name:'Animais',exact:true}).click();const scope=await page.locator('#scopeTutor').inputValue();
  const otherScope=await page.locator('#scopeTutor option').evaluateAll(nodes=>nodes.filter(n=>n.value).map(n=>n.value));
  await page.locator('#scopeTutor').selectOption(otherScope.find(id=>id!==scope));
  await page.getByRole('button',{name:'Visão geral',exact:true}).click();await expect(page.locator('#animalCount')).toHaveText(String(animalTotal));
  await expect(page.locator('#upcoming')).toContainText('Lua');record('Trocar tutor da listagem preserva totais globais e nomes nas consultas');
  await page.getByRole('button',{name:'Equipe e tutores',exact:true}).click();await expect(page.locator('#adminCreate')).toBeVisible();
  await page.locator('#userForm [name=name]').fill('Dra. Elisa Ramos');
  await page.locator('#userForm [name=email]').fill(`veterinaria.ui.${suffix}@example.test`);
  await page.locator('#userForm [name=password]').fill(password);await page.locator('#userForm [name=role]').selectOption('DOCTOR');
  await page.locator('#userForm').getByRole('button',{name:'Cadastrar',exact:true}).click();
  await expect(page.locator('#feedback')).toContainText('Cadastro criado');
  const createdVet=(await api('/users','GET',undefined,admin.token)).users.find(u=>u.email===`veterinaria.ui.${suffix}@example.test`);
  await page.locator('#slotVet').selectOption(String(createdVet.id));await page.locator('#slotService').selectOption('Vacinação');
  const when=new Date(Date.now()+3*86400000);const local=`${when.getFullYear()}-${String(when.getMonth()+1).padStart(2,'0')}-${String(when.getDate()).padStart(2,'0')}T17:00`;
  await page.locator('#slotForm [name=dataHora]').fill(local);await page.locator('#slotForm').getByRole('button',{name:'Publicar horário'}).click();
  await expect(page.locator('#feedback')).toContainText('Horário publicado');
  record('Cadastro de veterinária e publicação de vaga pelo administrador no navegador');
  await shot('08-equipe-horarios',false);await page.locator('#logout').click();
  await login('recepcao@example.test');await expect(page.locator('#careTitle')).toHaveText('Recepção organizada.');
  await expect(page.locator('#animalCount')).toHaveText(String(animalTotal));await shot('09-dashboard-recepcao');
  await page.getByRole('button',{name:'Equipe e tutores',exact:true}).click();await expect(page.locator('#adminCreate')).toBeHidden();await expect(page.locator('#slotForm')).toBeVisible();record('Recepção: indicadores reais e ações compatíveis com o perfil');
  await page.locator('#logout').click();await login('helena@example.test');await expect(page.locator('#profile')).toBeVisible();await expect(page.locator('#teamNav')).toBeHidden();record('Veterinário acessa o próprio perfil sem receber privilégios administrativos');
  await page.locator('#logout').click();await login(email);await expect(page.locator('#teamNav')).toBeHidden();
  await page.getByRole('button',{name:'Meu perfil',exact:true}).click();await page.locator('#profileForm [name=name]').fill('Clara, Silva');
  await page.locator('#profileForm').getByRole('button',{name:'Salvar alterações'}).click();await expect(page.locator('#feedback')).toContainText('Dados atualizados');
  await page.getByRole('button',{name:'Visão geral',exact:true}).click();await expect(page.locator('#welcome')).toHaveText('Olá, Clara.');record('Perfil editado mantém saudação correta e restrições de tutor');
  await page.getByRole('button',{name:'Consultas',exact:true}).click();page.once('dialog',d=>d.accept());await card.getByRole('button',{name:'Cancelar consulta'}).click();
  await expect(card).toContainText('Cancelada');
  for(let i=0;i<15 && !(await card.innerText()).includes('Estornado');i++){await page.locator('#refresh').click();await page.waitForTimeout(1000);}
  await expect(card).toContainText('Estornado');await page.locator('#statusFilter').selectOption('CANCELADA');await expect(card).toBeVisible();await page.setViewportSize({width:390,height:844});await expect(page.locator('#feedback')).toBeHidden({timeout:10000});await shot('10-historico-mobile');record('Cancelamento, estorno e histórico pela interface');
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'Visão geral',exact:true}).click();
  await expect(page.locator('#feedback')).toBeHidden({timeout:10000});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await shot('11-dashboard-mobile');record('Navegação mobile sem rolagem horizontal');
  expect(errors).toEqual([]);record('Nenhuma exceção JavaScript nos quatro perfis');
 }catch(e){checks.push({test:'Auditoria UI',status:'failed',detail:e.stack});await page.screenshot({path:path.join(output,'audit-ui-failure.png'),fullPage:true});throw e;}
 finally{fs.writeFileSync(path.join(output,'audit-ui.json'),JSON.stringify({base,checks,passed:checks.filter(c=>c.status==='passed').length,failed:checks.filter(c=>c.status==='failed').length,errors},null,2));await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
