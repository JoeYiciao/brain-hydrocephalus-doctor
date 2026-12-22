"""V009 model-only research screening; archived V008.1 remains reproducible."""
import json
import math
from pathlib import Path
from measurement_log import extract_measurements, numeric

VERSION = 'V009'
ASSETS = Path(__file__).resolve().parents[2] / 'assets' / 'hydrocephalus_v009'
FEATURES = ['ventricle_icv_ratio', 'ivh_total_ml', 'third_ivh_ml', 'lateral_asymmetry']
TITLES = {
    'suspected': '疑似水腦症，需醫師確認',
    'not_flagged': '本次未觸發疑似提示，仍需醫師確認',
    'insufficient': '評估資訊不足',
}

def infer(values, artifact):
    """Same scaling and linear predictor as the frozen sklearn LR pipeline."""
    missing = []
    fields = [f'{part}_{kind}_ml' for kind in ('ventricle', 'ivh') for part in ('left','right','third','fourth')]+['intracranial_volume_ml']
    for field in fields:
        if numeric(values.get(field)) is None: missing.append(field)
    if missing: return None, None, missing
    icv = values['intracranial_volume_ml']
    total = sum(values[f'{p}_ventricle_ml'] for p in ('left','right','third','fourth'))
    lateral = values['left_ventricle_ml']+values['right_ventricle_ml']
    if icv <= 0 or lateral <= 0 or total > icv + .05 + icv*.01:
        return None, None, ['invalid_volume_geometry']
    for part in ('left','right','third','fourth'):
        if values[f'{part}_ivh_ml'] > values[f'{part}_ventricle_ml']+.05+.01*values[f'{part}_ventricle_ml']:
            return None, None, [f'{part}_blood_exceeds_ventricle']
    derived = [total/icv, sum(values[f'{p}_ivh_ml'] for p in ('left','right','third','fourth')), values['third_ivh_ml'], abs(values['left_ventricle_ml']-values['right_ventricle_ml'])/lateral]
    assert artifact['features'] == FEATURES
    z = artifact['intercept']+sum((x-m)/s*c for x,m,s,c in zip(derived,artifact['scaler_mean'],artifact['scaler_scale'],artifact['coefficients']))
    score = 1/(1+math.exp(-z)) if z >= 0 else math.exp(z)/(1+math.exp(z))
    return score, dict(zip(FEATURES,derived)), []

def evaluate(values, artifact, *, evans_available=True, evans_review='auto', known_invalid=False, warnings=None):
    if evans_review not in ('auto','valid','invalid'): raise ValueError('Invalid Evans review state')
    score, derived, missing = infer(values,artifact)
    model_only = artifact.get('decision_policy') == 'model_only'
    if artifact.get('version') == 'V009' and not model_only:
        raise ValueError('V009 must use its model-only policy')
    ratio = numeric(values.get('evans_index')); front = numeric(values.get('frontal_horn_width_mm')); width = numeric(values.get('intracranial_width_mm'))
    numerical_valid = (evans_available and ratio is not None and 0 < ratio < 1 and front is not None and front > 0 and width is not None and width > 0 and abs(ratio-front/width) <= .005)
    evans_valid = bool(numerical_valid and evans_review != 'invalid' and not known_invalid)
    evans_positive = bool(not model_only and evans_valid and ratio >= artifact['evans_threshold'])
    model_positive = None if score is None else score >= artifact['decision_threshold']
    # A usable positive branch still triggers when the other branch is unavailable.
    if model_only:
        status = 'insufficient' if model_positive is None else 'suspected' if model_positive else 'not_flagged'
    else:
        status = 'suspected' if model_positive is True or evans_positive else ('not_flagged' if model_positive is False and evans_valid else 'insufficient')
    reasons = []
    if model_positive: reasons.append('model_positive')
    if evans_positive: reasons.append('evans_ge_033')
    if missing: reasons.append('model_input_unavailable')
    if not evans_valid and not model_only: reasons.append('evans_unavailable_or_invalid')
    if known_invalid and not model_only: reasons.append('known_frontal_horn_selection_error')
    return {'version':artifact.get('version',VERSION),'status':status,'title':TITLES[status],'research_only':True,
            'evans_rule_enabled':not model_only,'decision_policy':'model_only' if model_only else 'model_or_evans',
            'model_id':artifact['model_id'],'model_score':score,'model_threshold':artifact['decision_threshold'],
            'model_positive':model_positive,'features':derived,'missing_features':missing,
            'evans_index':ratio,'evans_threshold':artifact['evans_threshold'],'evans_valid':evans_valid,
            'evans_positive':evans_positive,'evans_review':evans_review,'known_invalid_evans':known_invalid,
            'evans_quality_basis':'manual_confirmed' if evans_review=='valid' and evans_valid else 'automatic_checks_only' if evans_valid else 'unavailable_or_rejected',
            'reasons':reasons,'warnings':list(warnings or []),
            'note':'研究用篩檢提示；模型分數不是個人患病機率，未觸發不代表排除水腦症。'}

def screen(analysis, anatomy, *, ct_filename='', evans_review='auto', assets=ASSETS):
    """Only read this run's measurements; classifier errors never abort CT analysis."""
    try:
        artifact = json.loads((assets/'model.json').read_text(encoding='utf-8'))
        registry = json.loads((assets/'invalid_evans.json').read_text(encoding='utf-8'))
        name = Path(str(ct_filename)).name.casefold()
        invalid = any(name == r['ct_filename'].casefold() for r in registry['cases'])
        values, warnings = extract_measurements(analysis,anatomy)
        return evaluate(values,artifact,evans_available=(anatomy.get('evans_index_estimate') or {}).get('available') is True,
                        evans_review=evans_review,known_invalid=invalid,warnings=warnings)
    except Exception as exc:
        return {'version':VERSION,'status':'insufficient','title':TITLES['insufficient'],'research_only':True,
                'model_score':None,'model_positive':None,'evans_valid':False,'evans_positive':False,
                'evans_review':evans_review,'reasons':['screening_runtime_unavailable'],'error':str(exc),
                'note':'研究用分類提示暫不可用；不影響原本CT分割與量測。'}
