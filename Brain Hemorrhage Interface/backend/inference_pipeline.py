"""
INSTANCE2022 UNet3D 推理管道
处理 NIfTI 文件并生成带血块标注的结果
"""

import os
import subprocess
import sys
import torch
import numpy as np
import SimpleITK as sitk
from pathlib import Path
from scipy.ndimage import label
import tempfile
import shutil
import json
from datetime import datetime

# 配置
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
INPUT_SIZE = (256, 320, 32)  # (width, height, depth)
MAX_SAVED_RESULT_RUNS = None
MAX_RESULTS_PER_UPLOAD = None
BACKEND_DIR = Path(__file__).resolve().parent
ICHSEG_WORKER_PATH = BACKEND_DIR / "ichseg_worker.py"

print(f"Inference device: {DEVICE}")
print(f"ICHSeg worker path: {ICHSEG_WORKER_PATH}")
MODEL_CACHE = None


class IchsegInferenceError(RuntimeError):
    def __init__(self, message, failure_code="ichseg_inference_failed"):
        super().__init__(message)
        self.failure_code = failure_code


def _tail_text(text, max_lines=40):
    if not text:
        return ""
    return "\n".join(text.splitlines()[-max_lines:])


def _safe_print(text):
    if not text:
        return
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or "utf-8"
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))


def _run_worker_process(command):
    _safe_print(f"Running ICHSeg worker: {' '.join(command)}")
    completed = subprocess.run(
        command,
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.stdout:
        _safe_print(_tail_text(completed.stdout))
    if completed.stderr:
        _safe_print(_tail_text(completed.stderr))
    return completed


def _is_cuda_memory_failure(completed):
    output = f"{completed.stdout or ''}\n{completed.stderr or ''}".lower()
    return any(
        marker in output
        for marker in (
            "cuda out of memory",
            "cuda error: out of memory",
            "cudaerrormemoryallocation",
            "insufficient gpu memory",
        )
    )


def _command_with_device(command, device):
    command = list(command)
    if "--device" in command:
        device_index = command.index("--device")
        command[device_index + 1] = device
    else:
        command.extend(["--device", device])
    return command


def _worker_failure_message(completed):
    return (
        f"exit code {completed.returncode}\n"
        f"STDOUT:\n{_tail_text(completed.stdout)}\n"
        f"STDERR:\n{_tail_text(completed.stderr)}"
    )


def _run_ichseg_worker(input_path, output_mask_path):
    if not ICHSEG_WORKER_PATH.exists():
        raise FileNotFoundError(f"ICHSeg worker not found: {ICHSEG_WORKER_PATH}")

    python_exe = os.environ.get("ICHSEG_PYTHON") or sys.executable
    command = [
        python_exe,
        str(ICHSEG_WORKER_PATH),
        "--input",
        str(Path(input_path).resolve()),
        "--output",
        str(Path(output_mask_path).resolve()),
    ]

    folds = os.environ.get("ICHSEG_FOLDS")
    if folds:
        command.extend(["--folds", folds])

    device = os.environ.get("ICHSEG_DEVICE")
    if device:
        command.extend(["--device", device])

    step_size = os.environ.get("ICHSEG_STEP_SIZE")
    if step_size:
        command.extend(["--step-size", step_size])

    if os.environ.get("ICHSEG_DISABLE_TTA", "0") == "1":
        command.append("--disable-tta")

    completed = _run_worker_process(command)
    if completed.returncode != 0:
        requested_device = (device or str(DEVICE)).lower()
        if requested_device.startswith("cuda") and _is_cuda_memory_failure(completed):
            gpu_failure = completed
            output_mask_path = Path(output_mask_path)
            output_mask_path.unlink(missing_ok=True)
            _safe_print("ICHSeg GPU memory exhausted; retrying in a fresh CPU worker.")
            completed = _run_worker_process(_command_with_device(command, "cpu"))
            if completed.returncode != 0:
                raise IchsegInferenceError(
                    "ICHSeg GPU inference exhausted memory and CPU fallback also failed.\n"
                    f"GPU attempt: {_worker_failure_message(gpu_failure)}\n"
                    f"CPU attempt: {_worker_failure_message(completed)}",
                    failure_code="ichseg_cpu_fallback_failed",
                )
        else:
            raise IchsegInferenceError(
                f"ICHSeg inference failed with {_worker_failure_message(completed)}"
            )

    output_mask_path = Path(output_mask_path)
    if not output_mask_path.exists():
        raise RuntimeError("ICHSeg worker finished without writing the output mask")
    return output_mask_path


def cleanup_saved_result_runs(output_dir, keep_runs=MAX_SAVED_RESULT_RUNS):
    """Keep the newest complete result runs and delete older mask/blend/report sets."""
    if keep_runs is None:
        return []
    output_dir = Path(output_dir)
    reports = sorted(
        output_dir.glob("report_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    removed_files = []
    for report_path in reports[keep_runs:]:
        base_name = report_path.name[len("report_"):-len(".json")]
        candidates = [
            output_dir / f"pred_{base_name}.nii.gz",
            output_dir / f"blend_{base_name}.nii.gz",
            report_path,
        ]
        for candidate in candidates:
            try:
                if candidate.exists():
                    candidate.unlink()
                    removed_files.append(candidate.name)
            except Exception as exc:
                print(f"Could not delete old result file {candidate}: {exc}")

    if removed_files:
        print(f"Cleaned {len(removed_files)} old result files; keeping latest {keep_runs} runs")
    return removed_files


def _delete_result_run(output_dir, base_name):
    output_dir = Path(output_dir)
    removed_files = []
    for candidate in (
        output_dir / f"pred_{base_name}.nii.gz",
        output_dir / f"blend_{base_name}.nii.gz",
        output_dir / f"report_{base_name}.json",
    ):
        try:
            if candidate.exists():
                candidate.unlink()
                removed_files.append(candidate.name)
        except Exception as exc:
            print(f"Could not delete result file {candidate}: {exc}")
    return removed_files


def cleanup_results_for_source(output_dir, source_id, keep_runs=MAX_RESULTS_PER_UPLOAD):
    """Keep only the newest result runs for one saved original upload."""
    if not source_id or keep_runs is None:
        return []

    output_dir = Path(output_dir)
    source_reports = []
    for report_path in output_dir.glob("report_*.json"):
        try:
            with open(report_path, "r", encoding="utf-8") as report_file:
                report = json.load(report_file)
            if report.get("source_id") == source_id:
                source_reports.append(report_path)
        except Exception:
            continue

    source_reports.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    removed_files = []
    for report_path in source_reports[keep_runs:]:
        base_name = report_path.name[len("report_"):-len(".json")]
        removed_files.extend(_delete_result_run(output_dir, base_name))
    return removed_files


def delete_results_for_source(output_dir, source_id):
    """Delete every mask/blend/report run that belongs to one saved original upload."""
    if not source_id:
        return []

    output_dir = Path(output_dir)
    removed_files = []
    for report_path in list(output_dir.glob("report_*.json")):
        try:
            with open(report_path, "r", encoding="utf-8") as report_file:
                report = json.load(report_file)
            if report.get("source_id") != source_id:
                continue
            base_name = report_path.name[len("report_"):-len(".json")]
            removed_files.extend(_delete_result_run(output_dir, base_name))
        except Exception:
            continue
    return removed_files


def load_model():
    """加载 UNet3D 模型"""
    global MODEL_CACHE
    raise RuntimeError("Legacy UNet3D model loading has been replaced by ICHSeg.")
    
    


def preprocess_image(image_path, newSize=INPUT_SIZE):
    """
    预处理医学影像
    1. 读取 NIfTI 文件
    2. 提取脑部区域
    3. 强度归一化
    """
    # 读取图像
    src = sitk.ReadImage(str(image_path))
    original_size = src.GetSize()
    original_spacing = src.GetSpacing()
    
    # 提取脑部区域（基于强度阈值）
    binary_src = sitk.BinaryThreshold(src, 100, 5000)
    binary_src = MorphologicalOperation(binary_src, 1)
    binary_src = GetLargestConnectedCompont(binary_src)
    
    # 获取边界框
    boundingbox = GetLargestConnectedCompontBoundingbox(binary_src)
    x1, y1, z1 = boundingbox[0], boundingbox[1], boundingbox[2]
    x2 = x1 + boundingbox[3]
    y2 = y1 + boundingbox[4]
    z2 = z1 + boundingbox[5]
    
    # 提取 ROI
    src_array = sitk.GetArrayFromImage(src)
    roi_src_array = src_array[z1:z2, y1:y2, x1:x2]
    roi_src = sitk.GetImageFromArray(roi_src_array)
    roi_src.SetSpacing(src.GetSpacing())
    roi_src.SetDirection(src.GetDirection())
    roi_src.SetOrigin(src.GetOrigin())
    
    # 强度归一化
    # Legacy helper retained for compatibility; main inference now uses ICHSeg.
    
    # 调整大小到模型输入尺寸
    _, roi_resized = resize_image_itkwithsize(
        roi_src, 
        newSize=newSize,
        originSize=roi_src.GetSize(),
        resamplemethod=sitk.sitkLinear
    )
    roi_resized = ConvertitkTrunctedValue(roi_resized, upper=100, lower=0, normalize='meanstd')
    
    # 转换为张量
    roi_array = sitk.GetArrayFromImage(roi_resized)
    roi_tensor = torch.from_numpy(roi_array).float().unsqueeze(0).unsqueeze(0)
    
    metadata = {
        'original_size': original_size,
        'original_spacing': original_spacing,
        'bbox': (x1, y1, z1, x2, y2, z2),
        'src_array': src_array,
        'src': src,
        'roi_src': roi_src,
        'roi_resized': roi_resized
    }
    
    return roi_tensor, metadata


def infer(model, tensor):
    """
    执行推理
    输入: (1, 1, D, H, W) 张量
    输出: (1, 1, D, H, W) 预测掩码
    """
    with torch.no_grad():
        tensor = tensor.to(DEVICE)
        output = model(tensor)
        if isinstance(output, tuple):
            _, output = output
        # 应用阈值
        prediction = (output > 0.5).float()
    
    return prediction.cpu().numpy()


def postprocess_prediction(prediction, metadata):
    """
    后处理预测结果
    1. 调整大小回原始尺寸
    2. 映射回完整图像空间
    3. 生成最终掩码
    """
    # 预测数组 (1, 1, D, H, W) -> (D, H, W)
    pred_array = prediction[0, 0, :, :, :]
    
    # 转换回原始 ROI 大小
    pred_itk = sitk.GetImageFromArray(pred_array)
    pred_itk.SetOrigin(metadata['roi_resized'].GetOrigin())
    pred_itk.SetSpacing(metadata['roi_resized'].GetSpacing())
    pred_itk.SetDirection(metadata['roi_resized'].GetDirection())
    
    _, pred_resized = resize_image_itkwithsize(
        pred_itk,
        metadata['roi_src'].GetSize(),
        INPUT_SIZE,
        sitk.sitkNearestNeighbor,
    )
    pred_resized.SetOrigin(metadata['roi_src'].GetOrigin())
    pred_resized.SetSpacing(metadata['roi_src'].GetSpacing())
    pred_resized.SetDirection(metadata['roi_src'].GetDirection())
    
    pred_resized_array = sitk.GetArrayFromImage(pred_resized)
    
    # 映射回完整图像空间
    x1, y1, z1, x2, y2, z2 = metadata['bbox']
    binary_array = np.zeros_like(metadata['src_array'])
    binary_array[z1:z2, y1:y2, x1:x2] = pred_resized_array[:, :, :]
    
    # 创建 ITK 掩码图像
    binary_mask = sitk.GetImageFromArray(binary_array)
    binary_mask.SetSpacing(metadata['src'].GetSpacing())
    binary_mask.SetDirection(metadata['src'].GetDirection())
    binary_mask.SetOrigin(metadata['src'].GetOrigin())
    
    return binary_mask, binary_array


def analyze_hemorrhage(prediction_array, original_array, spacing=(1, 1, 1)):
    """
    分析出血统计信息
    """
    analysis = {}
    
    # 体素计数和体积计算
    voxel_count = np.sum(prediction_array > 0)
    analysis['voxel_count'] = int(voxel_count)
    volume_mm3 = voxel_count * np.prod(spacing)
    analysis['volume_mm3'] = float(volume_mm3)
    analysis['volume_cm3'] = float(volume_mm3 / 1000)
    
    # 连通性分析识别多个病变
    labeled_array = label(prediction_array)[0]
    num_components = labeled_array.max()
    analysis['num_lesions'] = int(num_components)
    
    # 每个病变的统计
    lesion_stats = []
    for i in range(1, num_components + 1):
        lesion_mask = labeled_array == i
        lesion_size = np.sum(lesion_mask)
        coords = np.where(lesion_mask)
        
        bbox = {
            'z_min': int(coords[0].min()), 'z_max': int(coords[0].max()),
            'y_min': int(coords[1].min()), 'y_max': int(coords[1].max()),
            'x_min': int(coords[2].min()), 'x_max': int(coords[2].max()),
        }
        centroid = [
            float(np.mean(coords[0])), 
            float(np.mean(coords[1])), 
            float(np.mean(coords[2]))
        ]
        
        lesion_stats.append({
            'id': i,
            'voxel_count': int(lesion_size),
            'volume_mm3': float(lesion_size * np.prod(spacing)),
            'bbox': bbox,
            'centroid': centroid
        })
    
    analysis['lesion_stats'] = lesion_stats
    
    # 僅描述本次遮罩是否含有足量的疑似出血區域，不進行診斷分類。
    has_bleeding = bool(voxel_count > 10)
    analysis['has_suspected_hemorrhage'] = has_bleeding
    analysis['result'] = (
        "偵測到疑似出血區域"
        if has_bleeding
        else "本次未偵測到疑似出血區域"
    )
    
    return analysis


def process_nifti_file(input_path, output_dir=None, output_base_name=None, source_id=None, original_upload_name=None):
    """
    处理单个 NIfTI 文件的完整流程
    
    Args:
        input_path: 输入 NIfTI 文件路径
        output_dir: 输出目录，默认为后端 result_unet 文件夹
    
    Returns:
        dict: 包含分析结果和输出路径的字典
    """
    input_path = Path(input_path)
    
    if not input_path.exists():
        raise FileNotFoundError(f"输入文件不存在: {input_path}")
    
    if output_dir is None:
        output_dir = Path(__file__).parent / 'result_unet'
    else:
        output_dir = Path(output_dir)
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n{'='*60}")
    print(f"Processing file: {input_path.name}")
    print(f"{'='*60}")
    
    # 加载模型
    print("Loading source image...")
    original_image = sitk.ReadImage(str(input_path))
    original_array = sitk.GetArrayFromImage(original_image)
    original_size = original_image.GetSize()
    original_spacing = original_image.GetSpacing()

    print("Running ICHSeg inference...")
    with tempfile.NamedTemporaryFile(delete=False, suffix='.nii.gz') as tmp_prediction:
        tmp_prediction_path = Path(tmp_prediction.name)
    try:
        _run_ichseg_worker(input_path, tmp_prediction_path)
        binary_mask = sitk.ReadImage(str(tmp_prediction_path))
        binary_array = (sitk.GetArrayFromImage(binary_mask) > 0).astype(np.uint8)
        binary_mask = sitk.GetImageFromArray(binary_array)
        binary_mask.CopyInformation(original_image)
    finally:
        try:
            tmp_prediction_path.unlink(missing_ok=True)
        except Exception:
            pass
    
    # 预处理
    print("Preprocessing complete.")
    
    # 推理
    print("ICHSeg inference complete.")
    
    # 后处理
    print("Postprocessing complete.")
    
    # 分析
    print("Analyzing...")
    spacing = original_spacing
    analysis = analyze_hemorrhage(binary_array, original_array, spacing)
    
    # 生成安全檔名（避免 .nii.nii.gz）
    if output_base_name:
        base_name = output_base_name
    elif input_path.name.endswith('.nii.gz'):
        base_name = input_path.name[:-7]
    elif input_path.name.endswith('.nii'):
        base_name = input_path.name[:-4]
    else:
        base_name = input_path.stem

    # 保存结果
    print("Saving results...")
    output_filename = f"pred_{base_name}.nii.gz"
    output_path = output_dir / output_filename
    # SimpleITK 在 Windows 中文路徑可能寫入失敗，先寫到 ASCII 臨時路徑再複製
    with tempfile.NamedTemporaryFile(delete=False, suffix='.nii.gz') as tmp_mask:
        tmp_mask_path = Path(tmp_mask.name)
    sitk.WriteImage(binary_mask, str(tmp_mask_path))
    shutil.copyfile(tmp_mask_path, output_path)
    try:
        tmp_mask_path.unlink(missing_ok=True)
    except Exception:
        pass
    print(f"Saved segmentation mask: {output_path}")
    
    # 保存原始图像和掩码的融合版本（用于可视化）
    blend_filename = f"blend_{base_name}.nii.gz"
    blend_path = output_dir / blend_filename
    
    # 创建融合图像（原始 + 掩码）
    original_itk = original_image
    original_array_norm = (original_array - original_array.min()) / (original_array.max() - original_array.min() + 1e-8)
    blend_array = original_array_norm * 255 * 0.7 + binary_array * 255 * 0.3
    blend_itk = sitk.GetImageFromArray(blend_array.astype(np.uint8))
    blend_itk.SetSpacing(original_itk.GetSpacing())
    blend_itk.SetDirection(original_itk.GetDirection())
    blend_itk.SetOrigin(original_itk.GetOrigin())
    with tempfile.NamedTemporaryFile(delete=False, suffix='.nii.gz') as tmp_blend:
        tmp_blend_path = Path(tmp_blend.name)
    sitk.WriteImage(blend_itk, str(tmp_blend_path))
    shutil.copyfile(tmp_blend_path, blend_path)
    try:
        tmp_blend_path.unlink(missing_ok=True)
    except Exception:
        pass
    print(f"Saved blended image: {blend_path}")

    created_at = datetime.now().isoformat(timespec="seconds")
    report_filename = f"report_{base_name}.json"
    report_path = output_dir / report_filename
    report_data = {
        "created_at": created_at,
        "source_id": source_id,
        "original_upload_name": original_upload_name,
        "input_file": str(input_path),
        "mask_file": output_filename,
        "blend_file": blend_filename,
        "analysis": analysis,
        "original_size": list(original_size),
        "original_spacing": [float(value) for value in original_spacing],
    }
    with open(report_path, "w", encoding="utf-8") as report_file:
        json.dump(report_data, report_file, ensure_ascii=False, indent=2)
    print(f"Saved analysis report: {report_path}")
    removed_old_results = []
    removed_old_results.extend(cleanup_results_for_source(output_dir, source_id))
    removed_old_results.extend(cleanup_saved_result_runs(output_dir))
    
    # 返回结果
    result = {
        'status': 'success',
        'input_file': str(input_path),
        'output_mask': str(output_path),
        'output_blend': str(blend_path),
        'output_report': str(report_path),
        'created_at': created_at,
        'removed_old_results': removed_old_results,
        'binary_array': binary_array,
        'analysis': analysis,
        'original_size': original_size,
        'original_spacing': original_spacing
    }
    
    print("\nProcessing complete")
    print(f"   Result: {analysis['result']}")
    print(f"   Voxel count: {analysis['voxel_count']}")
    print(f"   Volume: {analysis['volume_cm3']:.2f} cm3")
    print(f"   Lesions: {analysis['num_lesions']}")
    print(f"{'='*60}\n")
    
    return result


if __name__ == '__main__':
    # 示例：处理 test_data 中的文件
    import sys
    
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
        output_dir = sys.argv[2] if len(sys.argv) > 2 else None
        result = process_nifti_file(input_file, output_dir)
    else:
        # Process all files in ICHSeg test_data.
        test_data_dir = Path(__file__).resolve().parents[2] / 'ICHSeg-main' / 'test_data'
        result_dir = Path(__file__).parent / 'result_unet'
        
        if test_data_dir.exists():
            nifti_files = list(test_data_dir.glob('*.nii.gz')) + list(test_data_dir.glob('*.nii'))
            
            if nifti_files:
                for nifti_file in nifti_files:
                    try:
                        result = process_nifti_file(nifti_file, result_dir)
                    except Exception as e:
                        print(f"Processing failed: {e}")
            else:
                print("No NIfTI files found in test_data")
        else:
            print(f"test_data directory does not exist: {test_data_dir}")
