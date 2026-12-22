import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

path=Path(__file__).resolve().parents[1]/'TotalSegmentator-master/totalsegmentator/windows_prediction.py'
spec=importlib.util.spec_from_file_location('windows_prediction',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class WindowsPredictionTests(unittest.TestCase):
    def test_windows_keeps_math_options_and_avoids_parallel_method(self):
        predictor=Mock();predictor.predict_from_files_sequential.return_value='ok'
        options=dict(save_probabilities=False,overwrite=True,folder_with_segs_from_prev_stage=None,
                     use_cropped_logits_resampling=True,num_processes_preprocessing=1,
                     num_processes_segmentation_export=1,num_parts=1,part_id=0)
        with patch.object(module.os,'name','nt'):
            result=module.predict_files_compatible(predictor,'input','output',**options)
        self.assertEqual(result,'ok');predictor.predict_from_files.assert_not_called()
        predictor.predict_from_files_sequential.assert_called_once_with('input','output',
            save_probabilities=False,overwrite=True,folder_with_segs_from_prev_stage=None,
            use_cropped_logits_resampling=True)
        self.assertIn('num_parts',options)

    def test_other_platform_preserves_parallel_arguments(self):
        predictor=Mock()
        with patch.object(module.os,'name','posix'):
            module.predict_files_compatible(predictor,'in','out',num_parts=2,part_id=1)
        predictor.predict_from_files.assert_called_once_with('in','out',num_parts=2,part_id=1)
        predictor.predict_from_files_sequential.assert_not_called()

    def test_windows_rejects_partitioned_call_instead_of_duplicating_cases(self):
        predictor=Mock()
        with patch.object(module.os,'name','nt'),self.assertRaises(ValueError):
            module.predict_files_compatible(predictor,'in','out',num_parts=2,part_id=1)
        predictor.predict_from_files_sequential.assert_not_called()

if __name__=='__main__':unittest.main()
