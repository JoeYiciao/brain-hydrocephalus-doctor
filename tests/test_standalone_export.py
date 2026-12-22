"""Synthetic CTs exercise export independently of research Excel and inference."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import SimpleITK as sitk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Brain Hemorrhage Interface/backend'))
import segmentation_export as export

class StandaloneExportTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root=Path(t.name); self.project=self.root/'project'; self.project.mkdir()
        self.ct=sitk.GetImageFromArray(np.zeros((5,7,9),dtype=np.float32))
        self.path=self.root/'input.nii.gz';sitk.WriteImage(self.ct,str(self.path))
        self.args=dict(project_root=self.project,result_dir=self.project/'results',
            source_id='source.nii.gz',ct_filename='同名 測試.nii.gz',reference_image=self.ct,
            prediction=np.zeros((5,7,9),dtype=np.uint8),anatomy_status={},analysis_order=1,
            measurement_version='synthetic',source_prediction='pred.nii.gz',
            source_sha256=export.file_digest(self.path),source_ct_path=self.path)

    def run_export(self,**kwargs):
        return export.export_segmentation(**(self.args|kwargs))

    def test_without_workbook_saves_ct_masks_and_index(self):
        result=self.run_export(workbook=self.root/'nonexistent.xlsx')
        self.assertEqual(result['status'],'saved',result)
        target=Path(result['path'])
        self.assertEqual(target.parent,self.project/'segmentation_exports/UploadedCases')
        record=json.loads((target/'export_manifest.json').read_text(encoding='utf-8'))
        self.assertIsNone(record['source_workbook'])
        self.assertEqual(record['ct_filename'],self.args['ct_filename'])
        self.assertEqual(record['files'][0]['voxel_count'],0)
        self.assertEqual(len(record['missing']),25)
        self.assertEqual(export.file_digest(target/'original_ct.nii.gz'),self.args['source_sha256'])
        overview=json.loads((target.parents[1]/'export_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(len(overview['cases']),1)

    def test_same_content_renamed_updates_without_duplicate_and_rejects_older(self):
        a=self.run_export()
        b=self.run_export(ct_filename='renamed.nii.gz',analysis_order=2)
        self.assertEqual(a['path'],b['path'])
        self.assertEqual(self.run_export()['status'],'newer_exists')
        self.assertEqual(len(list(Path(a['path']).parent.iterdir())),1)

    def test_same_filename_different_content_keeps_two_cases(self):
        a=self.run_export()
        image=sitk.GetImageFromArray(np.ones((5,7,9),dtype=np.float32))
        path=self.root/'other.nii.gz';sitk.WriteImage(image,str(path))
        b=self.run_export(reference_image=image,source_ct_path=path,
                          source_sha256=export.file_digest(path),analysis_order=2)
        self.assertEqual(b['status'],'saved',b)
        self.assertNotEqual(a['path'],b['path'])
        self.assertTrue(Path(a['path']).exists())

    def test_failed_replacement_preserves_previous_and_cleans_pending(self):
        a=self.run_export(); manifest=Path(a['path'])/'export_manifest.json'
        before=manifest.read_bytes()
        with patch.object(sitk,'WriteImage',side_effect=OSError('disk full')):
            b=self.run_export(analysis_order=2)
        self.assertEqual(b['status'],'error')
        self.assertEqual(manifest.read_bytes(),before)
        self.assertFalse(list(manifest.parent.parent.glob('.*.pending-*')))

    def test_invalid_hash_and_geometry_fail_explicitly(self):
        self.assertEqual(self.run_export(source_sha256='../escape')['status'],'error')
        self.assertEqual(self.run_export(source_sha256='0'*64)['status'],'error')
        self.assertEqual(self.run_export(prediction=np.zeros((2,2,2)))['status'],'error')

    def test_uncompressed_ct_is_saved_as_gzip(self):
        path=self.root/'raw.nii';sitk.WriteImage(self.ct,str(path))
        r=self.run_export(source_ct_path=path,source_sha256=export.file_digest(path))
        self.assertEqual(r['status'],'saved',r)
        restored=sitk.ReadImage(str(Path(r['path'])/'original_ct.nii.gz'))
        np.testing.assert_array_equal(sitk.GetArrayFromImage(restored),sitk.GetArrayFromImage(self.ct))

if __name__=='__main__':unittest.main()
