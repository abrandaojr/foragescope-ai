'use strict';
(() => {
  const $ = id => document.getElementById(id);
  let catalog, meta, map, overlay, referenceMap, referenceOverlay, outline;
  let current=null, baseline=null, comparing=false, bounds=null, drawing=false, firstCorner=null;
  let followZoom=false,zoomTimer,territory=null;
  let step=1,changes=null,pinned=false,source=null,marker=null,spotlight=null,highlight=true,base,referenceBase,referenceTerritory=null;
  const START={rain_multiplier:1,ph_shift:0,drainage:'well',fertility:'medium',dry_months:''};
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
    focusReturn=document.activeElement;panel=name;
    const titles={layers:'Layers',scenario:'Drainage, fertility, dry season',photos:'The four grasses',sources:'Sources and limits',reports:'Reports',assistant:'Ask Sprout',about:'About and method',more:'Menu'};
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
    if(mode==='pasture')entries=[['Cultivated grassland',catalog.pasture_colors.cultivated],['Natural grassland',catalog.pasture_colors.natural]];
    else if(mode==='rain')entries=[['<1,000 mm',c.excluded],['1,000–<2,000 mm',catalog.map_colors.muted],['≥2,000 mm',catalog.map_colors.forest]];
    else if(mode==='ph')entries=[['pH <5.5',catalog.colors[1]],['5.5–7',catalog.map_colors.forest],['>7',catalog.colors[2]]];
    else if(mode==='best'&&[2,3].includes(step))entries=[];
    else if(mode==='species')entries=[['Within the main range',catalog.map_colors.forest],['Fits with a caveat',catalog.colors[1]],['Partly in range',catalog.colors[2]],['Evidence gap',catalog.colors[7]],['Outside the range',c.none],['Not in the selection',c.excluded]];
    else if(mode==='limiting'){
      const present=new Set(features.filter(f=>f.properties.eligible).map(f=>f.properties.limiting?.[$('map-species').value]));
      entries=[...present].filter(Boolean).map(key=>[key,limitingColor(key)]);entries.push(['Not in the selection',c.excluded]);
    }else{
      const present=new Set(features.filter(f=>f.properties.eligible).map(f=>f.properties.best.length>1?'tie':f.properties.best[0]||'none'));
      entries=catalog.profiles.filter(p=>present.has(p.id)).map(p=>[p.common,c[p.id]]);
      if(present.has('tie'))entries.push(['Tie',c.tie]);if(present.has('none'))entries.push(['No grass fits',c.none]);
    }
    if(current?.missing_features?.length)entries.push(['No complete data',catalog.map_colors.light]);
    $('map-legend').replaceChildren(...entries.map(([label,fill])=>{const e=node('span',undefined,'legend-item'),s=node('span',undefined,'swatch');s.style.backgroundColor=fill;e.append(s,node('span',label));return e;}));
    if(current)$('map-caption').textContent='Cells of '+current.resolution_km+' km, '+format(current.summary.no_data)+' without complete data';
    const one=common($('map-species').value);$('legend-title').textContent=({pasture:'Grassland',best:'Leading grass',rain:'Annual rainfall',ph:'Soil pH',species:'Fit of '+one,limiting:'Limiting factor, '+one})[mode];
    $('species-control').hidden=!['species','limiting'].includes(mode);
  }
  function layer(data,target,interactive){return L.geoJSON({type:'FeatureCollection',features:[...data.features,...(data.missing_features||[])]},{bubblingMouseEvents:false,renderer:L.canvas({padding:.2}),style:f=>cellStyle(f.properties,data.resolution_km),onEachFeature:(feature,shape)=>{if(interactive)shape.on('click',event=>{if(event.originalEvent)L.DomEvent.stopPropagation(event.originalEvent);if(drawing)drawPoint(event.latlng);else if(!openCountry(event.latlng))inspect(feature);});}}).addTo(target);}
  function syncReference(){if(referenceMap&&comparing)referenceMap.setView(map.getCenter(),map.getZoom(),{animate:false});}
  // The selected country stays white and its neighbors turn gray.
  const baseStyle=()=>current?.outline?{color:catalog.map_colors.white,weight:1,fillColor:'#eceeea',fillOpacity:1}:{color:catalog.map_colors.muted,weight:.6,fillColor:catalog.map_colors.white,fillOpacity:1};
  const outlineLayer=target=>L.geoJSON(current.outline,{interactive:false,style:{color:catalog.map_colors.ink,weight:1.5,fillColor:catalog.map_colors.white,fillOpacity:1}}).addTo(target);
  function redraw(){
    for(const old of [overlay,territory,referenceOverlay,referenceTerritory])if(old)old.remove();territory=referenceTerritory=null;
    base.setStyle(baseStyle());if(current?.outline)territory=outlineLayer(map);if(current)overlay=layer(current,map,true);
    if(comparing&&baseline&&referenceMap){referenceBase.setStyle(baseStyle());if(current?.outline)referenceTerritory=outlineLayer(referenceMap);referenceOverlay=layer(baseline,referenceMap,false);}
    legend();
  }
  function compare(){
    if(!baseline)return;comparing=!comparing;$('reference-map').hidden=!comparing;$('compare-labels').hidden=!comparing;$('swipe-control').hidden=!comparing;$('map-compare').setAttribute('aria-pressed',String(comparing));if(comparing)spotlight=null;
    if(comparing&&!referenceMap){referenceMap=L.map('reference-map',{preferCanvas:true,zoomControl:false,attributionControl:false,dragging:false,scrollWheelZoom:false,doubleClickZoom:false,keyboard:false,touchZoom:false,boxZoom:false,minZoom:0,zoomSnap:.25,maxZoom:12});referenceBase=L.geoJSON(meta.boundaries,{filter:f=>f.properties.code!=='ATA',style:baseStyle()}).addTo(referenceMap);}
    if(comparing){referenceMap.invalidateSize();syncReference();setSwipe();}redraw();
  }
  function setSwipe(){
    // The slider spans the map, so its 44 px thumb marks the divider exactly.
    const width=map.getContainer().clientWidth,x=22+Number($('map-swipe').value)/100*(width-44);
    $('reference-map').style.clipPath='inset(0 '+(width-x)+'px 0 0)';$('swipe-control').style.setProperty('--divider',x+'px');$('compare-labels').style.setProperty('--divider',x+'px');
  }
  function changeSummary(){
    changes=null;if(baseline&&current&&baseline!==current){
      const before=new Map(baseline.features.map(f=>[f.properties.id,f.properties]));changes={both:0,masked:0,ids:new Set()};
      for(const f of current.features){const p=f.properties,b=before.get(p.id);if(!b)continue;if(p.eligible!==b.eligible)changes.masked++;if(!p.eligible||!b.eligible)continue;changes.both++;if(p.best.join()!==b.best.join())changes.ids.add(p.id);}
    }
  }
  // The story has an opening (step 1) and three parts: best match, what if and why.
  const place=()=>$('map-country').value==='WORLD'?'World':$('map-admin1').value?$('map-admin1').selectedOptions[0].textContent:$('map-country').selectedOptions[0].textContent;
  const ground=()=>({cultivated:'cultivated grassland',natural:'natural grassland',both:'grassland',all:'land'})[$('map-pasture').value];
  const signed=(n,unit='')=>(n>0?'+':n<0?'−':'')+format(Math.abs(n))+unit;
  const names=list=>list.map(common).join(' and ');
  function action(text,run,cls){const b=node('button',text,cls);b.type='button';b.addEventListener('click',run);return b;}
  function hero(id){
    if($('hero-photo').dataset.id===id)return;const photo=catalog.photos.find(p=>p.id===id);if(!photo)return;
    $('hero-photo').dataset.id=id;$('hero-photo').src='photo/'+id+'.jpg';$('hero-credit').replaceChildren(node('span',common(id)+(id==='humidicola'?', herbarium specimen. ':'. ')+photo.author+', '),sourceLink(photo.license,photo.license_url));
  }
  function conditions(){
    const rain=Number($('map-rain-change').value),ph=Number($('map-ph-change').value),parts=[rain?'Rainfall '+signed(rain,'%'):'2022 rainfall',ph?'soil pH '+signed(ph):'mapped soil pH'];
    for(const [id,key,label] of [['map-drainage','drainage',''],['map-fertility','fertility',' fertility']])if($(id).value!==START[key])parts.push($(id).selectedOptions[0].textContent.toLowerCase()+label);
    if($('map-dry').value!=='')parts.push('dry season of '+$('map-dry').value+' months');return parts.join(', ');
  }
  function groups(){
    const now=current.summary.best_counts,old=step===3&&changes?baseline.summary.best_counts:null;
    return [...catalog.profiles.map(p=>[p.id,p.common]),['tie','Tie'],['none','No grass fits']].map(([key,label])=>({key,label,now:now[key]||0,old:old?old[key]||0:null})).filter(r=>r.now||r.old).sort((a,b)=>b.now-a.now);
  }
  function ties(){
    const count={};for(const f of current.features)if(f.properties.eligible&&f.properties.best.length>1){const k=names([...f.properties.best].sort());count[k]=(count[k]||0)+1;}
    const list=Object.entries(count).sort((a,b)=>b[1]-a[1]);return list.length?(list.length>1?'Mostly ':'')+list[0][0]:'';
  }
  function matchRows(){
    const total=current.summary.candidate_cells,c=colors(),list=groups();
    $('stack').replaceChildren(...list.filter(r=>r.now).map(r=>{const s=node('i');s.style.flexGrow=r.now;s.style.backgroundColor=c[r.key];return s;}));
    $('rows').replaceChildren(...list.map(r=>{
      const b=node('button',undefined,'row'),mark=node('span',undefined,'swatch'),label=node('span',undefined,'row-label');b.type='button';mark.style.backgroundColor=c[r.key];
      label.append(node('strong',r.label));if(r.key==='tie'&&ties())label.append(node('span',ties()));
      b.setAttribute('aria-pressed',String(spotlight===r.key));b.title='Show only these cells on the map';
      b.append(mark,label,node('span',r.old!==null&&r.old!==r.now?format(r.old)+' → '+format(r.now):format(r.now),'row-count'),node('span',Math.round(100*r.now/total)+'%','row-share'));
      b.addEventListener('click',()=>{spotlight=spotlight===r.key?null:r.key;paint();story();});return b;}));
  }
  function story(){
    const world=$('map-country').value==='WORLD',opening=step===1;
    document.body.dataset.view=opening?'opening':'story';document.body.dataset.step=step;
    document.querySelectorAll('.chapters button').forEach(b=>b.setAttribute('aria-current',Number(b.dataset.step)===step?'step':'false'));
    document.querySelectorAll('[data-for]').forEach(e=>e.hidden=Number(e.dataset.for)!==step);
    for(const id of ['stack','rows','chapter-actions','map-cell'])$(id).replaceChildren();$('lead').textContent='';$('note').textContent='';$('change-tools').hidden=true;
    $('map-country').options[0].textContent=opening?'Choose a country':'World';$('place-name').textContent=place();$('rain-change-value').textContent=signed(Number($('map-rain-change').value),'%');$('ph-change-value').textContent=signed(Number($('map-ph-change').value));
    document.querySelectorAll('[data-rain]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.rain===$('map-rain-change').value)));
    if(opening){hero('brizantha');$('headline').textContent='Which forage grass fits the rain and the soil?';$('conditions').textContent='ForageScope compares each map cell with the published growing ranges of four tropical grasses.';return;}
    $('conditions').textContent=conditions();const next=$('next');next.hidden=false;
    if(!current){$('headline').textContent=$('error').hidden?'Loading the map…':'The map could not be updated';next.hidden=true;return;}
    const s=current.summary,total=format(s.candidate_cells);
    if(!s.candidate_cells){
      next.hidden=true;document.querySelectorAll('[data-for]').forEach(e=>e.hidden=true);
      $('headline').textContent=!s.cells?'No complete data for '+place():'No '+ground()+' in the selection';
      $('lead').textContent=!s.cells?'No cell has rainfall, soil pH and land cover together. The rainfall source covers 50° S to 50° N.':'None of the '+format(s.cells)+' cells with data is '+ground()+' that passes the filters.';
      if(s.cells&&$('map-pasture').value==='cultivated')$('chapter-actions').append(action('Include natural grassland',()=>{$('map-pasture').value='both';update();},'primary'));
      $('chapter-actions').append(action('Choose another country',home));return;
    }
    if(step===2){
      const top=groups()[0],key=top.key==='tie'?current.features.find(f=>f.properties.best.length>1).properties.best[0]:top.key;hero(key==='none'?'brizantha':key);
      $('headline').textContent=(top.key==='tie'?'Two or more grasses tie in ':top.key==='none'?'No grass fits ':top.label+' leads in ')+format(top.now)+' of '+total+' cells';
      $('lead').textContent='Each cell is '+current.resolution_km+' km wide and classed as '+ground()+'. Select a row to see where it is.';matchRows();
      $('note').textContent='Sources: CHIRPS 2022 rainfall, SoilGrids pH, GPW grassland. Drainage and fertility are assumptions, not mapped data.';next.textContent='What if it rains less?';
    }else if(step===3){
      next.textContent='Why does each grass fit?';$('change-tools').hidden=!changes;
      if(!changes){$('headline').textContent='What if the rain changes?';$('lead').textContent='Choose a rainfall change. The map highlights the cells where the leading grass changes.';}
      else{
        const n=changes.ids.size;$('headline').textContent=n?format(n)+' of '+format(changes.both)+' cells change their leading grass':'No cell changes its leading grass';matchRows();
        $('only-changes').setAttribute('aria-pressed',String(highlight));$('map-compare').setAttribute('aria-pressed',String(comparing));
        $('note').textContent=(pinned?'Counted from the starting point you saved.':'Counted from 2022 rainfall and mapped soil pH.')+(changes.masked?' '+format(changes.masked)+' cells enter or leave the selection and are not compared.':'');
      }
    }else{next.textContent='Choose another country';reasons();}
  }
  const cellById=id=>current&&[...current.features,...current.missing_features].find(f=>f.properties.id===id);
  function sampleCell(){const list=current.features.filter(f=>f.properties.eligible),fit=list.filter(f=>f.properties.best.length),all=fit.length?fit:list;return all[Math.floor(all.length/2)];}
  // One row per grass: the published range as a bar, the cell value as a line across the rows.
  function rangeChart(title,key,value,unit,ticks){
    if(key==='rain')value=Math.round(value);
    const box=node('section',undefined,'ranges'),low=ticks[0],high=Math.max(ticks.at(-1),value),x=v=>100*(v-low)/(high-low);
    box.append(node('h2',title));const plot=node('div',undefined,'plot');plot.style.setProperty('--x',x(value)/100);
    plot.append(node('span','This cell, '+format(value)+unit,'cell-value'+(x(value)>60?' left':'')));
    for(const p of catalog.profiles){
      const rule=p[key],range=rule?.range,row=node('div',undefined,'range-row'),track=node('span',undefined,'range-track');
      const verdict=!range?'No published range':value<range[0]?format(range[0]-value)+unit+(key==='rain'?' too dry':' too acidic'):value>range[1]?format(value-range[1])+unit+(key==='rain'?' too wet':' too alkaline'):'In range';
      if(range){const bar=node('i');bar.style.left=x(range[0])+'%';bar.style.width=x(range[1])-x(range[0])+'%';bar.style.backgroundColor=colors()[p.id];track.append(bar);track.title=format(range[0])+' to '+format(range[1])+unit;}
      const label=node('span',undefined,'range-label');label.append(node('strong',p.common),node('span',verdict,verdict==='In range'?'yes':'no'));row.append(label,track);plot.append(row);
    }
    const axis=node('div',undefined,'range-axis');axis.setAttribute('aria-hidden','true');for(const t of ticks){const s=node('span',format(t));s.style.left=x(t)+'%';axis.append(s);}plot.append(axis);box.append(plot);return box;
  }
  async function reasons(){
    const feature=cellById(selected)||sampleCell(),p=feature.properties,target=$('map-cell');selected=p.id;
    if(marker)marker.remove();marker=L.layerGroup([L.geoJSON(feature,{interactive:false,style:{color:catalog.map_colors.ink,weight:2,fill:false}}),L.circleMarker(L.geoJSON(feature).getBounds().getCenter(),{radius:16,interactive:false,color:catalog.map_colors.ink,weight:3,fill:false})]).addTo(map);
    if(p.missing){$('headline').textContent='This cell has incomplete data';$('lead').textContent='Missing: '+p.reason.join(', ')+'. Select another cell on the map.';return;}
    if(p.best.length)hero(p.best[0]);
    $('headline').textContent=!p.eligible?'This cell is outside the selection':!p.best.length?'No grass fits this cell':names(p.best)+(p.best.length>1?' tie in this cell':' leads in this cell');
    $('lead').textContent='Select any other cell on the map. The weakest factor decides whether a grass fits.';
    const cards=node('section',undefined,'factors');
    target.replaceChildren(rangeChart('Rainfall, mm per year','rain',p.scenario_rain,' mm',[0,1000,2000,3000,4000]),rangeChart('Soil pH','ph',p.scenario_ph,'',[3,4,5,6,7,8,9]),cards);
    try{const data=await api('/api/evaluate',p.environment);if(selected!==p.id||step!==4||!cards.isConnected)return;cards.append(node('h2','Every factor and its source'),...data.profiles.map(resultCard));}catch(e){error(e.message);}
  }
  function inspect(feature){selected=feature.properties.id;goStep(4);}
  function goStep(next,move=false){
    const before=step;step=next;spotlight=null;if(comparing&&step!==3)compare();if(marker&&step!==4){marker.remove();marker=null;}
    const mode=step===1?'pasture':'best';if(before!==step&&$('map-layer').value!==mode)$('map-layer').value=mode;
    story();if((before===1)!==(step===1))map.invalidateSize({pan:false});paint();legend();
    if(before!==step)$('story').scrollTop=0;if(move)$('headline').focus({preventScroll:true});
  }
  function home(){followZoom=false;closePanel();setCountry('WORLD',true);$('headline').focus({preventScroll:true});}
  // Dim the cells outside the row or the changes the reader is looking at.
  function faded(p){
    if(p.missing||!p.eligible||$('map-layer').value!=='best')return false;
    if(spotlight)return (p.best.length>1?'tie':p.best[0]||'none')!==spotlight;
    return step===3&&!!changes&&highlight&&!comparing&&!changes.ids.has(p.id);
  }
  const cellStyle=(p,resolution)=>{const empty=!p.missing&&!p.eligible&&['best','species','limiting'].includes($('map-layer').value),other=$('map-layer').value==='pasture'&&!p.missing&&![1,2].includes(p.pasture);return {fillColor:p.missing?catalog.map_colors.light:color(p),fillOpacity:empty||other?0:faded(p)?.16:p.missing?.75:1,color:catalog.map_colors.white,weight:resolution>25&&!p.missing&&!empty&&!other?.6:0};};
  function paint(){if(overlay&&current)overlay.setStyle(f=>cellStyle(f.properties,current.resolution_km));}
  function clearReference(){if(comparing)compare();baseline=null;pinned=false;changeSummary();}
  // Unless the user saved a starting point, changes are counted from the source conditions.
  async function startingPoint(settings,data){
    if(pinned)return baseline;
    const start={...settings,...START},key=JSON.stringify(start);
    if(key===JSON.stringify(settings)){source={key,data};return null;}
    if(source?.key!==key)source={key,data:await api('/api/spatial/evaluate',start)};
    return source.data;
  }
  async function update(zoom=false){
    const token=++revision;error('');state('Updating…');$('map-download').disabled=true;$('map-reference').disabled=true;
    try{
      const settings=params(),data=await api('/api/spatial/evaluate',settings);if(token!==revision)return;
      const reference=await startingPoint(settings,data);if(token!==revision)return;if(!reference&&comparing)compare();baseline=reference;current=data;changeSummary();redraw();story();$('map-download').disabled=false;$('map-reference').disabled=false;state('');
      $('map-summary').replaceChildren(node('p',format(data.summary.cells)+' complete cells; '+format(data.summary.no_data)+' missing essential inputs. Counts do not represent hectares.'));
      if(zoom){const b=data.bounds,world=$('map-country').value==='WORLD';map.fitBounds([[world?-56:b[1],b[0]],[world?78:b[3],b[2]]],{paddingTopLeft:[20,64],paddingBottomRight:[20,world?(matchMedia('(max-width:900px)').matches?84:40):84],maxZoom:8});}
    }catch(e){if(token!==revision)return;current=null;if(comparing)compare();if(overlay)overlay.remove();changeSummary();error(e.message);state('');story();}
  }
  // The world opens at 250 km; each country uses the finest grid that still redraws quickly.
  const finestGrid=code=>meta.countries.find(c=>c.code===code)?.finest_km||250;
  function setCountry(code,fit){
    $('map-country').value=code;$('map-admin1').value='';loadUnits().catch(e=>error(e.message));bounds=null;if(outline)outline.remove();$('map-clear-area').hidden=true;clearReference();selected=null;current=null;if(overlay)overlay.remove();overlay=null;if(territory)territory.remove();territory=null;history.replaceState(null,'',code==='WORLD'?location.pathname+location.search:'#'+code);
    $('map-resolution').value=String(finestGrid(code));if(code==='WORLD')goStep(1);else if(step===1)goStep(2);return update(fit);
  }
  function inside(point,ring){let hit=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const [x,y]=ring[i],[u,v]=ring[j];if(y>point.lat!==v>point.lat&&point.lng<(u-x)*(point.lat-y)/(v-y)+x)hit=!hit;}return hit;}
  function countryAt(point){return meta.boundaries.features.find(f=>f.properties.code!=='ATA'&&(f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.coordinates).some(p=>inside(point,p[0])));}
  function followView(){
    // Never discard a saved reference, a drawn area, an administrative unit or an explicit country choice.
    const code=$('map-country').value;
    if(pinned||bounds||drawing||$('map-admin1').value||code!=='WORLD'&&!followZoom)return;
    const zoom=map.getZoom(),found=zoom>=3.5&&countryAt(map.getCenter());
    if(found&&found.properties.code!==code){
      const b=L.geoJSON(found).getBounds(),a=map.latLngToContainerPoint(b.getNorthWest()),z=map.latLngToContainerPoint(b.getSouthEast()),size=map.getSize();
      if(Math.max((z.x-a.x)/size.x,(z.y-a.y)/size.y)>=.3){followZoom=true;setCountry(found.properties.code,false);}
    }else if(followZoom&&zoom<3){followZoom=false;setCountry('WORLD',false);}
  }
  // On the world map a click opens the country, which has a finer grid.
  function openCountry(point){
    if($('map-country').value!=='WORLD')return false;
    const code=countryAt(point)?.properties.code;if(!meta.countries.some(c=>c.code===code))return false;
    followZoom=false;setCountry(code,true);return true;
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
    const labels=node('span');labels.append(node('strong',profile.common));const fit=profile.rank===2?'Within the main range':profile.rank===1?'Fits with a caveat':profile.rank===0?'Partly in range':profile.rank===null?'Evidence gap':'Outside the range';const cause=profile.rank===2||profile.rank===null?'':': '+profile.factors.filter(f=>f.grade===profile.rank).map(f=>f.factor==='pH'?'pH':f.factor.toLowerCase()).join(', ');const short=(profile.winner?'Leads. ':'')+fit+cause;labels.append(node('span',short,profile.winner?'winner-label':'class-label'));s.append(labels);d.append(s,node('p',profile.name));
    for(const f of profile.factors){const row=node('div',undefined,'factor-row');row.append(node('strong',f.factor),node('span',f.reason));d.append(row);}
    d.append(sourceLink('Species factsheet',profile.source),node('p',profile.notes));
    const research=catalog.evidence?.profiles?.[profile.id]||[];
    if(research.length){const studies=node('details');studies.append(node('summary','Scientific evidence'));for(const study of research)studies.append(sourceLink(study.citation,study.url),node('p',study.trait),node('p',study.interpretation));d.append(studies);}
    const germ=node('details');germ.append(node('summary','Germplasm and evidence'),node('p','Public resources. Accessions and trials are not yet linked to this profile.'),sourceLink('Future Seeds', 'https://alliancebioversityciat.org/future-seeds'),node('br'),sourceLink('ILRI Forage Genebank','https://www.ilri.org/research/facilities/ilri-genebank'));d.append(germ);if(photo)d.append(photoCredits(photo));return d;
  }
  function gallery(){for(const p of catalog.profiles){const photo=catalog.photos.find(x=>x.id===p.id);if(!photo)continue;const entry=node('article',undefined,'photo-entry');entry.id='grass-'+p.id;const button=node('button'),img=node('img');button.type='button';button.title='Map '+p.name+'';img.src='photo/'+p.id+'.jpg';img.alt=p.name+'. '+photo.note;img.loading='lazy';button.append(img);const facts=node('p',format(p.rain.range[0])+' to '+format(p.rain.range[1])+' mm of rain a year. '+(p.ph?'Soil pH '+format(p.ph.range[0])+' to '+format(p.ph.range[1])+'.':'The source gives no pH range, so this grass never leads.'),'facts');button.addEventListener('click',()=>{$('map-species').value=p.id;if(step===1)goStep(2);$('map-layer').value='species';paint();legend();closePanel();});entry.append(button,node('h2',p.common),node('p',p.name,'latin'),facts);const credit=node('details');credit.append(node('summary','Photo and identification'),node('p',photo.note),photoCredits(photo));entry.append(credit);$('photo-gallery').append(entry);}}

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
          goStep(3);await update();
        }else if(action.type==='reference'){$('map-reference').click();}
        else if(action.type==='compare'){if(baseline)compare();else $('assistant-history').append(node('p','Change rainfall or pH first. The comparison needs two different maps.'));}
        else if(action.type==='report'){$('report-scope').value=action.scope;await report();$('assistant-history').append(node('p',$('report-status').textContent));}
      }
      $('assistant-message').value='';
    }catch(e){$('assistant-history').append(node('p',e.message));}finally{$('assistant-send').disabled=false;}
  }

  async function init(){
    try{
      const [a,b]=await Promise.all([fetch('/api/catalog'),fetch('/api/spatial/init')]);catalog=await a.json();meta=await b.json();if(!a.ok||!b.ok)throw Error(meta.error||'Data unavailable');
      map=L.map('map',{preferCanvas:true,zoomControl:false,minZoom:0,zoomSnap:.25,maxZoom:12,worldCopyJump:false,attributionControl:true}).setView([0,0],2);window.localForageMap=map;L.control.zoom({position:'bottomright'}).addTo(map);L.control.scale({imperial:false,position:'bottomleft'}).addTo(map);map.attributionControl.setPrefix(false);map.attributionControl.addAttribution('Natural Earth · CHIRPS · SoilGrids · GPW');base=L.geoJSON(meta.boundaries,{filter:f=>f.properties.code!=='ATA',style:baseStyle()}).addTo(map);
      $('map-country').replaceChildren();const world=node('option','World');world.value='WORLD';$('map-country').append(world);meta.countries.sort((a,b)=>a.name_en.localeCompare(b.name_en,'en-US')).forEach(c=>{const o=node('option',c.name_en);o.value=c.code;$('map-country').append(o);});$('map-country').value='WORLD';
      catalog.profiles.forEach(p=>{const o=node('option',p.common);o.value=p.id;$('map-species').append(o);});
      for(const [key,choices,value] of [['map-drainage',catalog.drainage_options,'well'],['map-fertility',catalog.fertility_options,'medium']]){for(const [v,label] of Object.entries(choices)){const o=node('option',label);o.value=v;$(key).append(o);}$(key).value=value;}
      for(const source of meta.sources){const p=node('p');p.append(sourceLink(source.label,source.url));$('spatial-sources').append(p);}gallery();legend();
      document.querySelectorAll('[data-panel]').forEach(button=>button.addEventListener('click',()=>openPanel(button.dataset.panel)));$('drawer-close').addEventListener('click',closePanel);document.addEventListener('keydown',event=>{if(event.key==='Escape'){closePanel();drawing=false;firstCorner=null;$('map-draw').setAttribute('aria-pressed','false');map.getContainer().style.cursor='';state('');}});
      $('map-country').addEventListener('change',()=>{followZoom=false;closePanel();setCountry($('map-country').value,true);});
      map.on('moveend',()=>{clearTimeout(zoomTimer);zoomTimer=setTimeout(followView,350);});
      for(const key of ['map-layer','map-species'])$(key).addEventListener('change',redraw);
      for(const key of ['map-pasture','map-resolution','map-rain-min','map-rain-max','map-ph-min','map-ph-max'])$(key).addEventListener('change',()=>{if(key==='map-resolution')clearReference();schedule();});
      for(const key of ['map-rain-change','map-ph-change','map-drainage','map-fertility','map-dry'])$(key).addEventListener('input',()=>{if(key==='map-rain-change')$('rain-change-value').textContent=signed(Number($(key).value),'%');if(key==='map-ph-change')$('ph-change-value').textContent=signed(Number($(key).value));if($('map-layer').value==='pasture')$('map-layer').value='best';schedule();});
      document.querySelectorAll('.apply').forEach(b=>b.addEventListener('click',()=>{clearTimeout(timer);closePanel();update();}));
      $('map-reference').addEventListener('click',()=>{if(!current)return;baseline=current;pinned=true;if(comparing)compare();changeSummary();story();paint();state('Starting point saved');if(panel==='scenario')closePanel();});$('map-compare').addEventListener('click',compare);$('map-swipe').addEventListener('input',setSwipe);map.on('move',syncReference);map.on('resize',()=>{if(comparing){referenceMap.invalidateSize();syncReference();setSwipe();}});
      $('dock-reset').addEventListener('click',()=>{clearReference();$('map-drainage').value=START.drainage;$('map-fertility').value=START.fertility;$('map-dry').value='';$('map-rain-change').value=0;$('map-ph-change').value=0;$('rain-change-value').textContent='0%';$('ph-change-value').textContent='0';clearTimeout(timer);update();});
      $('map-draw').addEventListener('click',()=>{closePanel();drawing=!drawing;firstCorner=null;$('map-draw').setAttribute('aria-pressed',String(drawing));map.getContainer().style.cursor=drawing?'crosshair':'';state(drawing?'Select two opposite corners':'');});map.on('click',e=>{if(drawing)drawPoint(e.latlng);else openCountry(e.latlng);});
      $('map-clear-area').addEventListener('click',()=>{bounds=null;if(outline)outline.remove();$('map-clear-area').hidden=true;clearReference();update(true);});
      $('map-download').addEventListener('click',()=>{if(current)download('foragescope_scenario.geojson',{...current,source_metadata:meta.sources,reference:baseline});});
      $('map-admin1').addEventListener('change',()=>{bounds=null;if(outline)outline.remove();$('map-clear-area').hidden=true;clearReference();if($('map-admin1').value)$('map-resolution').value='10';else $('map-resolution').value=String(finestGrid($('map-country').value));update(true);});$('report-download').addEventListener('click',report);$('assistant-form').addEventListener('submit',assistant);
      document.querySelectorAll('.chapters button').forEach(b=>b.addEventListener('click',()=>goStep(Number(b.dataset.step),true)));$('next').addEventListener('click',()=>step<4?goStep(step+1,true):home());$('home').addEventListener('click',home);$('open-world').addEventListener('click',()=>goStep(2,true));$('open-example').addEventListener('click',()=>{followZoom=false;setCountry('KEN',true);});$('only-changes').addEventListener('click',()=>{highlight=!highlight;spotlight=null;paint();story();});
      for(const p of catalog.profiles){const b=action('',()=>{openPanel('photos');document.getElementById('grass-'+p.id).scrollIntoView();}),img=node('img');img.src='photo/'+p.id+'.jpg';img.alt='';b.append(img,node('strong',p.common),node('span',format(p.rain.range[0])+' to '+format(p.rain.range[1])+' mm/year'));$('grass-strip').append(b);}
      document.querySelectorAll('[data-rain]').forEach(b=>b.addEventListener('click',()=>{const s=$('map-rain-change');s.value=b.dataset.rain;s.dispatchEvent(new Event('input'));}));
      document.querySelectorAll('#assistant-examples button').forEach(b=>b.addEventListener('click',()=>{$('assistant-message').value=b.textContent;$('assistant-form').requestSubmit();}));
      if(matchMedia('(hover:hover)').matches){const tip=L.tooltip({direction:'top',offset:[0,-8]});let frame;map.on('mousemove',e=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{const at=$('map-country').value==='WORLD'&&!drawing&&countryAt(e.latlng),country=at&&meta.countries.find(c=>c.code===at.properties.code);if(country)tip.setLatLng(e.latlng).setContent('Open '+country.name_en).addTo(map);else tip.remove();});});map.on('mouseout',()=>{cancelAnimationFrame(frame);tip.remove();});}
      const agentStatus=await (await fetch('/api/assistant/status')).json();if(agentStatus.mode==='local_llm')$('assistant-mode').textContent='Local AI configured: '+agentStatus.local_model+'. Responses are grounded in map context.';
      
      const linked=location.hash.slice(1);if(meta.countries.some(c=>c.code===linked))await setCountry(linked,true);else{story();map.invalidateSize({pan:false});await update(true);}
    }catch(e){error(e.message);state('Data unavailable');}
  }
  init();
})();
