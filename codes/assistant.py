"""Bounded map actions with an optional, locally hosted language model."""
import json,os,re,unicodedata,urllib.request

def respond(body,catalog):
    prompt=str(body.get('message','')).strip()[:2000]
    if not prompt:raise ValueError('Enter a question.')
    context=body.get('context') or {}
    if not isinstance(context,dict):raise ValueError('Invalid map context.')
    mode=os.environ.get('FORAGESCOPE_LOCAL_MODEL','').strip()
    if mode:
        system=('You are the ForageScope scenario assistant. Answer in the user language. Use only the supplied map context. '
                'Do not invent crop yield, optimal cultivars, trial results or emissions factors. All outputs are provisional screening. '
                'Return JSON with message and actions. Allowed actions: {type:set,rain_percent:number between -80 and 100,ph_shift:number between -2 and 2}; '
                '{type:report,scope:country|admin1|cell}; {type:reference}; {type:compare}. Execute only explicit user requests. '
                'No external tools or commands. Distinguish source data from assumptions. Return an empty action list when the request cannot be supported.')
        payload={'model':mode,'stream':False,'format':'json','messages':[{'role':'system','content':system},{'role':'user','content':json.dumps({'request':prompt,'map':context},ensure_ascii=False)}],'options':{'temperature':0}}
        req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(req,timeout=60) as r:raw=json.load(r)
            answer=json.loads(raw['message']['content'])
            actions=validate_actions(answer.get('actions',[]))
            return {'message':describe_actions(actions)+' '+evidence_text(context,catalog),'actions':actions,'mode':'local_llm','model':mode}
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            return {'message':'The configured local model did not respond. No changes were applied. Try again or use the map controls.','actions':[],'mode':'local_llm_unavailable'}
    actions,messages=interpret(prompt)
    if not messages:
        summary=context.get('summary') or {}
        messages=['I cannot support that request with the available controls and sources. I can adjust rainfall and pH, save a reference, compare maps and request reports. Try “reduce rainfall by 20%.”',f"The current map has {summary.get('candidate_cells','an unreported number of')} selected cells. Click a cell to inspect each forage and its source."]
    return {'message':' '.join(messages)+' '+evidence_text(context,catalog),'actions':validate_actions(actions),'mode':'guided_rules','model':None}


RAIN=r'\b(?:rain|rains|rainfall|precipitation|chuva|chuvas)\b'
DOWN=r'\b(?:reduc\w*|reduz\w*|decreas\w*|lower\w*|less|drop\w*|cut\w*|drier|fewer|minus|declin\w*|fall|falls|menos|diminu\w*)\b'
UP=r'\b(?:increas\w*|rais\w*|more|add|adds|plus|higher|wetter|aument\w*|mais)\b'
NUMBER=r'(?<![\w.])([+-]?\d+(?:[.,]\d+)?)'


def signed_change(clause):
    """Return a signed amount and unit, or the reason why the clause is ambiguous."""
    if re.search(r'\b(?:do not|don.?t|never|nao)\b',clause):return None,'negated'
    values=re.findall(NUMBER+r'\s*(%|percent\b|por cento\b|mm\b|millimet\w*|inch\w*)?',clause)
    down,up=bool(re.search(DOWN,clause)),bool(re.search(UP,clause))
    if re.search(r'\bacidic\b',clause):down,up=True,False
    if re.search(r'\balkaline\b',clause):down,up=False,True
    if not values:return None,'amount' if down or up else 'none'
    raw,unit=values[0]
    # “To 800” names a target level; the controls accept only a change from the source data.
    if len(values)>1 or re.search(r'\bto\s+[+-]?\d',clause):return None,'target' if down or up or re.search(r'\b(?:set|change|make)\b',clause) else 'none'
    value=float(raw.replace(',','.'))
    if raw[0] in '+-':return (value,unit),None
    if down==up:return None,'direction' if down or re.search(r'\b(?:by|change|adjust|set)\b',clause) else 'none'
    return (-value if down else value,unit),None


PROMPTS={'negated':'No change was applied to {what}.','amount':'State an amount for {what}, for example “{example}.”','target':'The control changes {what} relative to the source data; it cannot set a target level. Try “{example}.”','direction':'Say whether {what} should increase or decrease, for example “{example}.”'}


def interpret(prompt):
    """Read one explicit instruction per clause; ambiguous wording changes nothing."""
    text=unicodedata.normalize('NFKD',prompt.lower().replace('−','-').replace('’',"'")).encode('ascii','ignore').decode()
    actions,messages,change=[],[],{}
    if re.search(r'\b(?:save|set|store|keep|use)\b[^.?!]*\b(?:reference|baseline)\b',text) and not re.search(r"\b(?:do not|don.?t)\b",text):
        actions.append({'type':'reference'});messages.append('Reference requested for scenario comparison.')
    for clause in re.split(r'\band\b|\bthen\b|;|,(?!\d)|[.?!](?!\d)',text):
        for key,pattern,what,example,limit in [('rain_percent',RAIN,'rainfall','reduce rainfall by 20%',(-80,100)),('ph_shift',r'\bph\b','pH','increase pH by 0.5',(-2,2))]:
            if not re.search(pattern,clause):continue
            result,reason=signed_change(clause)
            if reason=='none':continue
            if reason:messages.append(PROMPTS[reason].format(what=what,example=example));continue
            value,unit=result
            if key=='rain_percent' and unit.startswith(('mm','millimet','inch')):messages.append('Rainfall changes are percentages, not millimeters or inches. Try “reduce rainfall by 20%.”');continue
            if key=='ph_shift' and unit:messages.append('pH changes are pH units, not percentages. Try “increase pH by 0.5.”');continue
            if not limit[0]<=value<=limit[1]:messages.append(f"That change is outside the control range for {what}, {limit[0]} to +{limit[1]}{'%' if key=='rain_percent' else ''}. No change was applied.");continue
            change[key]=value
            messages.append(f'Scenario rainfall adjustment requested: {value:+g}%.' if key=='rain_percent' else f'pH change requested: {value:+g}. This is a sensitivity test, not a liming prescription.')
    if change:
        actions.append({'type':'set',**change});messages.append('The map will be recalculated with other assumptions unchanged.')
    asks_report=re.search(r'\b(?:generate|create|make|export|download|save|give|get|prepare|need|want|print|produce|run|gere|gerar|crie)\b[^.?!]*\b(?:report|relatorio)\b',text)
    if re.search(r'\b(?:e-?mail|send|share|publish)\b',text):
        messages.append('This guide cannot send or publish anything. Generate a PDF and share it yourself.')
    elif asks_report:
        scope='cell' if re.search(r'\b(?:cell|celula)\b',text) else 'admin1' if re.search(r'\b(?:state|province|county|region|district|estado|condado)\b',text) else 'country'
        actions.append({'type':'report','scope':scope});messages.append('A report was requested for the selected scope, preserving the scenario assumptions.')
    if re.search(r'\bcompar',text):
        actions.append({'type':'compare'});messages.append('Reference comparison requested. Save a reference before comparing scenarios.')
    return actions,messages


def validate_actions(actions):
    if not isinstance(actions,list):raise ValueError('Invalid actions.')
    safe=[]
    for a in actions[:5]:
        if not isinstance(a,dict):raise ValueError('Invalid action.')
        typ=a.get('type')
        if typ=='set':
            item={'type':'set'}
            for key,low,high in [('rain_percent',-80,100),('ph_shift',-2,2)]:
                if key in a:
                    value=float(a[key])
                    if not low<=value<=high:raise ValueError('Change outside the supported control range.')
                    item[key]=value
            if len(item)>1:safe.append(item)
        elif typ in ['reference','compare']:safe.append({'type':typ})
        elif typ=='report' and a.get('scope') in ['country','admin1','cell']:safe.append({'type':'report','scope':a['scope']})
        else:raise ValueError('Action not allowed.')
    return safe


def describe_actions(actions):
    if not actions:return 'The available evidence does not support a response to that request. Try a scenario adjustment or inspect a sourced forage profile.'
    lines=[]
    for a in actions:
        if a['type']=='set':
            if 'rain_percent'in a:lines.append(f"Rainfall adjustment requested: {a['rain_percent']:g}%.")
            if 'ph_shift'in a:lines.append(f"pH change requested: {a['ph_shift']:g}.")
        elif a['type']=='report':lines.append('Report requested for '+a['scope']+'.')
        elif a['type']=='reference':lines.append('Save the current map as the reference.')
        elif a['type']=='compare':lines.append('Compare the current map with the saved reference.')
    return ' '.join(lines)


def evidence_text(context,catalog):
    cell=context.get('cell') or {}
    if not cell.get('environment'):
        return 'Scientific interpretations use the documented catalog (Tropical Forages, tropicalforages.info). Select a cell to inspect the cited profile. Missing evidence does not support a planting recommendation.'
    from engine import evaluate
    result=evaluate(cell['environment'],catalog)
    leaders=[p for p in result['profiles'] if p['winner']]
    if not leaders:return 'No leading complete match is supported by the current profile rules. Inspect the limiting factors and missing evidence. Rules: tropicalforages.info; catalog '+catalog['version']+'.'
    return 'Selected cell as currently displayed: '+'; '.join(p['name']+' ('+p['status']+'), source '+p['source'] for p in leaders)+'. This describes the map before any change requested here. No yield or field recommendation is inferred.'
