'use strict';
// Serverless edition: answers the application's API calls in the browser.
// The rules mirror codes/engine.py, codes/spatial.py and codes/assistant.py; tests/test_pages.py compares them.
(() => {
  const real=window.fetch.bind(window);
  let catalog;
  const areas=new Map();
  const VIGOR_RAIN_MM=1600;
  const LABELS={2:'Within main envelopes',1:'With caveats',0:'Partial overlap','-1':'Outside documented envelope'};
  const g=n=>n.toLocaleString('en-US',{maximumFractionDigits:3});
  // Python rounds exact halves to the even digit.
  const round=(x,d)=>{const m=10**d,y=x*m,f=Math.floor(y);return y-f===.5&&/^50*$/.test(x.toFixed(60).split('.')[1].slice(d))?(f%2?f+1:f)/m:Number(x.toFixed(d));};
  async function json(path){const r=await real(path);if(!r.ok)throw Error('Data file unavailable.');return r.json();}
  async function getCatalog(){return catalog||(catalog=await json('data/catalog.json'));}

  function number(value,name,low,high){
    if(value===null||value===undefined||value==='')return null;
    const n=Number(value);if(typeof value==='boolean'||Number.isNaN(n))throw Error(name+': enter a number.');
    if(!Number.isFinite(n)||n<low||n>high)throw Error(name+': value must be between '+low+' and '+high+'.');
    return n;
  }
  function validate(raw){
    const out={};
    for(const [k,l,a,b] of [['rain_min_mm','Minimum rainfall',0,12000],['rain_max_mm','Maximum rainfall',0,12000],['ph_min','Minimum pH',0,14],['ph_max','Maximum pH',0,14],['dry_months','Dry months',0,12]])out[k]=number(raw[k],l,a,b);
    for(const [a,b] of [['rain_min_mm','rain_max_mm'],['ph_min','ph_max']])if(out[a]!==null&&out[b]!==null&&out[a]>out[b])throw Error('The minimum must not exceed the maximum.');
    out.drainage=raw.drainage||'unknown';out.fertility=raw.fertility||'unknown';return out;
  }
  function interval(label,lo,hi,rule,unit){
    if(lo===null||hi===null)return {factor:label,grade:null,reason:'Environmental value not provided.'};
    if(!rule)return {factor:label,grade:null,reason:'No documented envelope has been adopted for this profile.'};
    const [a,b]=rule.range,p=rule.preferred,text=('Adopted envelope '+g(a)+'–'+g(b)+' '+unit).trimEnd()+'. ';let grade,msg;
    if(hi<a||lo>b){grade=-1;msg='No overlap.';}
    else if(lo<a||hi>b){grade=0;msg='Only part of the supplied interval is within the envelope.';}
    else if(p&&p.length&&!(p[0]<=lo&&hi<=p[1])){grade=1;msg='Within the broader envelope; partly or entirely outside the main envelope.';}
    else{grade=2;msg='The entire interval is within the adopted envelope.';}
    return {factor:label,grade,reason:text+msg};
  }
  function evaluate(raw){
    const env=validate(raw),results=[];
    for(const profile of catalog.profiles){
      const factors=[interval('Annual rainfall',env.rain_min_mm,env.rain_max_mm,profile.rain,'mm/year'),interval('pH',env.ph_min,env.ph_max,profile.ph,'')];
      for(const [key,label] of [['drainage','Drainage'],['fertility','Fertility']]){
        const grade=env[key]==='unknown'?null:profile[key].includes(env[key])?2:key==='drainage'?-1:1;
        factors.push({factor:label,grade,reason:grade===null?'Not provided.':grade===2?'Matches the adopted profile.':key==='fertility'?'Requires a management and fertility assessment.':'Outside the adopted drainage condition; verify cultivar-specific evidence.'});
      }
      const dry=env.dry_months;let grade=null,reason;
      if(dry===null)reason='Dry-season length not provided.';
      else if(profile.dry_max!==null&&profile.dry_max!==undefined){grade=dry<=profile.dry_max?2:-1;reason='Adopted screening limit: '+profile.dry_max+' dry months. This is not a physiological limit.';}
      else if(profile.id==='humidicola'){
        if(env.rain_min_mm===null)reason='Rainfall is needed to assess this dry-season caveat.';
        else{grade=dry>6&&env.rain_min_mm<VIGOR_RAIN_MM?1:2;reason='Reduced vigor when the dry season exceeds 6 months and rainfall is below 1,600 mm. No general survival limit is adopted.';}
      }else reason='No numerical dry-season limit has been adopted.';
      factors.push({factor:'Dry season',grade,reason,supplementary:true});
      const known=factors.map(f=>f.grade).filter(x=>x!==null),complete=factors.every(f=>f.supplementary||f.grade!==null);
      const worst=known.length?Math.min(...known):null;let status,rank;
      if(worst!==null&&worst<0){status=LABELS[-1];rank=-1;}else if(!complete){status='Insufficient evidence';rank=null;}else{status=LABELS[worst];rank=worst;}
      results.push({...profile,factors,status,rank,complete,winner:false});
    }
    const fit=results.filter(x=>x.complete&&x.rank!==null&&x.rank>=1),best=Math.max(...fit.map(x=>x.rank));
    for(const x of fit)x.winner=x.rank===best;
    const order=x=>x.rank===null?-.5:x.rank;
    results.sort((a,b)=>order(b)-order(a)||(a.name<b.name?-1:a.name>b.name?1:0));
    return {environment:env,profiles:results,catalog_version:catalog.version};
  }
  function limitingFactor(profile){
    if(profile.rank===null)return 'Insufficient evidence';
    if(profile.rank===2)return 'No assessed constraint';
    const tied=profile.factors.filter(f=>f.grade===profile.rank);return tied.length===1?tied[0].factor:'Several factors';
  }

  const floats=text=>{const bin=atob(text),bytes=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);return new Float32Array(bytes.buffer);};
  async function area(code){
    if(!areas.has(code)){
      if(!/^[A-Z0-9]{3,5}$/.test(code))throw Error('Unknown country.');
      const d=await json('data/areas/'+code+'.json');d.rain=floats(d.rain);d.ph=floats(d.ph);
      const cell=key=>{const own=d.shapes[key];if(own)return own;const [r,c]=key.split('-').map(Number),[w,e]=d.lon[c],[n,s]=d.lat[r];return {type:'Polygon',coordinates:[[[e,s],[e,n],[w,n],[w,s],[e,s]]]};};
      d.geometry=d.cells.map(cell);d.gaps=d.missing.map(([key,reason])=>({type:'Feature',geometry:cell(key),properties:{id:'missing-'+key,missing:true,reason}}));
      if(areas.size>5)areas.delete(areas.keys().next().value);areas.set(code,d);
    }
    return areas.get(code);
  }
  async function analyze(raw){
    await getCatalog();const d=await area(raw.country);
    if(raw.bounds||raw.admin1)throw Error('Drawn areas and administrative units need the downloadable version.');
    const s=validate(raw),multiplier=number(raw.rain_multiplier,'Rainfall multiplier',.1,3),shift=number(raw.ph_shift,'pH change',-3,3);
    const features=[],gaps=[...d.gaps],classes=new Map(),counts={};let selected=0;
    const breaks=factor=>[...new Set([...(factor==='rain'?[VIGOR_RAIN_MM]:[]),...catalog.profiles.flatMap(p=>[...(p[factor]?.range||[]),...(p[factor]?.preferred||[])])])];
    const rainBreaks=breaks('rain'),phBreaks=breaks('ph'),position=(list,x)=>list.reduce((n,v)=>n+(v<x?2:v===x?1:0),0);
    for(let i=0;i<d.cells.length;i++){
      const key=d.cells[i],pasture=Number(d.pasture[i]),rain=d.rain[i],ph=d.ph[i],r=rain*multiplier,p=ph+shift;
      if(!(r>=0&&r<=12000&&p>=0&&p<=14)){gaps.push({type:'Feature',geometry:d.geometry[i],properties:{id:'invalid-'+key,missing:true,reason:['scenario values outside the supported range']}});continue;}
      const cover=raw.pasture==='all'||raw.pasture==='both'&&(pasture===1||pasture===2)||raw.pasture==='cultivated'&&pasture===1||raw.pasture==='natural'&&pasture===2;
      const eligible=cover&&(s.rain_min_mm===null||r>=s.rain_min_mm)&&(s.rain_max_mm===null||r<=s.rain_max_mm)&&(s.ph_min===null||p>=s.ph_min)&&(s.ph_max===null||p<=s.ph_max);
      const environment={name:'Cell '+key,rain_min_mm:r,rain_max_mm:r,ph_min:p,ph_max:p,dry_months:s.dry_months,drainage:s.drainage,fertility:s.fertility,source:'CHIRPS 2022 and SoilGrids; drainage, fertility and dry season are user assumptions',period:'2022 rainfall; reference soil'};
      const group=position(rainBreaks,r)+'|'+position(phBreaks,p);let c=classes.get(group);
      if(!c){const e=evaluate(environment);c={best:e.profiles.filter(x=>x.winner).map(x=>x.id),ranks:Object.fromEntries(e.profiles.map(x=>[x.id,x.rank])),limiting:Object.fromEntries(e.profiles.map(x=>[x.id,limitingFactor(x)]))};classes.set(group,c);}
      const best=eligible?c.best:[];
      if(eligible){selected++;const k=best.length>1?'tie':best[0]||'none';counts[k]=(counts[k]||0)+1;}
      features.push({type:'Feature',geometry:d.geometry[i],properties:{id:key,rain:round(rain,1),ph:round(ph,2),scenario_rain:round(r,1),scenario_ph:round(p,2),pasture,eligible,best,ranks:c.ranks,limiting:c.limiting,environment}});
    }
    return {type:'FeatureCollection',features,missing_features:gaps,summary:{cells:features.length,candidate_cells:selected,no_data:gaps.length,filtered:features.length-selected,best_counts:counts},settings:raw,resolution_km:d.resolution_km,crs:d.crs,bounds:d.bounds,outline:d.outline,assumptions:{drainage:s.drainage,fertility:s.fertility,dry_months:s.dry_months},catalog_version:catalog.version,limitation:d.limitation};
  }

  const DOWN=/\b(?:reduc\w*|reduz\w*|decreas\w*|lower\w*|less|drop\w*|cut\w*|drier|fewer|minus|declin\w*|fall|falls|menos|diminu\w*)\b/;
  const UP=/\b(?:increas\w*|rais\w*|more|add|adds|plus|higher|wetter|aument\w*|mais)\b/;
  const NUMBERS=/(?<![\w.])([+-]?\d+(?:[.,]\d+)?)\s*(%|percent\b|por cento\b|mm\b|millimet\w*|inch\w*)?/g;
  const PROMPTS={negated:w=>'No change was applied to '+w+'.',amount:(w,e)=>'State an amount for '+w+', for example “'+e+'.”',target:(w,e)=>'The control changes '+w+' relative to the source data; it cannot set a target level. Try “'+e+'.”',direction:(w,e)=>'Say whether '+w+' should increase or decrease, for example “'+e+'.”'};
  const signed=v=>(v>=0?'+':'')+Number(v.toPrecision(6));
  function change(clause){
    if(/\b(?:do not|don.?t|never|nao)\b/.test(clause))return [null,'negated'];
    const values=[...clause.matchAll(NUMBERS)];let down=DOWN.test(clause),up=UP.test(clause);
    if(/\bacidic\b/.test(clause)){down=true;up=false;}if(/\balkaline\b/.test(clause)){down=false;up=true;}
    if(!values.length)return [null,down||up?'amount':'none'];
    const raw=values[0][1],unit=values[0][2]||'';
    if(values.length>1||/\bto\s+[+-]?\d/.test(clause))return [null,down||up||/\b(?:set|change|make)\b/.test(clause)?'target':'none'];
    const value=Number(raw.replace(',','.'));
    if('+-'.includes(raw[0]))return [[value,unit],null];
    if(down===up)return [null,down||/\b(?:by|change|adjust|set)\b/.test(clause)?'direction':'none'];
    return [[down?-value:value,unit],null];
  }
  function interpret(prompt){
    const text=prompt.toLowerCase().replaceAll('−','-').replaceAll('’',"'").normalize('NFKD').replace(/[^\x00-\x7f]/g,''),actions=[],messages=[],set={};
    if(/\b(?:save|set|store|keep|use)\b[^.?!]*\b(?:reference|baseline)\b/.test(text)&&!/\b(?:do not|don.?t)\b/.test(text)){actions.push({type:'reference'});messages.push('Reference requested for scenario comparison.');}
    for(const clause of text.split(/\band\b|\bthen\b|;|,(?!\d)|[.?!](?!\d)/))for(const [key,pattern,what,example,low,high] of [['rain_percent',/\b(?:rain|rains|rainfall|precipitation|chuva|chuvas)\b/,'rainfall','reduce rainfall by 20%',-80,100],['ph_shift',/\bph\b/,'pH','increase pH by 0.5',-2,2]]){
      if(!pattern.test(clause))continue;
      const [result,reason]=change(clause);if(reason==='none')continue;
      if(reason){messages.push(PROMPTS[reason](what,example));continue;}
      const [value,unit]=result,rain=key==='rain_percent';
      if(rain&&/^(mm|millimet|inch)/.test(unit)){messages.push('Rainfall changes are percentages, not millimeters or inches. Try “reduce rainfall by 20%.”');continue;}
      if(!rain&&unit){messages.push('pH changes are pH units, not percentages. Try “increase pH by 0.5.”');continue;}
      if(value<low||value>high){messages.push('That change is outside the control range for '+what+', '+low+' to +'+high+(rain?'%':'')+'. No change was applied.');continue;}
      set[key]=value;messages.push(rain?'Scenario rainfall adjustment requested: '+signed(value)+'%.':'pH change requested: '+signed(value)+'. This is a sensitivity test, not a liming prescription.');
    }
    if(Object.keys(set).length){actions.push({type:'set',...set});messages.push('The map will be recalculated with other assumptions unchanged.');}
    if(/\b(?:e-?mail|send|share|publish)\b/.test(text))messages.push('This guide cannot send or publish anything.');
    else if(/\b(?:report|relatorio)\b/.test(text))messages.push('PDF reports need the downloadable version. Here, Download saves the map data.');
    if(/\bcompar/.test(text)){actions.push({type:'compare'});messages.push('Reference comparison requested. Save a reference before comparing scenarios.');}
    return {actions,messages};
  }
  async function respond(body){
    await getCatalog();const prompt=String(body.message||'').trim().slice(0,2000),context=body.context||{},{actions,messages}=interpret(prompt);
    if(!messages.length)messages.push('I cannot support that request with the available controls and sources. I can adjust rainfall and pH, save a reference and compare maps. Try “reduce rainfall by 20%.”','The current map has '+(context.summary?.candidate_cells??'an unreported number of')+' selected cells. Click a cell to inspect each forage and its source.');
    let evidence='Scientific interpretations use the documented catalog (Tropical Forages, tropicalforages.info). Select a cell to inspect the cited profile. Missing evidence does not support a planting recommendation.';
    if(context.cell?.environment){
      const leaders=evaluate(context.cell.environment).profiles.filter(p=>p.winner);
      evidence=leaders.length?'Selected cell as currently displayed: '+leaders.map(p=>p.name+' ('+p.status+'), source '+p.source).join('; ')+'. This describes the map before any change requested here. No yield or field recommendation is inferred.':'No leading complete match is supported by the current profile rules. Inspect the limiting factors and missing evidence. Rules: tropicalforages.info; catalog '+catalog.version+'.';
    }
    return {message:messages.join(' ')+' '+evidence,actions,mode:'guided_rules',model:null};
  }

  const reply=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
  window.fetch=async(path,options)=>{
    if(typeof path!=='string'||!path.startsWith('/api/'))return real(path,options);
    try{
      const body=options?.body?JSON.parse(options.body):null;
      if(path==='/api/catalog')return reply(await getCatalog());
      if(path==='/api/spatial/init')return reply(await json('data/init.json'));
      if(path==='/api/method')return reply(await json('data/method.json'));
      if(path.startsWith('/api/admin1'))return reply({units:[]});
      if(path==='/api/assistant/status')return reply({mode:'guided_rules',local_model:''});
      if(path==='/api/spatial/evaluate')return reply(await analyze(body));
      if(path==='/api/evaluate'){await getCatalog();return reply(evaluate(body));}
      if(path==='/api/assistant')return reply(await respond(body));
      return reply({error:'This function needs the downloadable version.'},404);
    }catch(e){return reply({error:e.message},400);}
  };
})();
