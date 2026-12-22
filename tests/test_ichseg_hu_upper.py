from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('ichseg_hu_worker',ROOT/'Brain Hemorrhage Interface/backend/ichseg_worker.py')
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
spec=importlib.util.spec_from_file_location('local_ct_normalization',ROOT/'ICHSeg-main/nnUNet/nnunetv2/preprocessing/normalization/default_normalization_schemes.py')
normalization=importlib.util.module_from_spec(spec);spec.loader.exec_module(normalization)


def training_plans():
    return {'foreground_intensity_properties_per_channel':{'0':{
        'percentile_00_5':21.,'percentile_99_5':78.,'mean':47.09904479980469,
        'std':32.34728240966797,'min':-3024.,'max':1464.,'median':46.}},
        'configurations':{'3d_fullres':{'patch_size':[16,320,320],'spacing':[5.,.429688,.429688],'normalization_schemes':['CTNormalization']}},
        'transpose_backward':[0,1,2]}


class HuUpperTests(unittest.TestCase):
    def test_only_upper_bound_changes_and_training_metadata_stays_intact(self):
        original=training_plans();snapshot=deepcopy(original)
        modified=worker.plans_for_inference(original)
        self.assertEqual(original,snapshot)
        self.assertEqual(modified['foreground_intensity_properties_per_channel']['0']['percentile_99_5'],100.)
        modified['foreground_intensity_properties_per_channel']['0']['percentile_99_5']=78.
        self.assertEqual(modified,original)
        self.assertEqual(worker.ICHSEG_PROBABILITY_THRESHOLD,.4)

    def test_actual_preprocessor_preserves_90_hu_and_clips_150_to_100(self):
        plans=worker.plans_for_inference(training_plans())
        stats=plans['foreground_intensity_properties_per_channel']['0']
        normalizer=normalization.CTNormalization(use_mask_for_norm=False,intensityproperties=stats)
        source=np.array([-20,21,78,90,100,150],dtype=np.int16);snapshot=source.copy()
        result=normalizer.run(source)
        restored=result*stats['std']+stats['mean']
        np.testing.assert_allclose(restored,[21,21,78,90,100,100],atol=1e-5)
        np.testing.assert_array_equal(source,snapshot)

    def test_preparation_does_not_revert_override_or_write_weights(self):
        checkpoint={'init_args':{'plans':training_plans(),'dataset_json':{'labels':{'background':0,'ICH':1}}}}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);weight=root/'checkpoint_final.pth';weight.write_bytes(b'test sentinel weights')
            before=hashlib.sha256(weight.read_bytes()).hexdigest()
            with patch.object(worker,'ICHSEG_NNUNET_ROOT',root),patch.object(worker,'ICHSEG_FIRST_CHECKPOINT',weight),patch.object(worker,'ICHSEG_CHECKPOINT_DIR',root),patch.object(worker.torch,'load',return_value=checkpoint):
                for _ in range(2):
                    worker.prepare_model_folder()
                    generated=json.loads((root/'plans.json').read_text(encoding='utf8'))
                    self.assertEqual(generated['foreground_intensity_properties_per_channel']['0']['percentile_99_5'],100.)
            self.assertEqual(checkpoint['init_args']['plans']['foreground_intensity_properties_per_channel']['0']['percentile_99_5'],78.)
            self.assertEqual(hashlib.sha256(weight.read_bytes()).hexdigest(),before)


if __name__=='__main__':unittest.main()
