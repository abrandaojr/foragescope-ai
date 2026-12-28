"""Build the serverless edition for GitHub Pages in work/pages.

Python writes the source values of every cell once. codes/web/demo.js applies
the rules in the browser, so rainfall and pH stay adjustable without a server. Pass
`interface` to rebuild the page and keep the exported cells.
"""
import base64
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import shutil
import sys

import numpy as np
from PIL import Image, ImageOps

import server
import spatial
from engine import DRAINAGE, FERTILITY

ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'work/pages'
REPOSITORY='https://github.com/abrandaojr/foragescope-ai'


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')))


def rounded(value,digits=4):
    if isinstance(value,(list,tuple)):return [rounded(v,digits) for v in value]
    return round(value,digits) if isinstance(value,float) else value


def is_rectangle(geometry):
    if geometry['type']!='Polygon' or len(geometry['coordinates'])!=1 or len(geometry['coordinates'][0])!=5:return False
    ring=geometry['coordinates'][0]
    return len({round(x,7) for x,_ in ring})==2 and len({round(y,7) for _,y in ring})==2


def export(job):
    code,resolution=job
    data=spatial.analyze({'country':code,'resolution_km':resolution},server.CATALOG)
    lon,lat,shapes={},{},{}
    def register(key,geometry):
        row,col=key.split('-')
        # Cells may touch a boundary and still be whole, so only full-size cells define the grid lines.
        if is_rectangle(geometry):
            xs,ys=zip(*geometry['coordinates'][0]);w,e,s,n=(round(v,6) for v in (min(xs),max(xs),min(ys),max(ys)))
            if lon.setdefault(col,[w,e])==[w,e] and lat.setdefault(row,[n,s])==[n,s]:return
        shapes[key]={'type':geometry['type'],'coordinates':rounded(geometry['coordinates'])} if 'coordinates' in geometry else {'type':'GeometryCollection','geometries':[{'type':g['type'],'coordinates':rounded(g['coordinates'])} for g in geometry['geometries']]}
    for feature in data['features']:register(feature['properties']['id'],feature['geometry'])
    missing=[]
    for feature in data['missing_features']:
        key=feature['properties']['id'].split('-',1)[1];register(key,feature['geometry']);missing.append([key,feature['properties']['reason']])
    env=[f['properties']['environment'] for f in data['features']]
    pack=lambda values:base64.b64encode(np.asarray(values,dtype='<f4').tobytes()).decode()
    outline=data['outline'] and {'type':data['outline']['type'],'coordinates':rounded(data['outline']['coordinates'],3)}
    write(SITE/f'data/areas/{code}.json',{'resolution_km':resolution,'crs':data['crs'],'bounds':data['bounds'],'outline':outline,'limitation':data['limitation'],
        'cells':[f['properties']['id'] for f in data['features']],'rain':pack([e['rain_min_mm'] for e in env]),'ph':pack([e['ph_min'] for e in env]),
        'pasture':''.join(str(f['properties']['pasture']) for f in data['features']),'lon':lon,'lat':lat,'shapes':shapes,'missing':missing})
    return code,len(env)


def replace(text,pairs):
    for old,new in pairs:
        if old not in text:raise RuntimeError('Interface text changed: '+old)
        text=text.replace(old,new)
    return text


def build():
    interface='interface' in sys.argv;keep=[SITE/'.git']+[SITE/'data']*interface;SITE.mkdir(parents=True,exist_ok=True)
    for old in SITE.iterdir():
        if old not in keep:shutil.rmtree(old) if old.is_dir() else old.unlink()
    html=replace((server.WEB/'index.html').read_text(),[
        ('href="/identity.css"','href="identity.css"'),('href="/vendor/','href="vendor/'),('src="/vendor/','src="vendor/'),('href="/map.css"','href="map.css"'),
        ('<script src="/map.js" defer>','<script src="demo.js" defer></script><script src="map.js" defer>'),
        ('src="/sprout.png"','src="sprout.png"'),('"/method.png"','"method.png"'),
        ('<button type="button" data-panel="reports" aria-expanded="false">Reports</button>',''),('<button class="phone-only" type="button" data-panel="reports" aria-expanded="false">Reports</button>',''),('src="/photo/brizantha"','src="photo/brizantha.jpg"'),
        ('<button id="map-draw" type="button" aria-pressed="false">','<button id="map-draw" type="button" aria-pressed="false" hidden>'),
        ('<select id="map-resolution">','<select id="map-resolution" disabled>'),
        ('<label for="map-resolution">Grid</label>','<label for="map-resolution">Grid, set by the area</label>'),
        ('<div class="map-notices">',f'<div class="map-notices"><a id="demo-note" href="{REPOSITORY}">Online demo · not planting advice</a>'),
        ('Local rules guide. Optional local AI is not configured.','Sprout follows fixed rules. No language model is connected.'),
        ('Sprout can change the map settings and request a report.','Sprout can change rainfall and pH, save a starting point and compare maps.'),
        ('<p>ForageScope AI<br/>Explore with evidence.</p>',f'<p>ForageScope AI<br/>Explore with evidence.</p><p>PDF reports, drawn areas, states and provinces, and other grid sizes are in the <a href="{REPOSITORY}">downloadable version</a>.</p>'),
        ('<meta name="author"','<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; style-src \'self\' \'unsafe-inline\'; img-src \'self\' data:; object-src \'none\'; base-uri \'none\'"><meta name="description" content="Map that compares rainfall and soil pH with published ranges of four tropical forage grasses."><link rel="icon" href="symbol.png"><meta name="author"')])
    (SITE/'index.html').write_text(html)
    script=replace((server.WEB/'map.js').read_text(),[("'/photo/'+id;","'photo/'+id+'.jpg';"),("'/photo/'+profile.id","'photo/'+profile.id+'.jpg'"),("'/photo/'+p.id","'photo/'+p.id+'.jpg'"),("'/method-panel/'","'method-panel/'")])
    (SITE/'map.js').write_text(script)
    shutil.copyfile(server.WEB/'demo.js',SITE/'demo.js')
    (SITE/'map.css').write_text((server.WEB/'map.css').read_text())
    # Arial comes from the visitor's computer; the font files cannot be redistributed.
    (SITE/'identity.css').write_text(replace(server.identity_css().decode(),[(",url('/font-regular.ttf')",''),(",url('/font-semibold.ttf')",'')]))
    for source,target in [(server.LEAFLET/'leaflet.js','vendor/leaflet.js'),(server.LEAFLET/'leaflet.css','vendor/leaflet.css'),(server.LEAFLET/'LICENSE','vendor/LICENSE'),
        (ROOT/'outputs/foragescope_method.png','method.png'),(ROOT/'outputs/foragescope_sprout.png','sprout.png'),(ROOT/'outputs/foragescope_symbol.png','symbol.png'),
        *[(p,'method-panel/'+p.name) for p in (ROOT/'outputs/method_panels').glob('*.png')]]:
        (SITE/target).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,SITE/target)
    (SITE/'photo').mkdir()
    for p in server.photo_catalog():
        photo=ImageOps.exif_transpose(Image.open(server.PHOTOS/p['file'])).convert('RGB');photo.thumbnail((1500,1500));photo.save(SITE/f"photo/{p['id']}.jpg",quality=82,progressive=True)
    (SITE/'.nojekyll').touch()
    write(SITE/'data/catalog.json',{**server.CATALOG,'drainage_options':DRAINAGE,'fertility_options':FERTILITY,'photos':[{**p,'note':p['note']+' Resized for this page.'} for p in server.photo_catalog()],'colors':server.TOKENS['figure']['categorical'],'map_colors':server.TOKENS['color'],'pasture_colors':server.pasture_colors(),'evidence':server.EVIDENCE,'profile_colors':server.DESIGN['profile_colors']})
    meta=spatial.metadata();write(SITE/'data/init.json',meta)
    write(SITE/'data/method.json',json.loads((ROOT/'config/method.json').read_text()))
    if interface:return
    jobs=[('WORLD',250)]+sorted(((c['code'],c['finest_km']) for c in meta['countries']),key=lambda j:j[1])
    with ProcessPoolExecutor(6) as pool:done=dict(pool.map(export,jobs))
    size=[p.stat().st_size for p in SITE.rglob('*') if p.is_file() and keep[0] not in p.parents]
    biggest=max((SITE/'data/areas').glob('*.json'),key=lambda p:p.stat().st_size)
    print(len(done),'areas;',sum(done.values()),'cells;',round(sum(size)/1e6,1),'MB; largest',biggest.name,round(biggest.stat().st_size/1e6,1),'MB; without complete cells:',[c for c,n in done.items() if not n])


if __name__=='__main__':build()
