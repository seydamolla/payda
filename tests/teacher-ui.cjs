// Isolated browser profiles only. Exercise local UI state, never send lesson or answer data.
const {chromium,webkit,devices}=require("playwright");
const assert=require("node:assert/strict");
const path=require("node:path");
const base=process.env.PAYDA_BASE_URL||'http://127.0.0.1:8231/';
async function run(engine){
 const b=await engine.launch(engine===chromium?{channel:'chrome'}:{});
 try{
 const p=await b.newPage({...devices[engine===chromium?'Pixel 7':'iPhone 13'],serviceWorkers:'block'});
 const errors=[];
 p.on('pageerror',err=>errors.push(err.message));
 await p.route("**/api/**",r=>{
  if(r.request().method()==='GET')return r.continue();
  errors.push("Unexpected API write");
  return r.abort();
 });
 p.setDefaultTimeout(7000);
 const shot=async name=>{if(process.env.SHOTS&&engine===chromium)await p.screenshot({path:path.join(process.env.SHOTS,name+'.png'),scale:'css'})};
 const tap=s=>p.locator(s).tap();
 const btn=name=>p.getByRole('button',{name,exact:true});
 const home=new URL('?alan=ogretmen',base).href;
 await p.goto(home);
 await p.locator('.continueWork .sample').waitFor();
 async function check(w,h){
 await p.setViewportSize({width:w,height:h});
 await p.waitForTimeout(310);
 const issues=await p.evaluate(()=>{
 const bad=[];
 if(document.documentElement.scrollWidth>innerWidth+1)bad.push('page overflow');
 for(const el of document.querySelectorAll('.teacherBar .brand,.teacherAccount,.teacherLinks .button,.teacherDock button,.sourceChoices button,.workRow,.workFilter,.lastSettings,.cardGrid .toolDesc,.cardGrid .subjectName,.studioTop select,.continueShelf')){
 const r=el.getBoundingClientRect();
 if(!r.width)continue;
 if(r.x< -1||r.right>innerWidth+1||el.scrollWidth>el.clientWidth+2)bad.push([el.className,el.innerText,r.x,r.right]);
 }
 const dock=document.querySelector('.teacherDock').getBoundingClientRect();
 const last=document.querySelector('.cardGrid [data-tool=folder]')?.getBoundingClientRect();
 if(last&&innerHeight<=510&&dock.width&&last.bottom>dock.y+1)bad.push(['dock overlaps tools',last.bottom,dock.y]);
 return bad;
 });
 if(issues.length)errors.push([w,h,issues]);
 }
 const sizes=[[320,568],[568,320],[375,667],[667,375],[844,390],[932,430],[768,1024],[1024,768],[1366,840],[390,844]];
 for(const [w,h] of sizes){
 await check(w,h);
 if([390,568,844,1366,320].includes(w))await shot("panel"+w)
 }
 await tap('[data-dest=create]');
 await p.waitForTimeout(700);
 await tap('[data-source=file]');
 await p.locator('.drop').waitFor();
 await tap('[data-source=camera]');
 await p.locator('.camera').waitFor();
 await tap('[data-source=text]');
 await p.locator('.sourceText').fill('Yerel taslak örneği');
 await p.locator('.continueShelf .draft').first().waitFor();
 await tap('[data-dest=home]');
 await tap('.studioTools [data-tool=setup]');
 await p.getByLabel('Materyal adı',{exact:true}).fill("Bitkiler ve doğa");
 await p.locator('.mlFooter .primary').click();
 await p.locator('.mlCompare').waitFor();
 await tap('[data-dest=library]');
 await tap('.mlCard .starLesson');
 await tap('[data-dest=home]');
 await p.locator('.workRow').waitFor();
 await p.reload();
 await p.locator('.workRow').waitFor();
 await btn("Favoriler").tap();
 assert.equal(await p.locator('.workRow b').textContent(),'Bitkiler ve doğa');
 assert.equal(await p.locator('.workRow .starLesson').getAttribute("aria-pressed"),"true");
 for(const [w,h] of sizes)await check(w,h);
 await tap('.lastSettings');
 assert.equal(await p.getByLabel('Materyal adı',{exact:true}).inputValue(),"Bitkiler ve doğa");
 await tap('[data-dest=home]');
 await tap('.continueShelf section:not(.continueWork) .draft');
 assert.equal(await p.locator('.sourceText').inputValue(),'Yerel taslak örneği');
 await p.waitForTimeout(850);
 assert(Math.abs((await p.locator('.teacherBar').boundingBox()).y)<1);
 await tap('[data-dest=tools]');
 await btn('3B görünüm').tap();
 const auto=p.locator('.autoOrbit');
 assert.equal(await auto.getAttribute('aria-pressed'),'false');
 await auto.tap();
 await p.reload();
 await btn('3B görünüm').tap();
 assert.equal(await auto.getAttribute('aria-pressed'),'true');
 await auto.tap();
 assert.deepEqual(errors,[]);
 console.log("PASS",engine.name(),"teacher navigation, local drafts, preferences, favorites, last settings and rotation");
 }finally{await b.close()}
}
(async()=>{for(const e of [chromium,webkit])await run(e)})().catch(e=>{console.error(e);process.exitCode=1})
