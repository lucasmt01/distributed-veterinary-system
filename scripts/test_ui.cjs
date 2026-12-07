/* Playwright real. npm ci e npx playwright install chromium na pasta scripts. */
const { chromium, expect } = require('playwright/test');
const fs = require('fs');
const path = require('path');
const output = path.resolve(process.env.RESULTS_DIR || path.join(__dirname, '../test-results'));
fs.mkdirSync(output,{recursive:true});
const checks=[];
function record(name) {checks.push({test:name,status:'passed'});console.log('PASS',name);}
(async()=>{
  const base=process.env.WEB_URL||'http://localhost:5000';
  const email='ui.flow.'+Date.now()+'@example.test';
  const password=process.env.DEMO_PASSWORD||'DemoVet123!';
  const fixture=await fetch(base+'/users',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:'Tutor de teste UI isolado',email,password,role:'PATIENT'})});
  if(fixture.status!==201) throw new Error('Não foi possível preparar o tutor isolado da interface');
  const browser=await chromium.launch({...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{}),headless:true});
  const context=await browser.newContext({viewport:{width:1366,height:920}});
  const page=await context.newPage();
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  try {
    await page.goto(base);
    await expect(page.getByRole('heading',{name:'Mais cuidado. Mais vida para quem você ama.'})).toBeVisible();
    await page.screenshot({path:path.join(output,'login-desktop.png'),fullPage:true});record('Tela de login desktop');
    await page.locator('#authForm').getByLabel('E-mail',{exact:true}).fill(email);
    await page.locator('#authForm').getByLabel('Senha',{exact:true}).fill('SenhaIncorreta');
    await page.getByRole('button',{name:'Entrar na minha conta'}).click();
    await expect(page.locator('#feedback')).toContainText('Credenciais inválidas');record('Feedback de login inválido');
    await page.locator('#authForm').getByLabel('Senha',{exact:true}).fill(password);
    await page.getByRole('button',{name:'Entrar na minha conta'}).click();
    await expect(page.locator('#appView')).toBeVisible();
    await expect(page.locator('#feedback')).toContainText('Bem-vindo à Clínica Viva.');record('Login pela interface');
    await page.getByRole('button',{name:'Animais',exact:true}).click();
    const name='Nuvem UI '+Date.now();
    await page.getByRole('button',{name:'Cadastrar animal'}).click();
    await page.locator('#animalForm [name=name]').fill(name);
    await page.locator('#animalForm [name=species]').selectOption('Gato');
    await page.locator('#animalForm [name=weight]').fill('4.25');
    await page.getByRole('button',{name:'Salvar animal',exact:true}).click();
    const animalCard=page.locator('#animalCards .card').filter({hasText:name});
    await expect(animalCard).toBeVisible();record('Cadastro de animal pela interface');
    await animalCard.getByRole('button',{name:'Editar informações'}).click();
    await page.locator('#animalForm [name=breed]').fill('SRD UI');
    await page.getByRole('button',{name:'Salvar animal',exact:true}).click();
    await expect(animalCard).toContainText('SRD UI');record('Edição de animal pela interface');
    await page.getByRole('button',{name:'Consultas',exact:true}).click();
    await page.locator('#bookingAnimal').selectOption({label:name+' • Gato'});
    const vets=await page.locator('#bookingVet option').evaluateAll(nodes=>nodes.filter(n=>n.value).map(n=>n.value));
    await page.locator('#bookingVet').selectOption(vets[0]);
    await page.locator('#bookingService').selectOption('Vacinação');
    await expect(page.locator('#bookingSlot option')).not.toHaveCount(1);
    const slots=await page.locator('#bookingSlot option').evaluateAll(nodes=>nodes.filter(n=>n.value).map(n=>n.value));
    await page.locator('#bookingSlot').selectOption(slots[0]);
    await page.getByRole('button',{name:'Confirmar agendamento'}).click();
    const card=page.locator('#appointmentCards .card').filter({hasText:name});
    await expect(card).toBeVisible();record('Agendamento pela interface Python/TCP/gRPC');
    for(let i=0;i<12 && !(await card.getByRole('button',{name:'Simular pagamento'}).count());i++) {
      await page.getByRole('button',{name:'Atualizar'}).click();await page.waitForTimeout(1000);
    }
    await card.getByRole('button',{name:'Simular pagamento'}).click();
    await expect(card).toContainText('Confirmada',{timeout:20000});record('Pagamento simulado pela interface');
    await page.screenshot({path:path.join(output,'consultas-desktop.png'),fullPage:true});
    page.once('dialog',dialog=>dialog.accept());
    await card.getByRole('button',{name:'Cancelar consulta'}).click();
    await expect(card).toContainText('Cancelada');record('Cancelamento pela interface');
    await page.setViewportSize({width:390,height:844});
    await page.getByRole('button',{name:'Animais',exact:true}).click();
    await expect(animalCard).toBeVisible();
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth);
    expect(overflow).toBe(false);
    await expect(page.locator('#feedback')).toBeHidden({timeout:10000});
    await page.screenshot({path:path.join(output,'animais-mobile.png'),fullPage:true});record('Layout mobile sem rolagem horizontal');
    await page.getByRole('button',{name:'Sair',exact:true}).click();
    await page.getByRole('button',{name:'Criar conta',exact:true}).click();
    const newName='Tutor UI '+Date.now();
    await page.locator('#authForm [name=name]').fill(newName);
    await page.locator('#authForm [name=email]').fill('ui.'+Date.now()+'@example.test');
    await page.locator('#authForm [name=password]').fill('TesteVet123!');
    await page.getByRole('button',{name:'Criar minha conta'}).click();
    await expect(page.locator('#accountName')).toHaveText(newName);record('Cadastro de tutor pela interface');
    expect(errors).toEqual([]);record('Sem exceções JavaScript no navegador');
  } catch(error) {checks.push({test:'Fluxo UI',status:'failed',detail:error.stack});await page.screenshot({path:path.join(output,'ui-failure.png'),fullPage:true});throw error;}
  finally {fs.writeFileSync(path.join(output,'ui.json'),JSON.stringify({checks,passed:checks.filter(c=>c.status==='passed').length,failed:checks.filter(c=>c.status==='failed').length},null,2));await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
