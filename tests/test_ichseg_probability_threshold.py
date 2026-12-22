import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np
import SimpleITK as sitk

WORKER = Path(__file__).resolve().parents[1]/'Brain Hemorrhage Interface/backend/ichseg_worker.py'
spec = importlib.util.spec_from_file_location('ichseg_threshold_worker', WORKER)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class ProbabilityThresholdTests(unittest.TestCase):
    def test_threshold_and_source_geometry_for_thin_and_thick_slices(self):
        for z_spacing in (1.0, 5.09):
            with self.subTest(z_spacing=z_spacing), tempfile.TemporaryDirectory() as directory:
                root=Path(directory);reference=root/'source.nii.gz';output=root/'mask.nii.gz'
                image=sitk.GetImageFromArray(np.zeros((2,3,4),dtype=np.int16))
                image.SetSpacing((.42,.42,z_spacing));image.SetOrigin((12,-34,56))
                image.SetDirection((1,0,0,0,-1,0,0,0,-1));sitk.WriteImage(image,str(reference))
                original_hash=hashlib.sha256(reference.read_bytes()).hexdigest()
                foreground=np.tile(np.array([0,.4,.4001,.9],dtype=np.float32),(2,3,1))
                np.savez_compressed(root/'case.npz',probabilities=np.stack([1-foreground,foreground]))
                worker.copy_probability_prediction_to_output(root/'case.npz',reference,output)
                result=sitk.ReadImage(str(output))
                np.testing.assert_array_equal(sitk.GetArrayFromImage(result),foreground>.4)
                self.assertTrue(worker.same_geometry(result,sitk.ReadImage(str(reference))))
                self.assertEqual(hashlib.sha256(reference.read_bytes()).hexdigest(),original_hash)

    def test_invalid_shape_or_probability_fails_instead_of_guessing(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);reference=root/'source.nii.gz'
            sitk.WriteImage(sitk.Image([4,3,2],sitk.sitkInt16),str(reference))
            for probabilities in (np.zeros((2,1,3,4)),np.full((2,2,3,4),np.nan)):
                np.savez_compressed(root/'case.npz',probabilities=probabilities)
                with self.assertRaises(ValueError):
                    worker.copy_probability_prediction_to_output(root/'case.npz',reference,root/'out.nii.gz')
                self.assertFalse((root/'out.nii.gz').exists())

    def test_real_worker_path_uses_threshold_and_cleans_temporary_probabilities(self):
        captured={}
        def fake_predict(input_dir,output_dir,model_dir,folds,**kwargs):
            captured.update(kwargs);captured['temporary']=output_dir;captured['folds']=folds
            image=sitk.ReadImage(str(Path(input_dir)/'case_0000.nii.gz'))
            foreground=np.full(tuple(reversed(image.GetSize())),.45,dtype=np.float32)
            # The ordinary argmax result excludes 0.45; threshold 0.4 must include it.
            mask=sitk.GetImageFromArray(np.zeros(foreground.shape,dtype=np.uint8));mask.CopyInformation(image)
            sitk.WriteImage(mask,str(Path(output_dir)/'case.nii.gz'))
            np.savez_compressed(Path(output_dir)/'case.npz',probabilities=np.stack([1-foreground,foreground]))
        fake=types.ModuleType('nnunetv2.inference.predict_from_raw_data');fake.predict_from_raw_data=fake_predict
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);reference=root/'source.nii.gz';output=root/'output.nii.gz'
            sitk.WriteImage(sitk.Image([4,3,2],sitk.sitkInt16),str(reference))
            with patch.dict(sys.modules,{'nnunetv2.inference.predict_from_raw_data':fake}),patch.object(worker,'use_local_ichseg_nnunet'),patch.object(worker,'prepare_model_folder',return_value=root):
                worker.run_prediction(reference,output,(0,1,2,3,4),worker.torch.device('cpu'),False,.5)
            self.assertTrue(np.all(sitk.GetArrayFromImage(sitk.ReadImage(str(output)))==1))
            self.assertFalse(Path(captured['temporary']).exists())
        self.assertEqual(captured['tile_step_size'],.5)
        self.assertTrue(captured['use_gaussian']);self.assertTrue(captured['use_mirroring'])
        self.assertTrue(captured['save_probabilities']);self.assertEqual(captured['folds'],(0,1,2,3,4))
        self.assertEqual(captured['checkpoint_name'],'checkpoint_final.pth')


if __name__=='__main__':unittest.main()
