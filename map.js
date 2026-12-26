'use strict';
(() => {
  const $ = id => document.getElementById(id);
  let catalog, meta, map, overlay, referenceMap, referenceOverlay, outline;
  let current=null, baseline=null, comparing=false, bounds=null, drawing=false, firstCorner=null;
  let followZoom=false,zoomTimer,territory=null;
  let revision=0, selected=null, timer, panel=null, focusReturn=null;
  const node=(tag,text,cls)=>{const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el;};
  const format=n=>n===null?'—':Number(n).toLocaleString('en-US',{maximumFractionDigits:1});
  const colors=()=>catalog.profile_colors;
  const common=id=>catalog.profiles.find(p=>p.id===id)?.common||id;
  const state=(text='')=>{$('map-status').textContent=text;};
  const error=message=>{$('error').hidden=!message;$('error').textContent=message||'';};
  async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.error||'Unable to calculate this scenario.');return d;}
  function download(name,value){const u=URL.createObjectURL(new Blob([JSON.stringify(value)],{type:'application/geo+json'}));const a=node('a');a.href=u;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);}
  function closePanel(){const old=focusReturn;$('drawer').hidden=true;panel=null;document.querySelectorAll('[data-panel]').forEach(b=>b.setAttribute('aria-expanded','false'));if(old&&document.contains(old))old.focus({preventScroll:true});}
  function openPanel(name){
    if(panel===name){closePanel();return;}
    if(matchMedia('(max-width:720px)').matches){document.querySelector('.scenario-dock').hidden=true;$('toggle-explore').setAttribute('aria-expanded','false');}
    focusReturn=document.activeElement;panel=name;
    const titles={layers:'Layers',scenario:'Scenario',photos:'Forages',sources:'Sources',cell:'At this location',reports:'Reports',assistant:'Sprout | ForageScope AI',about:'About ForageScope AI',more:'More'};
    $('drawer').dataset.content=name;if(name==='about')loadMethod();
    $('drawer-title').textContent=titles[name]||name;$('drawer').hidden=false;
    document.querySelectorAll('.drawer-panel').forEach(p=>p.hidden=p.id!=='panel-'+name);
    document.querySelectorAll('[data-panel]').forEach(b=>b.setAttribute('aria-expanded',String(b.dataset.panel===name)));
    $('drawer-close').focus({preventScroll:true});
  }
  function params(){return {country:$('map-country').value,admin1:$('map-admin1').value||null,resolution_km:Number($('map-resolution').value),pasture:$('map-pasture').value,rain_min_mm:$('map-rain-min').value,rain_max_mm:$('map-rain-max').value,ph_min:$('map-ph-min').value,ph_max:$('map-ph-max').value,rain_multiplier:1+Number($('map-rain-change').value)/100,ph_shift:Number($('map-ph-change').value),drainage:$('map-drainage').value,fertility:$('map-fertility').value,dry_months:$('map-dry').value,bounds};}
  function color(p){
    if(p.missing)return catalog.map_colors.white;
    const c=colors(),mode=$('map-layer').value;
    if(mode==='pasture')return p.pasture===1?catalog.pasture_colors.cultivated:p.pasture===2?catalog.pasture_colors.natural:c.excluded;
    if(mode==='rain')return p.scenario_rain<1000?c.excluded:p.scenario_rain<2000?catalog.map_colors.muted:catalog.map_colors.forest;
    if(mode==='ph')return p.scenario_ph<5.5?catalog.colors[1]:p.scenario_ph<=7?catalog.map_colors.forest:catalog.colors[2];
    if(!p.eligible)return c.excluded;
    const species=$('map-species').value;
    if(mode==='limiting')return limitingColor(p.limiting?.[species]);
    if(mode==='species'){const r=p.ranks[species];return r===2?catalog.map_colors.forest:r===1?catalog.colors[1]:r===0?catalog.colors[2]:r===null?catalog.colors[7]:c.none;}
    return p.best.length>1?c.tie:p.best.length===1?c[p.best[0]]:c.none;
  }
  function limitingColor(key){const m={'Annual rainfall':catalog.colors[2],'pH':catalog.colors[1],'Drainage':catalog.colors[5],'Several factors':catalog.map_colors.ink,'Fertility':catalog.colors[3],'Dry season':catalog.colors[6],'Insufficient evidence':catalog.colors[7],'No assessed constraint':catalog.map_colors.forest};return m[key]||catalog.map_colors.light;}
  function legend(){
    const c=colors(),mode=$('map-layer').value,features=[...(current?.features||[]),...(comparing?baseline.features:[])];let entries=[];
    if(mode==='pasture')entries=[['Cultivated',catalog.pasture_colors.cultivated],['Natural',catalog.pasture_colors.natural],['Other',c.excluded]];
    else if(mode==='rain')entries=[['<1,000 mm',c.excluded],['1,000–<2,000 mm',catalog.map_colors.muted],['≥2,000 mm',catalog.map_colors.forest]];
    else if(mode==='ph')entries=[['pH <5.5',catalog.colors[1]],['5.5–7',catalog.map_colors.forest],['>7',catalog.colors[2]]];
    else if(mode==='species')entries=[['Main envelope',catalog.map_colors.forest],['Caveat',catalog.colors[1]],['Partial',catalog.colors[2]],['Evidence gap',catalog.colors[7]],['Outside envelope',c.none],['Outside selected filters',c.excluded]];
    else if(mode==='limiting'){
      const present=new Set(features.filter(f=>f.properties.eligible).map(f=>f.properties.limiting?.[$('map-species').value]));
      entries=[...present].filter(Boolean).map(key=>[key,limitingColor(key)]);entries.push(['Outside selected filters',c.excluded]);
    }else{
      const present=new Set(features.filter(f=>f.properties.eligible).map(f=>f.properties.best.length>1?'tie':f.properties.best[0]||'none'));
      entries=catalog.profiles.filter(p=>present.has(p.id)).map(p=>[p.common,c[p.id]]);
      if(present.has('tie'))entries.push(['Tie',c.tie]);if(present.has('none'))entries.push(['No match',c.none]);entries.push(['Outside selected filters',c.excluded]);
    }
    if(current?.missing_features?.length)entries.push(['Missing coverage',catalog.map_colors.white]);
    $('map-legend').replaceChildren(...entries.map(([label,fill])=>{const e=node('span',undefined,'legend-item'),s=node('span',undefined,'swatch');s.style.backgroundColor=fill;if(label==='Missing coverage')s.style.borderStyle='dashed';e.append(s,node('span',label));return e;}));
    if(current){const n=current.summary.candidate_cells;$('map-caption').textContent=current.resolution_km+' km · '+format(n)+' selected · '+format(current.summary.no_data)+' missing · provisional screening';}
    const inferential=['best','species','limiting'].includes(mode);$('map-hint').hidden=!inferential;$('map-hint').textContent='Management assumed';
    $('species-control').hidden=!['species','limiting'].includes(mode);
  }
  function layer(data,target,interactive){return L.geoJSON({type:'FeatureCollection',features:[...data.features,...(data.missing_features||[])]},{bubblingMouseEvents:false,renderer:L.canvas({padding:.2}),style:f=>({fillColor:color(f.properties),fillOpacity:.88,color:f.properties.missing?catalog.map_colors.muted:catalog.map_colors.white,weight:f.properties.missing ? 0.7 : data.resolution_km>25?0.15:0,dashArray:f.properties.missing?'2 3':null}),onEachFeature:(feature,shape)=>{if(interactive)shape.on('click',event=>{if(event.originalEvent)L.DomEvent.stopPropagation(event.originalEvent);if(drawing)drawPoint(event.latlng);else inspect(feature);});}}).addTo(target);}
  function syncReference(){if(referenceMap&&comparing)referenceMap.setView(map.getCenter(),map.getZoom(),{animate:false});}
  function redraw(){if(overlay)overlay.remove();if(territory)territory.remove();territory=null;if(current)overlay=layer(current,map,true);if(current?.outline)territory=L.geoJSON(current.outline,{interactive:false,style:{color:catalog.map_colors.ink,weight:1,fill:false}}).addTo(map);if(referenceOverlay)referenceOverlay.remove();if(comparing&&baseline&&referenceMap)referenceOverlay=layer(baseline,referenceMap,false);legend();}
  function compare(){
    if(!baseline)return;comparing=!comparing;$('reference-map').hidden=!comparing;$('compare-labels').hidden=!comparing;$('swipe-control').hidden=!comparing;$('map-compare').setAttribute('aria-pressed',String(comparing));
    if(comparing&&!referenceMap){referenceMap=L.map('reference-map',{preferCanvas:true,zoomControl:false,attributionControl:false,dragging:false,scrollWheelZoom:false,doubleClickZoom:false,keyboard:false,touchZoom:false,boxZoom:false,minZoom:0,zoomSnap:.25,maxZoom:12});L.geoJSON(meta.boundaries,{filter:f=>f.properties.code!=='ATA',style:{color:catalog.map_colors.muted,weight:.6,fillColor:catalog.map_colors.white,fillOpacity:1}}).addTo(referenceMap);}
    if(comparing){referenceMap.invalidateSize();syncReference();setSwipe();}redraw();
  }
  function setSwipe(){
    // The slider spans the map, so its 44 px thumb marks the divider exactly.
    const width=map.getContainer().clientWidth,x=22+Number($('map-swipe').value)/100*(width-44);
    $('reference-map').style.clipPath='inset(0 '+(width-x)+'px 0 0)';$('swipe-control').style.setProperty('--divider',x+'px');$('compare-labels').style.setProperty('--divider',x+'px');
  }
  function changeSummary(){
    const box=$('change-summary');box.hidden=!(baseline&&current&&baseline!==current);if(box.hidden)return;
    const before=new Map(baseline.features.map(f=>[f.properties.id,f.properties]));let both=0,changed=0,masked=0;
    for(const f of current.features){const p=f.properties,b=before.get(p.id);if(!b)continue;if(p.eligible!==b.eligible)masked++;if(!p.eligible||!b.eligible)continue;both++;if(p.best.join()!==b.best.join())changed++;}
    box.replaceChildren(node('strong',format(changed)+' of '+format(both)+' selected cells change'),node('span','Leading option or tie, compared with the reference'));
    if(masked)box.append(node('span',format(masked)+' cells enter or leave the selection and are not compared'));
  }
  function clearReference(){if(comparing)compare();baseline=null;changeSummary();$('map-compare').hidden=true;}
  async function update(zoom=false){
    const token=++revision;error('');state('Updating…');$('map-download').disabled=true;$('map-reference').disabled=true;
    selected=null;
    try{
      const data=await api('/api/spatial/evaluate',params());if(token!==revision)return;
      current=data;const overview=$('global-overview');overview.hidden=false;overview.replaceChildren(node('strong',($('map-country').value==='WORLD'?'Global preview':$('map-admin1').value?$('map-admin1').selectedOptions[0].textContent:$('map-country').selectedOptions[0].textContent)+' · '+data.resolution_km+' km'),node('span',format(data.summary.cells)+' complete cells · '+format(data.summary.candidate_cells)+' selected · '+format(data.summary.no_data)+' missing'));if(!data.settings.rain_multiplier||data.settings.rain_multiplier===1&&!data.settings.ph_shift)overview.append(node('span','Tap Explore to change rainfall or pH.','phone-hint'));redraw();changeSummary();$('map-download').disabled=false;$('map-reference').disabled=false;state(!data.features.length?'No complete source data at this grid size':!data.summary.candidate_cells?'No cells pass the current filters':'');
      $('map-summary').replaceChildren(node('p',format(data.summary.cells)+' complete cells; '+format(data.summary.no_data)+' missing essential inputs. Counts do not represent hectares.'));
      if(zoom){const b=data.bounds;const world=$('map-country').value==='WORLD';map.fitBounds([[world?-58:b[1],b[0]],[world?80:b[3],b[2]]],{paddingTopLeft:[16,50],paddingBottomRight:[16,100],maxZoom:8});}
      if(panel==='cell')closePanel();
    }catch(e){if(token!==revision)return;current=null;if(comparing)compare();if(overlay)overlay.remove();changeSummary();error(e.message);state('Adjust the settings');}
  }
  // The world opens at 250 km; each country uses the finest grid that still redraws quickly.
  const finestGrid=code=>meta.countries.find(c=>c.code===code)?.finest_km||250;
  function setCountry(code,fit){
    $('map-country').value=code;$('map-admin1').value='';loadUnits().catch(e=>error(e.message));bounds=null;if(outline)outline.remove();$('map-clear-area').hidden=true;clearReference();
    $('map-resolution').value=String(finestGrid(code));return update(fit);
  }
  function inside(point,ring){let hit=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const [x,y]=ring[i],[u,v]=ring[j];if(y>point.lat!==v>point.lat&&point.lng<(u-x)*(point.lat-y)/(v-y)+x)hit=!hit;}return hit;}
  function countryAt(point){return meta.boundaries.features.find(f=>f.properties.code!=='ATA'&&(f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.coordinates).some(p=>inside(point,p[0])));}
  function followView(){
    // Never discard a saved reference, a drawn area, an administrative unit or an explicit country choice.
    const code=$('map-country').value;
    if(baseline||bounds||drawing||$('map-admin1').value||code!=='WORLD'&&!followZoom)return;
    const zoom=map.getZoom(),found=zoom>=3.5&&countryAt(map.getCenter());
    if(found&&found.properties.code!==code){
      const b=L.geoJSON(found).getBounds(),a=map.latLngToContainerPoint(b.getNorthWest()),z=map.latLngToContainerPoint(b.getSouthEast()),size=map.getSize();
      if(Math.max((z.x-a.x)/size.x,(z.y-a.y)/size.y)>=.3){followZoom=true;setCountry(found.properties.code,false);}
    }else if(followZoom&&zoom<3){followZoom=false;setCountry('WORLD',false);}
  }
  function schedule(){clearTimeout(timer);timer=setTimeout(()=>update(),400);}
  function drawPoint(point){
    if(!firstCorner){firstCorner=point;state('Select the opposite corner');return;}
    const west=Math.min(point.lng,firstCorner.lng),east=Math.max(point.lng,firstCorner.lng),south=Math.min(point.lat,firstCorner.lat),north=Math.max(point.lat,firstCorner.lat);
    firstCorner=null;drawing=false;$('map-draw').setAttribute('aria-pressed','false');map.getContainer().style.cursor='';
    if(east-west<.01||north-south<.01){state('The area is too small');return;}
    bounds=[west,south,east,north];clearReference();if(outline)outline.remove();outline=L.rectangle([[south,west],[north,east]],{color:catalog.map_colors.ink,fill:false,weight:2,interactive:false}).addTo(map);$('map-clear-area').hidden=false;update();
  }
  function sourceLink(text,href){const a=node('a',text);a.href=href;a.target='_blank';a.rel='noopener noreferrer';return a;}
  function photoCredits(photo){const p=node('p',undefined,'credits');p.append(node('span',photo.author+' · '),sourceLink(photo.license,photo.license_url),node('span',' · '),sourceLink('Source',photo.page));return p;}
  function resultCard(profile){
    const d=node('details',undefined,'species-result'),s=node('summary'),photo=catalog.photos.find(x=>x.id===profile.id);
    if(photo){const image=node('img');image.src='photo/'+profile.id+'.jpg';image.alt=profile.name+'. '+photo.note;s.append(image);}
    const labels=node('span');labels.append(node('strong',profile.common));const short=profile.winner?'Leading match':profile.rank===2?'Main envelope':profile.rank===1?'Caveat':profile.rank===0?'Partial':profile.rank===null?'Evidence gap':'Outside envelope';labels.append(node('span',short,profile.winner?'winner-label':'class-label'));s.append(labels);d.append(s,node('p',profile.name));
    for(const f of profile.factors){const row=node('div',undefined,'factor-row');row.append(node('strong',f.factor),node('span',f.reason));d.append(row);}
    d.append(sourceLink('Species factsheet',profile.source),node('p',profile.notes));
    const research=catalog.evidence?.profiles?.[profile.id]||[];
    if(research.length){const studies=node('details');studies.append(node('summary','Scientific evidence'));for(const study of research)studies.append(sourceLink(study.citation,study.url),node('p',study.trait),node('p',study.interpretation));d.append(studies);}
    const germ=node('details');germ.append(node('summary','Germplasm and evidence'),node('p','Public resources. Accessions and trials are not yet linked to this profile.'),sourceLink('Future Seeds', 'https://alliancebioversityciat.org/future-seeds'),node('br'),sourceLink('ILRI Forage Genebank','https://www.ilri.org/research/facilities/ilri-genebank'));d.append(germ);if(photo)d.append(photoCredits(photo));return d;
  }
  async function inspect(feature){
    if(panel==='cell'){/* Keep the inspector open while the selected cell changes. */}else openPanel('cell');
    const p=feature.properties;selected=p.id;const target=$('map-cell');
    if(p.missing){target.replaceChildren(node('p','Missing data for '+p.reason.join(', ')+'.','cell-note'));return;}
    const values=node('div',undefined,'cell-values');values.append(node('span',format(p.scenario_rain)+' mm/year'),node('span','pH '+format(p.scenario_ph)),node('span',({0:'Other land cover',1:'Cultivated',2:'Natural'})[p.pasture]));target.replaceChildren(values);
    if(!p.eligible)target.append(node('p','Outside selected filters','cell-note'));target.append(node('p','Provisional screening · management assumed','cell-note'));
    try{const data=await api('/api/evaluate',p.environment);if(selected!==p.id)return;target.append(...data.profiles.map(resultCard));}catch(e){error(e.message);}
  }
  function gallery(){for(const p of catalog.profiles){const photo=catalog.photos.find(x=>x.id===p.id);if(!photo)continue;const entry=node('article',undefined,'photo-entry'),button=node('button'),img=node('img');button.type='button';button.title='Map '+p.name+'';img.src='photo/'+p.id+'.jpg';img.alt=p.name+'. '+photo.note;img.loading='lazy';button.append(img);button.addEventListener('click',()=>{$('map-species').value=p.id;$('map-layer').value='species';redraw();closePanel();});entry.append(button,node('h2',p.common),node('p',p.name));const credit=node('details');credit.append(node('summary','Photo and identification'),node('p',photo.note),photoCredits(photo));entry.append(credit);$('photo-gallery').append(entry);}}

  async function loadMethod(){
    const target=$('method-steps');if(target.childElementCount)return;
    try{const response=await fetch('/api/method');if(!response.ok)throw Error('Method figure unavailable.');const method=await response.json();
      for(const stage of method.stages){const section=node('article',undefined,'method-step');const image=node('img');image.src='method-panel/'+stage.id+'.png';image.alt='Illustrated method step: '+stage.title;image.loading='lazy';section.append(node('h3',stage.id.toUpperCase()+' · '+stage.title),image,node('p',stage.detail));target.append(section);}
    }catch(e){target.replaceChildren(node('p',e.message));}
  }

  async function loadUnits(){
    const code=$('map-country').value;$('map-admin1').replaceChildren();const all=node('option','Entire country');all.value='';$('map-admin1').append(all);
    if(code==='WORLD'){$('admin1-note').textContent='Choose a country for national or administrative reports.';return;}
    const r=await fetch('/api/admin1?country='+encodeURIComponent(code));const d=await r.json();
    if($('map-country').value!==code)return;
    for(const unit of d.units){const o=node('option',unit.label);o.value=unit.id;$('map-admin1').append(o);}
    $('admin1-note').textContent=d.units[0]?.source||'No administrative boundaries are available for this country.';
  }
  async function report(){
    $('report-status').textContent='Preparing report…';$('report-download').disabled=true;
    try{
      const r=await fetch('/api/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({settings:params(),scope:$('report-scope').value,cell_id:selected})});
      if(!r.ok){const d=await r.json();throw Error(d.error||'Unable to generate report.');}
      const u=URL.createObjectURL(await r.blob());const a=node('a');a.href=u;a.download='foragescope_'+$('report-scope').value+'.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);const scope=$('report-scope').value,country=$('map-country').selectedOptions[0].textContent,unit=$('map-admin1').selectedOptions[0]?.textContent;
      $('report-status').textContent='PDF generated: '+(scope==='cell'?'selected cell '+selected:scope==='admin1'?unit+', '+country:'all of '+country)+'.'+(bounds&&scope!=='cell'?' The drawn area is not applied at this scale.':'');
    }catch(e){$('report-status').textContent=e.message;}finally{$('report-download').disabled=false;}
  }
  async function assistant(event){
    event.preventDefault();const message=$('assistant-message').value.trim();if(!message)return;
    $('assistant-send').disabled=true;$('assistant-history').append(node('p',message,'assistant-user'));
    try{
      const answer=await api('/api/assistant',{message,context:{settings:params(),summary:current?.summary,cell:current?.features.find(f=>f.properties.id===selected)?.properties,catalog_version:catalog.version}});
      $('assistant-history').append(node('p',answer.message,'assistant-answer'));
      for(const action of answer.actions){
        if(action.type==='set'){
          if(action.rain_percent!==undefined){$('map-rain-change').value=action.rain_percent;$('rain-change-value').textContent=action.rain_percent+'%';}
          if(action.ph_shift!==undefined){$('map-ph-change').value=action.ph_shift;$('ph-change-value').textContent=action.ph_shift;}
          $('map-layer').value='best';await update();
        }else if(action.type==='reference'){$('map-reference').click();}
        else if(action.type==='compare'){if(baseline)compare();else $('assistant-history').append(node('p','Save a reference before comparing scenarios.'));}
        else if(action.type==='report'){$('report-scope').value=action.scope;await report();$('assistant-history').append(node('p',$('report-status').textContent));}
      }
      $('assistant-message').value='';
    }catch(e){$('assistant-history').append(node('p',e.message));}finally{$('assistant-send').disabled=false;}
  }

  async function init(){
    try{
      const [a,b]=await Promise.all([fetch('/api/catalog'),fetch('/api/spatial/init')]);catalog=await a.json();meta=await b.json();if(!a.ok||!b.ok)throw Error(meta.error||'Data unavailable');
      map=L.map('map',{preferCanvas:true,zoomControl:false,minZoom:0,zoomSnap:.25,maxZoom:12,worldCopyJump:false}).setView([0,0],2);window.localForageMap=map;L.control.zoom({position:'topright'}).addTo(map);L.control.scale({imperial:false,position:'bottomleft'}).addTo(map);map.attributionControl.setPrefix(false);map.attributionControl.addAttribution('Natural Earth · CHIRPS · SoilGrids · GPW');L.geoJSON(meta.boundaries,{filter:f=>f.properties.code!=='ATA',style:{color:catalog.map_colors.muted,weight:.6,fillColor:catalog.map_colors.white,fillOpacity:1}}).addTo(map);
      $('map-country').replaceChildren();const world=node('option','World');world.value='WORLD';$('map-country').append(world);meta.countries.sort((a,b)=>a.name_en.localeCompare(b.name_en,'en-US')).forEach(c=>{const o=node('option',c.name_en);o.value=c.code;$('map-country').append(o);});$('map-country').value='WORLD';
      catalog.profiles.forEach(p=>{const o=node('option',p.common);o.value=p.id;$('map-species').append(o);});
      for(const [key,choices,value] of [['map-drainage',catalog.drainage_options,'well'],['map-fertility',catalog.fertility_options,'medium']]){for(const [v,label] of Object.entries(choices)){const o=node('option',label);o.value=v;$(key).append(o);}$(key).value=value;}
      for(const source of meta.sources){const p=node('p');p.append(sourceLink(source.label,source.url));$('spatial-sources').append(p);}gallery();legend();
      document.querySelectorAll('[data-panel]').forEach(button=>button.addEventListener('click',()=>openPanel(button.dataset.panel)));$('drawer-close').addEventListener('click',closePanel);document.addEventListener('keydown',event=>{if(event.key==='Escape'){closePanel();drawing=false;firstCorner=null;$('map-draw').setAttribute('aria-pressed','false');map.getContainer().style.cursor='';state('');}});
      $('map-country').addEventListener('change',()=>{followZoom=false;closePanel();setCountry($('map-country').value,true);});
      map.on('moveend',()=>{clearTimeout(zoomTimer);zoomTimer=setTimeout(followView,350);});
      for(const key of ['map-layer','map-species'])$(key).addEventListener('change',redraw);
      for(const key of ['map-pasture','map-resolution','map-rain-min','map-rain-max','map-ph-min','map-ph-max'])$(key).addEventListener('change',()=>{if(key==='map-resolution')clearReference();schedule();});
      for(const key of ['map-rain-change','map-ph-change','map-drainage','map-fertility','map-dry'])$(key).addEventListener('input',()=>{if(key==='map-rain-change')$('rain-change-value').textContent=$(key).value+'%';if(key==='map-ph-change')$('ph-change-value').textContent=$(key).value;if($('map-layer').value==='pasture')$('map-layer').value='best';schedule();});
      document.querySelectorAll('.apply').forEach(b=>b.addEventListener('click',()=>{clearTimeout(timer);closePanel();update();}));
      $('map-reference').addEventListener('click',()=>{if(!current)return;baseline=current;if(comparing)redraw();$('map-compare').hidden=false;changeSummary();state('Reference saved');closePanel();});$('map-compare').addEventListener('click',compare);$('map-swipe').addEventListener('input',setSwipe);map.on('move',syncReference);map.on('resize',()=>{if(comparing){referenceMap.invalidateSize();syncReference();setSwipe();}});
      for(const id of ['map-reset-scenario','dock-reset'])$(id).addEventListener('click',()=>{$('map-rain-change').value=0;$('map-ph-change').value=0;$('rain-change-value').textContent='0%';$('ph-change-value').textContent='0';schedule();});
      $('map-draw').addEventListener('click',()=>{closePanel();drawing=!drawing;firstCorner=null;$('map-draw').setAttribute('aria-pressed',String(drawing));map.getContainer().style.cursor=drawing?'crosshair':'';state(drawing?'Select two opposite corners':'');});map.on('click',e=>{if(drawing)drawPoint(e.latlng);});
      $('map-clear-area').addEventListener('click',()=>{bounds=null;if(outline)outline.remove();$('map-clear-area').hidden=true;clearReference();update(true);});
      $('map-download').addEventListener('click',()=>{if(current)download('foragescope_scenario.geojson',{...current,source_metadata:meta.sources,reference:baseline});});
      $('map-admin1').addEventListener('change',()=>{bounds=null;if(outline)outline.remove();$('map-clear-area').hidden=true;clearReference();if($('map-admin1').value)$('map-resolution').value='10';else $('map-resolution').value=String(finestGrid($('map-country').value));update(true);});$('report-download').addEventListener('click',report);$('assistant-form').addEventListener('submit',assistant);
      const agentStatus=await (await fetch('/api/assistant/status')).json();if(agentStatus.mode==='local_llm')$('assistant-mode').textContent='Local AI configured: '+agentStatus.local_model+'. Responses are grounded in map context.';
      const dock=document.querySelector('.scenario-dock');const legendPanel=document.querySelector('.legend-panel');const phone=matchMedia('(max-width:720px)').matches;dock.hidden=phone;$('toggle-explore').setAttribute('aria-expanded',String(!phone));legendPanel.classList.add('compact');
      $('toggle-explore').addEventListener('click',()=>{const visible=dock.hidden;dock.hidden=!visible;$('toggle-explore').setAttribute('aria-expanded',String(visible));if(visible){closePanel();if(matchMedia('(max-width:720px)').matches){legendPanel.classList.remove('expanded');$('toggle-legend').setAttribute('aria-expanded','false');}}});$('toggle-legend').addEventListener('click',()=>{const expanded=legendPanel.classList.toggle('expanded');if(expanded&&matchMedia('(max-width:720px)').matches){dock.hidden=true;$('toggle-explore').setAttribute('aria-expanded','false');}$('toggle-legend').setAttribute('aria-expanded',String(expanded));});
      await update(true);
    }catch(e){error(e.message);state('Data unavailable');}
  }
  init();
})();
