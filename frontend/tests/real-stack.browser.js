async (page) => {
  // Run against the deployed frontend. No route interception or mocked API.
  const out = "NLCN-predict-credit-risk-assessment-and-debt-repayment/reports/nlcn-browser";
  const api = 'http://127.0.0.1:18010';
  const log = {started_at:new Date().toISOString(), frontend:'http://127.0.0.1:15173', mocked:false, checks:[], requests:[]};
  const check = (ok, name, detail={}) => {log.checks.push({name,pass:!!ok,...detail}); if(!ok) throw Error(name);};
  page.setDefaultTimeout(20000);
  page.on('response', async r => {
    const req=r.request(), url=new URL(r.url());
    if(!url.pathname.startsWith('/api/') || url.pathname.includes('/auth/')) return;
    log.requests.push({at:new Date().toISOString(),method:req.method(),url:r.url(),status:r.status()});
  });
  try {
    await page.goto(log.frontend+'/');
    await page.evaluate(()=>localStorage.clear());
    await page.goto(log.frontend+'/login');
    if(await page.locator('#email').count()) {
      await page.getByRole('button',{name:/Cán bộ tín dụng:/}).click();
      await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
      await page.waitForURL(log.frontend+'/');
    }
    await page.goto(log.frontend+'/customers/new');
    const name='E2E REAL '+Date.now();
    await page.locator('#case-name').fill(name);
    for(const [key,value] of Object.entries({AMT_CREDIT:227520,AMT_ANNUITY:13189.5,DAYS_BIRTH:-12298,DAYS_EMPLOYED:-946})) await page.locator('#'+key).fill(String(value));
    await page.locator('#NAME_CONTRACT_TYPE').selectOption('Cash loans');
    await page.locator('#OCCUPATION_TYPE').selectOption('Laborers');
    await page.locator('#amount-confirmation').check();
    const scored=page.waitForResponse(r=>r.url().endsWith('/score') && r.request().method()==='POST');
    await page.getByRole('button',{name:'Dự đoán và lưu kết quả',exact:true}).click();
    const firstResponse=await scored, first=await firstResponse.json();
    check(firstResponse.status()===201,'TC12 UI create and score with real ML',{prediction:first});
    log.case_id=first.case_id; log.display_name=name;
    await page.waitForURL(log.frontend+'/loans/'+first.case_id);
    await page.getByRole('heading',{name,exact:true}).waitFor();
    await page.screenshot({path:out+'/01-real-prediction.png',fullPage:true});
    await page.goto(log.frontend+'/risk-assessment/'+first.case_id);
    await page.locator('#AMT_CREDIT').fill('300000');
    await page.locator('#amount-confirmation').check();
    const secondPromise=page.waitForResponse(r=>r.url().endsWith('/score') && r.request().method()==='POST');
    await page.getByRole('button',{name:'Dự đoán và lưu kết quả',exact:true}).click();
    const secondResponse=await secondPromise, second=await secondResponse.json();
    check(secondResponse.status()===201 && second.input_revision>first.input_revision,'TC05 second saved snapshot',{prediction:second});
    await page.reload();
    await page.getByLabel('Xem kết quả đã lưu số '+second.id,{exact:true}).waitFor();
    const persisted=await page.evaluate(async ({ id, api })=>{
      const token=localStorage.getItem('access_token');
      const r=await fetch(api+'/api/credit-cases/'+id+'/predictions',{headers:{Authorization:'Bearer '+token}});
      return {status:r.status,history:await r.json()};
    },{id:first.case_id, api});
    check(persisted.status===200 && persisted.history.length===2 && persisted.history[0].id===second.id && persisted.history[1].inputs_snapshot.AMT_CREDIT===227520 && persisted.history[0].inputs_snapshot.AMT_CREDIT===300000,'TC05 TC12 reload and history match both snapshots',{history:persisted.history});
    await page.screenshot({path:out+'/02-real-history.png',fullPage:true});
    const old=await page.evaluate(async ({id,rev,api})=>{
      const r=await fetch(api+'/api/credit-cases/'+id+'/score',{method:'POST',headers:{Authorization:'Bearer '+localStorage.getItem('access_token'),'Content-Type':'application/json'},body:JSON.stringify({expected_revision:rev})});return {status:r.status,body:await r.json()};
    },{id:first.case_id,rev:first.input_revision,api});
    check(old.status===409,'TC04 stale revision returns 409',old);
    await page.goto(log.frontend+'/users');
    await page.waitForURL(log.frontend+'/');
    check(!await page.getByRole('heading',{name:'Quản lý người dùng',exact:true}).count(),'TC08 officer cannot open users UI',{url:page.url()});
    log.responsive=[];
    for(const width of [320,375,768,1024,1440]) {
      await page.setViewportSize({width,height:900});
      await page.goto(log.frontend+'/loans/'+first.case_id);
      await page.getByRole('heading',{name,exact:true}).waitFor();
      const size=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,client:document.documentElement.clientWidth}));
      check(size.scroll<=size.client,'TC11 real API viewport '+width,{width,...size});log.responsive.push({width,...size});
    }
    log.finished_at=new Date().toISOString();
    return {case_id:log.case_id,checks:log.checks.map(({name,pass})=>({name,pass})),out};
  } catch (error) {
    throw new Error(JSON.stringify({ ...log, error: String(error) }));
  }
}
