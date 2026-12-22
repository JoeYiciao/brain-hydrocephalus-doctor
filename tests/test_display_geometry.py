import importlib.util
from pathlib import Path
import unittest
import SimpleITK as sitk

backend=Path(__file__).resolve().parents[1]/'Brain Hemorrhage Interface'/'backend'
spec=importlib.util.spec_from_file_location('display_geometry',backend/'display_geometry.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class DisplayGeometryTests(unittest.TestCase):
    def test_native_and_reversed(self):
        for direction,signs in [((1,0,0,0,1,0,0,0,1),[1,1,1]),((1,0,0,0,-1,0,0,0,-1),[1,-1,-1])]:
            image=sitk.Image([9,8,7],sitk.sitkInt16);image.SetDirection(direction)
            g=module.display_geometry(image)
            self.assertEqual(g['axis_signs_xyz'],signs)
            self.assertTrue(g['native_axes_supported'])
            self.assertEqual(image.GetDirection(),direction)
    def test_permuted_native_planes_flagged(self):
        image=sitk.Image([9,8,7],sitk.sitkInt16)
        image.SetDirection((0,1,0,1,0,0,0,0,-1))
        self.assertFalse(module.display_geometry(image)['native_axes_supported'])

if __name__=='__main__':unittest.main()
