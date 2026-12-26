"""Reproducible PDF reports for country, administrative unit or analysis cell."""
import io,json,subprocess,sys,tempfile,threading
from pathlib import Path
from collections import Counter
from shapely.geometry import shape
from shapely.ops import transform
from pyproj import Transformer, Geod
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon
from matplotlib.collections import PatchCollection
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
import fitz
from spatial import analyze,get_area,administrative_units,countries
from engine import evaluate
from brand import mark,NAME,PALETTE
ROOT=Path(__file__).resolve().parents[1];WS=ROOT/'vendor' if (ROOT/'vendor').is_dir() else ROOT.parents[2]
sys.path.insert(0,str(WS/'shared/tools'))
from science_figures import figure,save,use_science_style
REPORT_LOCK=threading.Lock()
COLORS={'buffel':'#c77412','brizantha':'#166534','humidicola':'#2171b5','tie':'#7c4a99','none':'#858585','outside':'#f1f1ef'}


def prepare(body,catalog):
    settings=dict(body.get('settings',{}));scope=body.get('scope','country')
    if scope not in ['country','admin1','cell']:raise ValueError('Choose country, administrative unit or grid cell.')
    if scope in ['country','admin1']:
        if settings.get('country','WORLD')=='WORLD':raise ValueError('Choose a country for this report.')
        settings.pop('bounds',None)
        if scope=='country':settings.pop('admin1',None)
        elif not settings.get('admin1'):raise ValueError('Choose a state, province or equivalent.')
    data=analyze(settings,catalog)
    _,geometry=get_area(settings)
    if scope=='cell':
        ident=body.get('cell_id')
        f=next((f for f in data['features'] if f['properties']['id']==ident),None)
        if not f:raise ValueError('Select a grid cell with data before generating this report.')
        # The map keeps the surrounding territory so the reader can locate the cell.
        if settings.get('country','WORLD')=='WORLD':
            center=shape(f['geometry']).centroid
            geometry=next((r['geometry'] for r in countries().values() if r['geometry'].covers(center)),geometry);data['context']=[]
        else:data['context']=data['features']
        data['features']=[f];data['missing_features']=[]
        p=f['properties'];key='none' if not p['best'] else 'tie' if len(p['best'])>1 else p['best'][0]
        data['summary']={'cells':1,'candidate_cells':int(p['eligible']),'filtered':int(not p['eligible']),'no_data':0,'best_counts':{key:1} if p['eligible'] else {}}
    country=countries().get(settings.get('country'),{}).get('name_en','World')
    unit=administrative_units().get(settings.get('admin1'),{}) if settings.get('admin1') else {}
    title=f"{country} / {unit['name']}" if unit else country
    if scope=='cell':title+=f" / cell {body['cell_id']}"
    return data,geometry,title,unit


def _build_report(body,catalog):
    data,geometry,title,unit=prepare(body,catalog)
    tokens=json.loads((WS/'shared/visual_identity/identity_tokens.json').read_text())
    fd=Path(tokens['figure']['font_dir']).expanduser()
    for name,file in [('Arial','Arial.TTF'),('ArialBold','Arialbd.TTF')]:
        if not (fd/file).exists():raise ValueError('Install Arial in the documented font directory to export a PDF.')
        pdfmetrics.registerFont(TTFont(name,str(fd/file)))
    pdfmetrics.registerFontFamily('Arial',normal='Arial',bold='ArialBold',italic='Arial',boldItalic='ArialBold')
    with tempfile.TemporaryDirectory(prefix='foragescope_report_')as tmp:
        tmp=Path(tmp);use_science_style(font_pt=11)
        fig,ax=figure('3col',height_cm=10.35);fig.set_layout_engine(None);fig.subplots_adjust(left=.02,right=.98,top=.98,bottom=.02)
        project=Transformer.from_crs(4326,6933,always_xy=True).transform
        patches=[];fills=[];hatches=[]
        for f in data.get('context',[])+data['features']:
            p=f['properties'];key='outside' if not p['eligible'] or 'context' in data and f is not data['features'][0] else 'none' if not p['best'] else 'tie' if len(p['best'])>1 else p['best'][0]
            g=transform(project,shape(f['geometry']))
            for poly in [g] if g.geom_type=='Polygon' else g.geoms:
                patches.append(Polygon(list(poly.exterior.coords)));fills.append(COLORS.get(key,COLORS['none']));hatches.append({'buffel':'...','humidicola':'\\\\','brizantha':'///','tie':'xxx','none':'++'}.get(key,''))
        ax.add_collection(PatchCollection(patches,facecolor=fills,edgecolor='white' if data['resolution_km']*1000>max(np.subtract(transform(project,geometry).bounds[2:],transform(project,geometry).bounds[:2]))/60 else 'face',linewidth=.2))
        for patch,hatch in zip(patches,hatches):
            if hatch:
                patch.set_facecolor('none');patch.set_edgecolor(PALETTE['ink']);patch.set_linewidth(.1);patch.set_hatch(hatch);ax.add_patch(patch)
        for f in data['missing_features']:
            g=transform(project,shape(f['geometry']))
            for poly in [g] if g.geom_type=='Polygon' else g.geoms:
                ax.add_patch(Polygon(list(poly.exterior.coords),facecolor='white',edgecolor='#777777',hatch='////',linewidth=.3))
        border=transform(project,geometry)
        for poly in [border] if border.geom_type=='Polygon' else border.geoms:
            x,y=poly.exterior.xy;ax.plot(x,y,color=PALETTE['ink'],lw=.5)
        if 'context' in data:
            point=transform(project,shape(data['features'][0]['geometry'])).centroid
            ax.plot(point.x,point.y,'o',ms=16,mfc='none',mec=PALETTE['scenario_change'],mew=1.6)
        x0,y0,x1,y1=border.bounds;pad=max(x1-x0,y1-y0)*.04
        ax.set_xlim(x0-pad,x1+pad);ax.set_ylim(y0-pad,y1+pad);ax.set_aspect('equal');ax.axis('off')
        km=max([k for k in [1,2,5,10,20,50,100,200,500,1000,2000] if k*1000 <= max(x1-x0,y1-y0)*.2],default=1)
        lon,lat=Transformer.from_crs(6933,4326,always_xy=True).transform(x0,y0-pad*.6)
        # Bar length follows the parallel at the base of the map, where EPSG:6933 is not true to scale.
        degree=Geod(ellps='WGS84').inv(lon,lat,lon+.01,lat)[2]/.01
        ex,_=project(lon+km*1000/degree,lat)
        ax.plot([x0,ex],[y0-pad*.6]*2,color=PALETTE['ink'],lw=1.5);save(fig,tmp/'map')
        pdf=tmp/'report.pdf';c=canvas.Canvas(str(pdf),pagesize=(960,540));c.setAuthor('Amintas Brandao Jr.');c.setTitle(NAME+' | '+title)
        def text(x,y,value,bold=False):c.setFillColor(PALETTE['ink']);c.setFont('ArialBold' if bold else 'Arial',11);c.drawString(x,y,str(value))
        def para(value,x,y,w=280):
            p=Paragraph(value,ParagraphStyle('Report',fontName='Arial',fontSize=11,leading=14,textColor=PALETTE['ink']));_,h=p.wrap(w,400);p.drawOn(c,x,y-h);return y-h-12
        mark(c,28,500,20);text(60,507,NAME,True);text(200,507,'Scenario report | '+title,True)
        c.drawImage(str(tmp/'map.png'),16,112,width=640,height=360,preserveAspectRatio=True,anchor='c')
        s=data['summary'];y=462
        y=para(f"<b>Selected cell {body['cell_id']}, circled</b><br/>"+('Passes' if s['candidate_cells'] else 'Does not pass')+' the land-cover and environmental filters' if body.get('scope')=='cell' else f"<b>{s['cells']:,} complete cells</b><br/>{s['candidate_cells']:,} selected by the land-cover and environmental filters<br/>{s['no_data']:,} missing cells",662,y)
        labels={p['id']:p['common'] for p in catalog['profiles']};labels.update({'tie':'Equal-ranked profiles','none':'No complete match'})
        for key,n in s['best_counts'].items():
            c.setFillColor(COLORS.get(key,COLORS['none']));c.rect(662,y-10,9,9,fill=1,stroke=0);text(679,y-9,f'{labels.get(key,key)}: {n}');y-=23
        for fill,label,n in [(COLORS['outside'],'Outside selected filters',s['filtered']),('#FFFFFF','Missing inputs, hatched',s['no_data'])]:
            if n:c.setFillColor(fill);c.setStrokeColor('#777777');c.setLineWidth(.5);c.rect(662,y-10,9,9,fill=1,stroke=1);text(679,y-9,f'{label}: {n:,}');y-=23
        if not s['cells']:y=para('No analysis-cell center with complete inputs falls inside this area. Choose a finer grid or a larger area. This is a resolution or coverage limit, not a zero result.',662,y-8)
        elif not s['candidate_cells']:y=para('No cell passes the current land-cover and environmental filters. No forage option is reported.',662,y-8)
        settings=data['settings']
        y=para(f"Rainfall multiplier {settings.get('rain_multiplier',1):g}; pH shift {settings.get('ph_shift',0):g}.<br/>Drainage and fertility are uniform scenario assumptions. A leading option is a conditional environmental match, not a validated planting recommendation.",662,y-8)
        para('Page 2 lists the settings and source versions that reproduce this map.',662,y)
        text(28,82,f"Grid {data['resolution_km']} km | analysis {data['crs']} | EPSG:6933 display | north up | bar = {km} km")
        text(28,63,'Colors and hatching identify leading profiles. Counts are cells, not hectares.')
        text(28,22,'GPW 2022 | CHIRPS 2022 | SoilGrids pH 0–5 cm | Tropical Forages species ranges');text(920,22,'1');c.showPage()
        mark(c,28,500,20);text(60,507,NAME,True);text(200,507,'Inputs, sources and interpretation',True)
        y=465
        y=para(f"<b>What the classes mean</b><br/>Each class compares the cell values with the ranges published for {len(catalog['profiles'])} species in Tropical Forages. The factor with the worst result sets the class. The catalog holds no yield, price or cultivar-trial data.",28,y,890)
        assumptions=data['assumptions']
        limit=lambda key,default:default if settings.get(key) in (None,'') else settings[key]
        dry=f"{assumptions['dry_months']:g} months" if assumptions['dry_months']is not None else 'not assessed'
        recorded=(f"<b>Recorded settings</b><br/>Area: {title}. Grid: {data['resolution_km']} km, {data['crs']}. Land-cover filter: {settings.get('pasture','cultivated')}."
                  f"<br/>Rainfall multiplier: {settings.get('rain_multiplier',1)}. pH change: {settings.get('ph_shift',0)}."
                  f"<br/>Drainage: {assumptions['drainage']}. Fertility: {assumptions['fertility']}. Dry-season length: {dry}."
                  f"<br/>Rainfall filter: {float(limit('rain_min_mm',0)):,g}–{float(limit('rain_max_mm',12000)):,g} mm. pH filter: {limit('ph_min',0)}–{limit('ph_max',14)}.")
        if settings.get('bounds'):recorded+='<br/>Drawn bounds (west, south, east, north): '+str(settings['bounds'])
        y=para(recorded,28,y,890)
        if body.get('scope')=='cell':
            p=data['features'][0]['properties'];y=para(f"<b>Cell observations</b><br/>Rainfall {p['rain']:,.1f} mm in 2022; pH {p['ph']:.2f}. Scenario rainfall {p['scenario_rain']:,.1f} mm; scenario pH {p['scenario_ph']:.2f}.",28,y,890)
        if unit:y=para('<b>Administrative source</b><br/>'+unit['source']+'.',28,y,890)
        y=para('<b>Source versions</b><br/>Grassland: Global Pasture Watch v1, 2022 overview. Parente et al. (2024), doi:10.1038/s41597-024-04139-6.<br/>Rainfall: CHIRPS v2.0, 2022. Funk et al. (2015), doi:10.1038/sdata.2015.66.<br/>Soil: SoilGrids 2.0, pH in water, 0–5 cm. Poggio et al. (2021), doi:10.5194/soil-7-217-2021.<br/>Species rules: tropicalforages.info, catalog version '+catalog['version']+'.',28,y,890)
        para('<b>Limits</b><br/>Each cell takes the grassland class found at its center, so counts cannot become hectares. Rainfall is the 2022 total, not a climate normal. Temperature, soil texture, pests and field results are not assessed. The report estimates no yield or emissions.',28,y,890)
        text(28,22,NAME+' | Scenario report');text(920,22,'2');c.showPage()
        if body.get('scope')=='cell':
            mark(c,28,500,20);text(60,507,NAME,True);text(200,507,'Selected-cell forage evidence',True);y=465
            profiles=evaluate(data['features'][0]['properties']['environment'],catalog)['profiles']
            for profile in profiles:
                factors=[f for f in profile['factors'] if f['grade']is not None]
                worst=min((f['grade'] for f in factors),default=None)
                limits=[f['factor']+': '+f['reason'] for f in factors if f['grade']==worst and worst<2]
                limits+=[f['factor']+': '+f['reason'] for f in profile['factors'] if f['grade'] is None and not f.get('supplementary')]
                reason=' '.join(limits) or 'All assessed factors are within the main envelope.'
                y=para('<b>'+profile['common']+' ('+profile['name']+')</b> · '+profile['status']+('<br/>Leading complete match with the stated assumptions.' if profile['winner'] else '')+'<br/>'+reason+'<br/>Source: '+profile['source'],28,y,890)
            para('The ranges describe species, not cultivars. A missing rule is an evidence gap; it does not show that the species cannot grow.',28,y,890)
            text(28,22,NAME+' | Tropical Forages species ranges, catalog version '+catalog['version']);text(920,22,'3');c.showPage()
        c.save()
        with fitz.open(pdf)as d:
            d.set_metadata({'author':'Amintas Brandao Jr.','title':NAME+' | '+title,'creator':'','producer':''});d.save(tmp/'clean.pdf',garbage=4,deflate=True)
        guard=WS/'shared/tools/ai_trace_guard.py'
        if guard.exists():subprocess.run([sys.executable,str(guard),'clean',str(tmp/'clean.pdf'),'--apply'],check=True,stdout=subprocess.DEVNULL)
        return (tmp/'clean.pdf').read_bytes()


def build_report(body,catalog):
    with REPORT_LOCK:
        return _build_report(body,catalog)
