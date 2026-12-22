"""Run Windows preprocessing/export in-process to avoid shared-tensor IPC faults."""
import os


def predict_files_compatible(predictor, input_dir, output_dir, **kwargs):
    if os.name != 'nt':
        return predictor.predict_from_files(input_dir, output_dir, **kwargs)
    if kwargs.get('num_parts', 1) != 1 or kwargs.get('part_id', 0) != 0:
        raise ValueError('Windows sequential inference requires a single input partition.')
    sequential = getattr(predictor, 'predict_from_files_sequential', None)
    if not callable(sequential):
        raise RuntimeError('This nnU-Net version has no sequential file prediction method.')
    options = dict(kwargs)
    for name in ('num_processes_preprocessing', 'num_processes_segmentation_export', 'num_parts', 'part_id'):
        options.pop(name, None)
    # Same model, preprocessing, logits and resampling; only IPC scheduling changes.
    print('BRAINING: Windows in-process preprocessing and segmentation export.')
    return sequential(input_dir, output_dir, **options)
