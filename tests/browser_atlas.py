"""Check the online atlas in a real browser. Pass a URL to test the published site, SHOTS=folder to keep screenshots."""
import functools, http.server, os, re, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BROWSER = os.environ.get("CHROME") or ROOT.parents[2] / ".imazon-linux/browsers/chromium-1255/chrome-linux64/chrome"
SHOTS = os.environ.get("SHOTS")
WAIT = int(os.environ.get("WAIT", 60)) * 1000  # the 30 m archives can be slow


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_): pass


def settled(page):
    page.wait_for_timeout(250); page.wait_for_selector("body[data-busy=no]", timeout=WAIT)
    page.wait_for_timeout(700)


def painted(page):
    return page.evaluate("()=>[...document.querySelectorAll('.leaflet-grass-pane canvas')].reduce((s,c)=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let k=0;for(let i=3;i<d.length;i+=4)k+=d[i]>0;return s+k},0)")


def run(browser, url, width, height, touch):
    errors, context = [], browser.new_context(viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch, device_scale_factor=2 if touch else 1)
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    shot = lambda n: SHOTS and page.screenshot(path=f"{SHOTS}/{width}_{n}.png")
    text = lambda s: page.locator(s).inner_text()
    page.goto(url); page.wait_for_selector("body[data-loaded=yes]"); page.wait_for_timeout(2200); shot("opening")
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.click("a[href='#KEN'].button"); page.wait_for_selector("body[data-ready=KEN]"); settled(page); shot("kenya")
    if touch and SHOTS: page.screenshot(path=f"{SHOTS}/{width}_kenya_full.png", full_page=True)
    assert "Kenya" in text("#headline") and painted(page) > 5000 and page.locator(".forages li>button").count() == 16
    before = text("#headline")
    page.evaluate("()=>{const s=document.querySelector('#s-rain');s.value=-30;s.dispatchEvent(new Event('input'))}"); settled(page)
    assert "30% less rain" in text("#headline") and text("#headline") != before
    page.select_option("#layer", "change"); settled(page); shot("change")
    page.click("#dry-year"); page.wait_for_selector("#dry-year[aria-pressed=true]", timeout=WAIT); settled(page); shot("dryyear")
    assert "driest year in five" in text("#headline") and text("#headline") != before
    page.click("#reset"); page.locator("[data-forage=ciliaris]").click(); settled(page)
    assert "uffel grass" in text("#headline") and page.locator(".factor svg").count() == 3; shot("buffel")
    page.locator("#detail").scroll_into_view_if_needed(); page.wait_for_timeout(300); shot("detail")
    assert page.evaluate("()=>Math.min(...[...document.querySelectorAll('.factor svg')].map(s=>13*s.getBoundingClientRect().width/s.viewBox.baseVal.width))") >= 12
    page.select_option("#layer", "fit"); page.evaluate("map.setView([0.52,35.27],13,{animate:false})"); page.wait_for_timeout(300); settled(page); shot("field")
    page.locator("#map").scroll_into_view_if_needed(); box = page.locator("#map").bounding_box(); page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_selector(".leaflet-popup dl", timeout=30000); assert re.search(r"Rainfall\s+[\d,]+ mm", text(".leaflet-popup")); shot("popup")
    page.goto(url + "#WORLD"); page.wait_for_selector("body[data-ready=WORLD]"); settled(page); shot("world")
    page.click("#open-sources"); page.wait_for_timeout(300); shot("sources")
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    small = page.evaluate("()=>[...document.querySelectorAll('body *')].filter(e=>e.offsetParent&&e.childNodes.length&&[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())&&parseFloat(getComputedStyle(e).fontSize)<12).map(e=>e.className||e.tagName)")
    assert not small, small
    assert not errors, errors
    print(width, "ok.", before)


def layers(browser, url, names):
    """Each remote or hosted layer must paint something over Kenya."""
    page = browser.new_page(viewport={"width": 1000, "height": 700})
    page.goto(url + "#KEN"); page.wait_for_selector("body[data-ready=KEN]")
    for layer in names:
        page.select_option("#layer", layer); settled(page); n = painted(page); assert n > 200, (layer, n); print("layer", layer, n, flush=True)
        if SHOTS: page.screenshot(path=f"{SHOTS}/layer_{layer}.png")


def main():
    """Arguments: desktop, phone or layers=a,b,c to run one part."""
    url = next((a for a in sys.argv[1:] if a.startswith("http")), None)
    sizes = [(1440, 900, False), (390, 844, True)]
    if "phone" in sys.argv: sizes = sizes[1:]
    if "desktop" in sys.argv: sizes = sizes[:1]
    if not url:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT / "work/pages"))
        threading.Thread(target=server.serve_forever, daemon=True).start(); url = f"http://127.0.0.1:{server.server_port}/"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(BROWSER))
        chosen = next((a[7:].split(',') for a in sys.argv[1:] if a.startswith('layers=')), None)
        if chosen: return layers(browser, url, chosen)
        for size in sizes: run(browser, url, *size)


if __name__ == "__main__":
    main()
