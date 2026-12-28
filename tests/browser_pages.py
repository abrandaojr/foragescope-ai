"""Compare the serverless edition with the Python engine and check its interface.

Build work/pages first with codes/build_pages.py. Pass a URL to test the
published site, and `parity`, `tour` or `interface` to run one part.
"""
import functools,http.server,json,math,os,sys,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from shapely.geometry import shape
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'codes'))
from engine import evaluate
from assistant import interpret
import spatial
CATALOG=json.loads((ROOT/'config/species.json').read_text())
BROWSER=os.environ.get('CHROME','chromium')
CALL="async([p,b])=>{const r=await fetch(p,{method:'POST',body:JSON.stringify(b)});return r.text()}"
SCENARIOS=[('WORLD',250,{}),('WORLD',250,{'rain_multiplier':.8}),('KEN',10,{}),('KEN',10,{'rain_multiplier':.8}),('KEN',10,{'ph_shift':-1.3,'rain_multiplier':1.45,'pasture':'all','dry_months':7}),
 ('BRA',25,{'pasture':'both','rain_multiplier':.55,'dry_months':'6.5','fertility':'low'}),('BRA',25,{'drainage':'poor','ph_shift':.7}),('COL',10,{'drainage':'unknown'}),('NZL',10,{'pasture':'natural','rain_min_mm':'900','ph_max':'6'}),('ETH',10,{'fertility':'high','drainage':'imperfect','rain_multiplier':2}),('IND',25,{'pasture':'all','rain_multiplier':1.8,'ph_shift':2})]
PROMPTS=['reduce rainfall by 20%','increase pH by 0.5 and reduce rain by 10%','do not reduce rainfall','set rainfall to 800','less rain','change pH by 1','raise rainfall by 200%','save as reference then compare','cut rainfall by 50 mm','reduza a chuva em 15%','rainfall -12.5%','what is the best grass?','make it drier: rainfall 30% lower; pH more acidic by 0.4']


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*_):pass
    def translate_path(self,path):return super().translate_path(path.removeprefix('/foragescope-ai'))


def parity(page):
    cells=0
    for country,km,change in SCENARIOS:
        body={'country':country,'resolution_km':km,'pasture':'cultivated','drainage':'well','fertility':'medium','rain_multiplier':1,'ph_shift':0,'dry_months':'',**change}
        py=spatial.analyze(body,CATALOG);js=json.loads(page.evaluate(CALL,['/api/spatial/evaluate',body]))
        assert py['summary']==js['summary'],(country,change,py['summary'],js.get('summary',js))
        for a,b in zip(py['features'],js['features'],strict=True):
            p,q=a['properties'],b['properties']
            for key in ['id','rain','ph','scenario_rain','scenario_ph','pasture','eligible','best','ranks','limiting']:assert p[key]==q[key] or key=='best' and sorted(p[key])==sorted(q[key]),(country,change,p['id'],key,p[key],q[key])
        for a,b in list(zip(py['features']+py['missing_features'],js['features']+js['missing_features']))[::97]:
            assert math.dist(shape(a['geometry']).centroid.coords[0],shape(b['geometry']).centroid.coords[0])<.001,(country,a['properties']['id'])
        for f in py['features'][::max(1,len(py['features'])//12)]:
            env=f['properties']['environment'];x=evaluate(env,CATALOG)['profiles'];y=json.loads(page.evaluate(CALL,['/api/evaluate',env]))['profiles']
            assert [(p['id'],p['rank'],p['status'],p['winner'],[(g['grade'],g['reason']) for g in p['factors']]) for p in x]==[(p['id'],p['rank'],p['status'],p['winner'],[(g['grade'],g['reason']) for g in p['factors']]) for p in y]
        cells+=len(py['features'])
    for prompt in PROMPTS:
        got=json.loads(page.evaluate(CALL,['/api/assistant',{'message':prompt,'context':{}}]));actions,messages=interpret(prompt)
        assert got['actions']==actions and all(m in got['message'] for m in messages),(prompt,got,actions,messages)
    print('Parity:',len(SCENARIOS),'scenarios,',cells,'cells,',len(PROMPTS),'requests to Sprout')


def tour(browser,opened,ready):
    """Follow the opening and the three parts as a new visitor, on a computer and on a phone."""
    for width,height in [(1440,900),(390,844)]:
        page=opened(width,height);text=lambda s:page.locator(s).inner_text();step=lambda:page.locator('body').get_attribute('data-step')
        shot=lambda n:os.environ.get('SHOTS') and page.screenshot(path=f"{os.environ['SHOTS']}/tour{width}_{n}.png")
        headline=lambda words:page.wait_for_function("w=>document.querySelector('#headline').innerText.includes(w)",arg=words)
        assert step()=='1' and page.locator('#map-country').is_visible();shot(1)
        point=page.evaluate("()=>{const m=window.localForageMap,q=m.latLngToContainerPoint([0.5,38]),r=m.getContainer().getBoundingClientRect();return [r.x+q.x,r.y+q.y]}")
        page.mouse.click(*point);headline('Buffel grass leads in 130 of 197 cells');ready(page);page.wait_for_timeout(500)
        assert page.input_value('#map-country')=='KEN' and page.url.endswith('#KEN') and step()=='2';shot(2)
        page.locator('.row').first.click();assert page.locator('.row').first.get_attribute('aria-pressed')=='true'
        page.click('#next');assert step()=='3' and page.locator('#change-tools').is_hidden()
        page.click('[data-rain="-20"]');headline('22 of 197');ready(page);page.wait_for_timeout(300);assert '130 → 137' in text('#rows');shot(3)
        page.click('#map-compare');assert page.locator('#reference-map').is_visible();page.wait_for_timeout(300);shot('3b')
        page.click('#dock-reset');headline('What if the rain changes?');ready(page);assert page.locator('#reference-map').is_hidden()
        page.click('#next');headline('leads in this cell');page.wait_for_selector('#map-cell .species-result');assert page.locator('.range-row').count()==8;page.wait_for_timeout(300);shot(4)
        page.click('#next');page.wait_for_function("()=>document.body.dataset.view==='opening'");ready(page);assert page.input_value('#map-country')=='WORLD' and '#' not in page.url
        for code,words in [('NOR','No complete data for Norway'),('URY','Koronivia grass leads in 53 of 58 cells')]:
            page.select_option('#map-country',code);headline(words);ready(page);page.wait_for_timeout(300);shot(code)
        page.goto(page.url.split('#')[0]+'#BRA');page.reload();ready(page);assert page.input_value('#map-country')=='BRA' and step()=='2'
        for name in ['about','sources','scenario']:
            page.click('.map-toolbar [data-panel=more]');page.click(f'.more-menu [data-panel={name}]');assert page.locator('#panel-'+name).is_visible();page.click('#drawer-close')
        assert not page.problems,page.problems;page.close()


def main():
    url=next((a for a in sys.argv[1:] if a.startswith('http')),None);part=next((a for a in sys.argv[1:] if a in ('parity','tour','interface')),None);server=None
    if not url:
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT/'work/pages')));threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}/foragescope-ai/'
    origin='/'.join(url.split('/')[:3])
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(BROWSER),args=['--no-sandbox'])
        ready=lambda g:g.wait_for_function("()=>document.querySelector('#map-download')&&!document.querySelector('#map-download').disabled",timeout=30000)
        def opened(width,height):
            page=browser.new_page(viewport={'width':width,'height':height},has_touch=width<800);page.problems=[];page.set_default_timeout(10000)
            page.on('pageerror',lambda e:page.problems.append(str(e)));page.on('console',lambda m:m.type=='error' and page.problems.append(m.text))
            page.on('response',lambda r:r.status>=400 and page.problems.append(f'{r.status} {r.url}'));page.on('request',lambda r:r.url.startswith(('http:','https:')) and not r.url.startswith(origin) and page.problems.append('external '+r.url))
            page.goto(url);ready(page);page.wait_for_timeout(700);return page
        page=opened(1440,900)
        if part in (None,'parity'):parity(page)
        if part in (None,'tour'):tour(browser,opened,ready)
        if part in ('parity','tour'):browser.close();print('PASS',part+':',url);return
        page.evaluate("()=>{window.localForageMap.setView([0.5,38],6,{animate:false})}")
        page.wait_for_function("()=>document.querySelector('#map-country').value==='KEN'&&document.querySelector('#map-resolution').value==='10'");ready(page)
        page.click('.map-toolbar [data-panel=assistant]');page.click('#assistant-examples button:first-child')
        page.wait_for_function("()=>document.querySelector('#headline').innerText.includes('22 of 197')");page.click('#drawer-close');page.click('#map-compare');assert page.locator('#reference-map').is_visible();page.click('#map-compare')
        body=json.loads(page.evaluate(CALL,['/api/spatial/evaluate',{'country':'KEN','pasture':'cultivated','rain_multiplier':.8,'ph_shift':0,'drainage':'well','fertility':'medium'}]))
        c=shape(next(f for f in body['features'] if f['properties']['eligible'])['geometry']).centroid
        page.evaluate("p=>{window.localForageMap.setView(p,8,{animate:false})}",[c.y,c.x]);page.wait_for_timeout(500);box=page.locator('#map').bounding_box();page.mouse.click(box['x']+box['width']/2,box['y']+box['height']/2)
        page.wait_for_selector('#map-cell .species-result');assert page.locator('#map-cell .species-result').count()==4
        page.click('.map-toolbar [data-panel=photos]');page.click('#drawer-close');page.click('.map-toolbar [data-panel=more]');page.click('.more-menu [data-panel=about]')
        page.wait_for_selector('#method-steps img',state='attached')
        page.evaluate("()=>document.querySelectorAll('#panel-about img,#panel-photos img').forEach(i=>i.loading='eager')")
        page.wait_for_function("()=>{const i=[...document.querySelectorAll('#panel-about img,#panel-photos img')];return i.length>=11&&i.every(x=>x.naturalWidth>0)}",timeout=15000)
        assert not page.problems,page.problems
        for width,height in [(768,1024),(390,844),(360,740)]:
            page=opened(width,height);assert page.evaluate('()=>document.documentElement.scrollWidth<=innerWidth')
            if width==390:page.select_option('#map-country','BRA');page.wait_for_timeout(600);ready(page)
            for button in page.locator('button:visible,a:not(.hero-credit a):visible,select:visible').all():
                b=button.bounding_box()
                if b and 'skip' not in (button.get_attribute('class') or ''):assert b['height']>=43.5,(width,button.inner_text(),b)
            assert not page.problems,page.problems
            if os.environ.get('SHOTS'):page.screenshot(path=f"{os.environ['SHOTS']}/pg{width}.png")
        if os.environ.get('SHOTS'):page=opened(1440,900);page.screenshot(path=f"{os.environ['SHOTS']}/pg1440.png")
        browser.close()
    print('PASS:',url)


if __name__=='__main__':main()
