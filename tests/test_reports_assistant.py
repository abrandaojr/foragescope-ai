import json,os,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'codes'))
from reports import prepare,build_report
from assistant import respond,validate_actions
from spatial import admin1_catalog,administrative_units,analyze
import fitz
CAT=json.loads((ROOT/'config/species.json').read_text())

class ReportsAndAssistantTests(unittest.TestCase):
    def test_kenya_uses_47_documented_counties(self):
        units=admin1_catalog('KEN');self.assertEqual(len(units),47);self.assertTrue(all('2020'in u['source'] for u in units))
    def test_country_report_removes_subarea_filters(self):
        unit=admin1_catalog('KEN')[0]
        data,_,_,_=prepare({'settings':{'country':'KEN','resolution_km':25,'admin1':unit['id'],'bounds':[34,0,36,2]},'scope':'country'},CAT)
        self.assertEqual(data['summary'],analyze({'country':'KEN','resolution_km':25},CAT)['summary']);self.assertNotIn('admin1',data['settings']);self.assertNotIn('bounds',data['settings'])
    def test_admin_report_preserves_unit_and_country(self):
        unit=admin1_catalog('KEN')[0]
        data,_,title,row=prepare({'settings':{'country':'KEN','resolution_km':25,'admin1':unit['id']},'scope':'admin1'},CAT)
        self.assertEqual(row['id'],unit['id']);self.assertIn(unit['name'],title);self.assertLess(data['summary']['cells'],analyze({'country':'KEN','resolution_km':25},CAT)['summary']['cells'])
    def test_reports_reject_ambiguous_scope(self):
        for body in [{'scope':'country','settings':{'country':'WORLD'}},{'scope':'admin1','settings':{'country':'KEN'}},{'scope':'cell','settings':{'country':'KEN'},'cell_id':'missing'}]:
            with self.subTest(body=body),self.assertRaises(ValueError):prepare(body,CAT)
    def test_report_pdf_contains_real_cell_and_settings(self):
        data=analyze({'country':'KEN','resolution_km':25},CAT);f=next(f for f in data['features']if f['properties']['eligible'])
        pdf=build_report({'scope':'cell','settings':data['settings'],'cell_id':f['properties']['id']},CAT)
        with fitz.open(stream=pdf,filetype='pdf')as d:
            self.assertEqual(len(d),3);text=''.join(p.get_text()for p in d);self.assertIn('Cell observations',text);self.assertIn('not hectares',text);self.assertIn('SoilGrids',text)
    @patch.dict(os.environ,{},clear=True)
    def test_english_rainfall_request_reduces_rain(self):
        r=respond({'message':'reduce rainfall by 20%','context':{}},CAT);self.assertEqual(r['actions'],[{'type':'set','rain_percent':-20.0}]);self.assertEqual(r['mode'],'guided_rules')
    @patch.dict(os.environ,{},clear=True)
    def test_english_ph_request_and_report(self):
        self.assertEqual(respond({'message':'increase pH by 0.5'},CAT)['actions'][0]['ph_shift'],.5)
        self.assertEqual(respond({'message':'generate a state report'},CAT)['actions'][0]['scope'],'admin1')
    @patch.dict(os.environ,{},clear=True)
    def test_each_clause_keeps_its_own_direction(self):
        self.assertEqual(respond({'message':'reduce rainfall by 20% and increase pH by 0.5'},CAT)['actions'],[{'type':'set','rain_percent':-20.0,'ph_shift':.5}])
        for message,value in [('What if there is 20% less rainfall?',-20),('drop rainfall 30 percent',-30),('make it wetter: 10% more rain',10)]:
            with self.subTest(message=message):self.assertEqual(respond({'message':message},CAT)['actions'],[{'type':'set','rain_percent':float(value)}])
        self.assertEqual(respond({'message':'make pH more acidic by 0.5'},CAT)['actions'],[{'type':'set','ph_shift':-.5}])
    @patch.dict(os.environ,{},clear=True)
    def test_ambiguous_or_unsupported_requests_change_nothing(self):
        for message in ['What references support this?','set drainage to poor for 20 cells','What is the pH at 0-5 cm?','reduce rainfall by 20 mm','do not change rainfall by 20%','rainfall in 2022','what was reported here?','increase rainfall by 500%','set pH to 1.5','lower rainfall to 800','change rainfall by 20%','email the report to the team','Which grass yields most?']:
            with self.subTest(message=message):
                r=respond({'message':message},CAT);self.assertEqual(r['actions'],[]);self.assertTrue(r['message'])
    def test_report_with_blank_filters_and_no_cells_explains_the_gap(self):
        pdf=build_report({'scope':'country','settings':{'country':'LUX','resolution_km':250,'rain_min_mm':'','ph_max':''}},CAT)
        with fitz.open(stream=pdf,filetype='pdf')as d:
            text=' '.join(''.join(p.get_text()for p in d).split())
            self.assertIn('not a zero result',text);self.assertIn('Rainfall filter: 0–12,000 mm',text)
            for page in d:
                for block in page.get_text('blocks'):self.assertGreaterEqual(block[1],0);self.assertLessEqual(block[3],page.rect.height)
    def test_unknown_or_unbounded_actions_rejected(self):
        for action in [{'type':'execute','code':'anything'},{'type':'set','rain_percent':-200},{'type':'set','ph_shift':float('nan')}]:
            with self.subTest(action=action),self.assertRaises(ValueError):validate_actions([action])
    @patch.dict(os.environ,{'FORAGESCOPE_LOCAL_MODEL':'test-local-model'},clear=True)
    def test_model_free_text_cannot_become_scientific_advice(self):
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return json.dumps({'message':{'content':json.dumps({'message':'Invented yield is 100 tonnes.','actions':[]})}}).encode()
        with patch('urllib.request.urlopen',return_value=Response())as call:
            r=respond({'message':'predict yield'},CAT)
        self.assertNotIn('100 tonnes',r['message']);self.assertIn('does not support',r['message']);self.assertTrue(call.call_args.args[0].full_url.startswith('http://127.0.0.1:11434/'))

if __name__=='__main__':unittest.main()
