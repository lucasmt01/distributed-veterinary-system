// Reprodução independente, somente leitura: dados fictícios existentes.
const {chromium}=require('playwright');
const fs=require('fs');
(async()=>{
 const browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
 const page=await browser.newPage({viewport:{width:1366,height:920}});
 const observations=[];
 for(const email of ['tutor@example.test','admin@example.test']) {
  await page.goto('http://localhost:5000');
  await page.locator('#authForm [name=email]').fill(email);
  await page.locator('#authForm [name=password]').fill(process.env.DEMO_PASSWORD||'DemoVet123!');
  await page.locator('#authSubmit').click();
  await page.locator('#feedback').filter({hasText:'Bem-vindo'}).waitFor();
  observations.push({email,welcome:await page.locator('#welcome').innerText(),animals:await page.locator('#animalCount').innerText(),appointments:await page.locator('#appointmentCount').innerText(),fallbacks:await page.locator('#appView').innerText().then(s=>s.match(/Animal #\d+/g)||[])});
  await page.locator('#logout').click();
 }
 const auth=await fetch('http://localhost:5000/users/authenticate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'admin@example.test',password:process.env.DEMO_PASSWORD||'DemoVet123!'})}).then(r=>r.json());
 for(const [url,body] of [['http://localhost:5000/animals/1',[]],['http://localhost:8080/api/agendamentos/horarios',[]]]){
  const r=await fetch(url,{method:url.includes('/animals/')?'PUT':'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+auth.token},body:JSON.stringify(body)});
  observations.push({url,payload:body,status:r.status,contentType:r.headers.get('content-type')});
 }
 fs.mkdirSync('test-results/auditoria',{recursive:true});fs.writeFileSync('test-results/auditoria/baseline.json',JSON.stringify(observations,null,2));console.log(JSON.stringify(observations,null,2));await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1});
