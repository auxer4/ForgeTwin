"""Optional browser smoke: python tests/browser_smoke.py (requires playwright + Chromium)."""
import os,sys,subprocess,tempfile,time,urllib.request,urllib.error,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    env={**os.environ,'FORGETWIN_DB':str(Path(tmp)/'browser.db')}
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8765'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for i in range(80):
            try:
                urllib.request.urlopen('http://127.0.0.1:8765/api/health',timeout=1);break
            except Exception:time.sleep(.3)
        else: raise RuntimeError('Server did not start')
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=shutil.which('chromium') or None,headless=True,args=['--no-sandbox']); page=browser.new_page(viewport={'width':1440,'height':1000}); errors=[];page.set_default_timeout(8000);page.on('pageerror',lambda e:errors.append(str(e)))
            # In restricted CI, mount the local HTML directly and exercise fetch via a test-only bridge.
            adapter=bool(os.getenv('FORGETWIN_BROWSER_ADAPTER'))
            if adapter:
                def forward(req):
                    target='http://127.0.0.1:8765'+req['path']
                    request=urllib.request.Request(target,data=req.get('body','').encode() if req.get('body') is not None else None,method=req.get('method','GET'),headers={'Content-Type':'application/json'})
                    try: response=urllib.request.urlopen(request,timeout=15)
                    except urllib.error.HTTPError as exc: response=exc
                    with response: return dict(status=response.status,body=response.read().decode())
                page.expose_function('testApi',forward)
                html=(ROOT/'static/index.html').read_text().replace('<link rel="stylesheet" href="/static/style.css">','').replace('<script defer src="/static/app.js"></script>','')
                page.set_content(html); page.add_style_tag(path=ROOT/'static/style.css')
                page.evaluate("""() => {window.fetch=async(path,options={})=>{const r=await window.testApi({path,method:options.method||'GET',body:options.body??null});return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json'}})} }""")
                page.add_script_tag(path=ROOT/'static/app.js')
            else: page.goto('http://127.0.0.1:8765');
            page.get_by_role('heading',name='Plant overview').wait_for(); page.locator('#pause').click(); page.get_by_text('Simulation paused.',exact=True).wait_for();
            screenshot_dir=os.getenv('FORGETWIN_SCREENSHOTS')
            if screenshot_dir:
                Path(screenshot_dir).mkdir(parents=True,exist_ok=True); page.screenshot(path=str(Path(screenshot_dir)/'overview.png'),full_page=True)
            page.locator('[data-go="assets"][data-mid="conveyor"]').click();page.get_by_role('heading',name='Asset digital twin').wait_for();page.get_by_role('button',name='Configure fault').click();page.locator('[name=kind]').select_option('imbalance');page.locator('#confirm-dialog').click();page.get_by_text('Fault configuration saved.',exact=True).wait_for();page.locator('#step').click();page.get_by_text('Sensor deviation detected',exact=True).wait_for()
            if screenshot_dir: page.screenshot(path=str(Path(screenshot_dir)/'asset.png'),full_page=True)
            page.locator('[data-page=alerts]').click();page.get_by_role('heading',name='Alert center').wait_for();page.get_by_role('button',name='Acknowledge').first.click();page.get_by_text('Alert acknowledged.',exact=True).wait_for()
            page.locator('[data-page=planning]').click();page.get_by_role('heading',name='Scenario lab').wait_for();page.locator('#load').fill('40');page.get_by_role('button',name='Run virtual experiment').click();page.get_by_role('button',name='Apply proposed setpoints').wait_for();page.get_by_role('button',name='Find candidates').click();page.get_by_text('Candidate search complete.',exact=True).wait_for();
            if screenshot_dir: page.screenshot(path=str(Path(screenshot_dir)/'scenario.png'),full_page=True)
            print('PASS scenario & optimization',flush=True)
            page.get_by_role('button',name='Apply proposed setpoints').click();page.locator('#confirm-dialog').click();page.get_by_text('Setpoints applied to the simulator.',exact=True).wait_for();print('PASS settings',flush=True)
            page.locator('[data-page=maintenance]').click();page.get_by_role('button',name='Create work order').click();page.locator('[name=asset]').select_option('pump');page.locator('#confirm-dialog').click();page.get_by_role('button',name='Start',exact=True).click();page.get_by_role('button',name='Complete',exact=True).click();page.locator('#confirm-dialog').click();page.get_by_text('WO-1: Completed.',exact=True).wait_for();print('PASS maintenance',flush=True)
            page.locator('[data-page=model]').click();page.get_by_text('Mean absolute error',exact=False).wait_for();
            if screenshot_dir: page.screenshot(path=str(Path(screenshot_dir)/'model.png'),full_page=True)
            page.locator('[data-page=reports]').click();page.get_by_role('heading',name='Reports & audit').wait_for();page.get_by_text('WO-1: Completed',exact=True).wait_for();
            if adapter:
                href=page.get_by_role('link',name='Export fleet CSV').get_attribute('href')
                with urllib.request.urlopen('http://127.0.0.1:8765'+href) as response: assert 'fleet_report.csv' in response.headers['Content-Disposition']
            else:
                with page.expect_download() as dl:page.get_by_role('link',name='Export fleet CSV').click()
                assert dl.value.suggested_filename=='fleet_report.csv'
            page.set_viewport_size({'width':390,'height':844});page.locator('#menu').click();page.locator('[data-page=overview]').click();page.get_by_role('heading',name='Plant overview').wait_for();assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors,errors
            print('PASS: Chromium desktop/mobile, pause/step, faults, alerts, virtual simulation, optimization, setpoints, work orders, model, exports, audit; no uncaught JS errors')
            browser.close()
    finally:
        server.terminate();server.wait(timeout=10)
