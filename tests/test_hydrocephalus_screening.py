import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Brain Hemorrhage Interface/backend'))
import hydrocephalus_screening as screening

class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.legacy_assets=ROOT/'assets/hydrocephalus_v008_1'
        self.artifact=json.loads((self.legacy_assets/'model.json').read_text(encoding='utf-8'))
        self.values={f'{p}_ventricle_ml':1. for p in ('left','right','third','fourth')}
        self.values.update({f'{p}_ivh_ml':0. for p in ('left','right','third','fourth')})
        self.values.update(intracranial_volume_ml=1400.,evans_index=.33,frontal_horn_width_mm=46.2,intracranial_width_mm=140.)
        self.negative=copy.deepcopy(self.artifact);self.negative['intercept']=-100.
        self.positive=copy.deepcopy(self.artifact);self.positive['intercept']=100.

    def test_rule_includes_exact_boundary(self):
        result=screening.evaluate(self.values,self.negative)
        self.assertEqual(result['status'],'suspected');self.assertFalse(result['model_positive']);self.assertTrue(result['evans_positive'])
        self.values.update(evans_index=.329,frontal_horn_width_mm=.329*140)
        self.assertEqual(screening.evaluate(self.values,self.negative)['status'],'not_flagged')

    def test_manual_error_and_known_error_never_trigger_evans(self):
        for kwargs in ({'evans_review':'invalid'},{'known_invalid':True},{'evans_available':False}):
            r=screening.evaluate(self.values,self.negative,**kwargs)
            self.assertFalse(r['evans_positive']);self.assertEqual(r['status'],'insufficient')
        r=screening.evaluate(self.values,self.negative,known_invalid=True,evans_review='valid')
        self.assertFalse(r['evans_valid'])

    def test_either_positive_survives_other_branch_missing(self):
        self.values['evans_index']=None
        self.assertEqual(screening.evaluate(self.values,self.positive)['status'],'suspected')
        self.values['evans_index']=.33;self.values['third_ventricle_ml']=None
        r=screening.evaluate(self.values,self.negative)
        self.assertEqual(r['status'],'suspected');self.assertIsNone(r['model_positive'])
        r=screening.evaluate(self.values,self.negative,evans_review='invalid')
        self.assertEqual(r['status'],'insufficient')

    def test_zero_is_not_missing_and_invalid_values_are_rejected(self):
        self.assertIsNotNone(screening.infer(self.values,self.artifact)[0])
        for field,value in [('intracranial_volume_ml',0),('left_ventricle_ml',float('nan')),('third_ivh_ml',50)]:
            v=self.values.copy();v[field]=value
            self.assertIsNone(screening.infer(v,self.artifact)[0])

    def test_evans_width_consistency(self):
        self.values['frontal_horn_width_mm']=1.
        self.assertFalse(screening.evaluate(self.values,self.negative)['evans_valid'])

    def test_missing_asset_does_not_abort_analysis(self):
        r=screening.screen({}, {}, assets=ROOT/'does_not_exist')
        self.assertEqual(r['status'],'insufficient');self.assertTrue(r['research_only'])

    def test_six_invalid_original_filenames_rejected(self):
        registry=json.loads((screening.ASSETS/'invalid_evans.json').read_text(encoding='utf-8'))
        self.assertEqual(len(registry['cases']),6)
        for item in registry['cases']:
            with patch.object(screening,'extract_measurements',return_value=(self.values,[])):
                result=screening.screen({}, {'evans_index_estimate':{'available':True}},ct_filename=item['ct_filename'],assets=self.legacy_assets)
            self.assertTrue(result['known_invalid_evans']);self.assertFalse(result['evans_positive'])


class V009ScreeningTests(unittest.TestCase):
    setUp = ScreeningTests.setUp
    def test_v009_ignores_high_invalid_and_missing_evans(self):
        current=json.loads((screening.ASSETS/'model.json').read_text(encoding='utf-8'));current['intercept']=-100.
        for ratio,review in ((.9,'auto'),(None,'invalid')):
            values=self.values.copy();values['evans_index']=ratio
            result=screening.evaluate(values,current,evans_review=review,known_invalid=True)
            self.assertEqual(result['status'],'not_flagged');self.assertFalse(result['evans_positive']);self.assertFalse(result['evans_rule_enabled'])
            self.assertEqual(result['version'],'V009')

    def test_v009_missing_model_inputs_cannot_be_rescued_by_evans(self):
        current=json.loads((screening.ASSETS/'model.json').read_text(encoding='utf-8'))
        values=self.values.copy();values['third_ventricle_ml']=None
        result=screening.evaluate(values,current)
        self.assertEqual(result['status'],'insufficient');self.assertIsNone(result['model_score'])

    def test_v009_uses_saved_threshold_inclusively(self):
        current=json.loads((screening.ASSETS/'model.json').read_text(encoding='utf-8'))
        score=screening.infer(self.values,current)[0];current['decision_threshold']=score
        self.assertTrue(screening.evaluate(self.values,current)['model_positive'])
        current['decision_threshold']=score+1e-7
        self.assertFalse(screening.evaluate(self.values,current)['model_positive'])

class ScreeningEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import main
        cls.backend=main
        from fastapi.testclient import TestClient
        cls.client=TestClient(main.app)  # no lifespan startup or real data writes

    def test_get_and_post_are_scoped_to_exact_analysis_run(self):
        report={'source_id':'test.nii.gz','analysis':{}}
        path=Path('report_test_run.json')
        with patch.object(self.backend,'_get_latest_result_report_for_source',return_value=(path,report)),patch.object(self.backend,'_load_saved_upload_index',return_value=[]),patch.object(self.backend,'_persist_report_analysis_updates',return_value=True) as persist:
            get=self.client.get('/hydrocephalus-screening/test.nii.gz')
            self.assertEqual(get.status_code,200);self.assertEqual(get.json()['screening']['status'],'insufficient')
            stale=self.client.post('/hydrocephalus-screening/test.nii.gz',json={'report_key':'old.json','evans_review':'invalid'})
            self.assertEqual(stale.status_code,409);persist.assert_not_called()
            ok=self.client.post('/hydrocephalus-screening/test.nii.gz',json={'report_key':path.name,'evans_review':'invalid'})
            self.assertEqual(ok.status_code,200);self.assertEqual(ok.json()['screening']['evans_review'],'invalid')
            self.assertNotIn('hydrocephalus_evans_review',report['analysis'])
            self.assertEqual(persist.call_args.args[2]['hydrocephalus_evans_review'],'invalid')

    def test_saved_upload_original_name_used_for_invalid_registry(self):
        with patch.object(self.backend,'_load_saved_upload_index',return_value=[{'saved_name':'uuid.nii.gz','original_name':'8_ID_3dab46e7_ID_e837f87e46.nii.gz'}]):
            result=self.backend._hydrocephalus_screening({}, {}, 'uuid.nii.gz','uuid.nii.gz')
        self.assertTrue(result['known_invalid_evans'])

if __name__=='__main__':unittest.main()
