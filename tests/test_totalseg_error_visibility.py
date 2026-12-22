import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

p=Path(__file__).resolve().parents[1]/'Brain Hemorrhage Interface/backend/totalseg_worker.py'
spec=importlib.util.spec_from_file_location('totalseg_error_worker',p)
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)

class WorkerErrorVisibilityTests(unittest.TestCase):
    def test_exception_preserves_traceback_and_redacts_license(self):
        synthetic='aca_'+'A'*14
        def failing(*args,**kwargs):raise RuntimeError('diagnostic sentinel '+synthetic)
        with tempfile.TemporaryDirectory() as tmp:
            stream=io.StringIO()
            with contextlib.redirect_stderr(stream):
                outputs,errors=worker._run_tasks(failing,Path('input'),Path(tmp),['ventricle_parts'],'gpu')
        self.assertEqual(outputs,{})
        self.assertIn('Traceback',stream.getvalue());self.assertIn('diagnostic sentinel',stream.getvalue())
        self.assertNotIn(synthetic,stream.getvalue());self.assertNotIn(synthetic,errors['ventricle_parts'])

if __name__=='__main__':unittest.main()
