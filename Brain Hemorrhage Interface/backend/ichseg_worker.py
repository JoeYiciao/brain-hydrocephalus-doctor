import argparse
import json
import os
import shutil
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import SimpleITK as sitk
import numpy as np
import torch


BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parents[1]
ICHSEG_ROOT = PROJECT_ROOT / "ICHSeg-main"
ICHSEG_NNUNET_ROOT = ICHSEG_ROOT / "nnUNet"
ICHSEG_CHECKPOINT_DIR = ICHSEG_ROOT / "預訓練權重檔" / "checkpoint"
ICHSEG_FIRST_CHECKPOINT = ICHSEG_CHECKPOINT_DIR / "fold_0" / "checkpoint_final.pth"
ICHSEG_RUNTIME_DIR = ICHSEG_ROOT / ".nnunet_runtime"
ICHSEG_PROBABILITY_THRESHOLD = 0.4
ICHSEG_HU_UPPER = 100.0


def configure_nnunet_environment():
    raw_dir = ICHSEG_RUNTIME_DIR / "raw"
    preprocessed_dir = ICHSEG_RUNTIME_DIR / "preprocessed"
    results_dir = ICHSEG_RUNTIME_DIR / "results"
    for directory in (raw_dir, preprocessed_dir, results_dir):
        directory.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("nnUNet_raw", str(raw_dir))
    os.environ.setdefault("nnUNet_preprocessed", str(preprocessed_dir))
    os.environ.setdefault("nnUNet_results", str(results_dir))


def _json_dump_if_changed(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    next_text = json.dumps(data, ensure_ascii=False, indent=2)
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == next_text:
                return
        except UnicodeDecodeError:
            pass
    path.write_text(next_text, encoding="utf-8")


def plans_for_inference(training_plans):
    """Override only the inference HU cap; never mutate checkpoint metadata."""
    plans = deepcopy(training_plans)
    intensity = plans["foreground_intensity_properties_per_channel"]["0"]
    if float(intensity["percentile_00_5"]) >= ICHSEG_HU_UPPER:
        raise ValueError("ICHSeg HU upper bound must exceed the training lower bound")
    intensity["percentile_99_5"] = ICHSEG_HU_UPPER
    return plans


def prepare_model_folder():
    if not ICHSEG_NNUNET_ROOT.exists():
        raise FileNotFoundError(f"ICHSeg nnUNet folder not found: {ICHSEG_NNUNET_ROOT}")
    if not ICHSEG_FIRST_CHECKPOINT.exists():
        raise FileNotFoundError(f"ICHSeg checkpoint not found: {ICHSEG_FIRST_CHECKPOINT}")

    checkpoint = torch.load(ICHSEG_FIRST_CHECKPOINT, map_location="cpu", weights_only=False)
    init_args = checkpoint.get("init_args", {})
    plans = init_args.get("plans")
    dataset_json = init_args.get("dataset_json")
    if not plans or not dataset_json:
        raise RuntimeError("ICHSeg checkpoint is missing nnU-Net plans or dataset_json metadata")
    if dataset_json.get("labels") != {"background": 0, "ICH": 1}:
        raise RuntimeError("ICHSeg probability threshold requires background=0 and ICH=1 labels")

    # Generated inference plans only; the .pth weights and training plans stay intact.
    _json_dump_if_changed(ICHSEG_CHECKPOINT_DIR / "plans.json", plans_for_inference(plans))
    _json_dump_if_changed(ICHSEG_CHECKPOINT_DIR / "dataset.json", dataset_json)
    return ICHSEG_CHECKPOINT_DIR


def use_local_ichseg_nnunet():
    configure_nnunet_environment()
    local_path = str(ICHSEG_NNUNET_ROOT)
    if local_path not in sys.path:
        sys.path.insert(0, local_path)

    existing = sys.modules.get("nnunetv2")
    if existing is not None:
        existing_file = getattr(existing, "__file__", "")
        try:
            is_local = Path(existing_file).resolve().is_relative_to(ICHSEG_NNUNET_ROOT.resolve())
        except Exception:
            is_local = False
        if not is_local:
            for module_name in list(sys.modules):
                if module_name == "nnunetv2" or module_name.startswith("nnunetv2."):
                    sys.modules.pop(module_name, None)


def parse_folds(folds_text):
    folds = []
    for item in (folds_text or "").replace(";", ",").split(","):
        item = item.strip()
        if not item:
            continue
        folds.append(item if item == "all" else int(item))
    return tuple(folds or (0, 1, 2, 3, 4))


def device_from_name(device_name):
    if device_name:
        normalized = device_name.lower()
    else:
        normalized = "cuda" if torch.cuda.is_available() else "cpu"
    if normalized == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("ICHSeg GPU mode requested, but PyTorch CUDA is not available.")
    if normalized not in {"cuda", "cpu", "mps"}:
        raise ValueError(f"Unsupported ICHSeg device: {device_name}")
    return torch.device(normalized)


def default_folds_text():
    return os.environ.get("ICHSEG_FOLDS") or "0,1,2,3,4"


def default_disable_tta():
    value = os.environ.get("ICHSEG_DISABLE_TTA")
    if value is not None:
        return value == "1"
    return False


def default_step_size():
    value = os.environ.get("ICHSEG_STEP_SIZE")
    if value is not None:
        return float(value)
    return 0.5


def same_geometry(image, reference):
    return (
        image.GetSize() == reference.GetSize()
        and image.GetSpacing() == reference.GetSpacing()
        and image.GetOrigin() == reference.GetOrigin()
        and image.GetDirection() == reference.GetDirection()
    )


def copy_binary_prediction_to_output(prediction_path, reference_path, output_path):
    prediction = sitk.ReadImage(str(prediction_path))
    reference = sitk.ReadImage(str(reference_path))
    if not same_geometry(prediction, reference):
        prediction = sitk.Resample(
            prediction,
            reference,
            sitk.Transform(),
            sitk.sitkNearestNeighbor,
            0,
            prediction.GetPixelID(),
        )
    binary = sitk.BinaryThreshold(prediction, lowerThreshold=1, upperThreshold=2**31 - 1, insideValue=1, outsideValue=0)
    binary = sitk.Cast(binary, sitk.sitkUInt8)
    binary.CopyInformation(reference)
    sitk.WriteImage(binary, str(output_path))


def copy_probability_prediction_to_output(probability_path, reference_path, output_path):
    """Threshold native-grid foreground probabilities; preserve source CT geometry."""
    reference = sitk.ReadImage(str(reference_path))
    expected_shape = tuple(reversed(reference.GetSize()))
    with np.load(str(probability_path), allow_pickle=False) as saved:
        probabilities = saved["probabilities"]
        if probabilities.shape != (2, *expected_shape):
            raise ValueError("ICHSeg probabilities do not match the two-class source image grid")
        foreground = probabilities[1]
        if not np.all(np.isfinite(foreground)) or np.any((foreground < 0) | (foreground > 1)):
            raise ValueError("ICHSeg foreground probabilities must be finite values in [0, 1]")
        binary_array = (foreground > ICHSEG_PROBABILITY_THRESHOLD).astype(np.uint8)
    binary = sitk.GetImageFromArray(binary_array)
    binary.CopyInformation(reference)
    sitk.WriteImage(binary, str(output_path))


def run_prediction(input_path, output_path, folds, device, disable_tta, step_size):
    use_local_ichseg_nnunet()

    from nnunetv2.inference.predict_from_raw_data import predict_from_raw_data

    # Import nnU-Net and PyArrow before initializing CUDA on Windows.
    device = device if isinstance(device, torch.device) else device_from_name(device)
    model_folder = prepare_model_folder()

    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="ichseg_") as temp_dir:
        temp_dir = Path(temp_dir)
        nnunet_input_dir = temp_dir / "input"
        nnunet_output_dir = temp_dir / "output"
        nnunet_input_dir.mkdir()
        nnunet_output_dir.mkdir()

        nnunet_input = nnunet_input_dir / "case_0000.nii.gz"
        shutil.copyfile(input_path, nnunet_input)

        if device.type == "cuda":
            torch.set_num_threads(1)
            torch.set_num_interop_threads(1)

        print(f"ICHSeg tile_step_size={step_size}; ICH probability > {ICHSEG_PROBABILITY_THRESHOLD}; HU upper={ICHSEG_HU_UPPER}")
        predict_from_raw_data(
            str(nnunet_input_dir),
            str(nnunet_output_dir),
            str(model_folder),
            folds,
            tile_step_size=step_size,
            use_gaussian=True,
            use_mirroring=not disable_tta,
            perform_everything_on_gpu=device.type == "cuda",
            verbose=True,
            # Needed for thresholding after nnU-Net restores the source image grid.
            # These intermediates remain inside TemporaryDirectory, not diagnostic exports.
            save_probabilities=True,
            overwrite=True,
            checkpoint_name="checkpoint_final.pth",
            num_processes_preprocessing=0 if device.type == "cuda" else 1,
            num_processes_segmentation_export=1,
            device=device,
        )

        prediction_path = nnunet_output_dir / "case.nii.gz"
        if not prediction_path.exists():
            predictions = sorted(nnunet_output_dir.glob("*.nii.gz"))
            if not predictions:
                raise RuntimeError("ICHSeg finished without writing a NIfTI prediction")
            prediction_path = predictions[0]

        probability_path = prediction_path.with_suffix("").with_suffix(".npz")
        if not probability_path.exists():
            raise RuntimeError("ICHSeg did not export probabilities required for the 0.4 threshold")
        copy_probability_prediction_to_output(probability_path, nnunet_input, output_path)


def main():
    parser = argparse.ArgumentParser(description="Run ICHSeg nnU-Net inference for one NIfTI file.")
    parser.add_argument("--input", required=False)
    parser.add_argument("--output", required=False)
    parser.add_argument("--folds", default=default_folds_text())
    parser.add_argument("--device", default=os.environ.get("ICHSEG_DEVICE"))
    parser.add_argument("--step-size", type=float, default=default_step_size())
    parser.add_argument("--disable-tta", action="store_true", default=default_disable_tta())
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()

    if args.prepare_only:
        model_folder = prepare_model_folder()
        print(json.dumps({"status": "success", "model_folder": str(model_folder)}, ensure_ascii=False))
        return

    if not args.input or not args.output:
        parser.error("--input and --output are required unless --prepare-only is used")

    run_prediction(
        input_path=args.input,
        output_path=args.output,
        folds=parse_folds(args.folds),
        device=args.device,
        disable_tta=args.disable_tta,
        step_size=args.step_size,
    )
    print(json.dumps({"status": "success", "output": str(Path(args.output))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
