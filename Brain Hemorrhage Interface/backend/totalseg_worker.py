import importlib
import json
import re
from pathlib import Path
import sys
import traceback


def _run_task(totalsegmentator, input_path, output_path, task, device):
    if task == "brain_skull":
        totalsegmentator(
            input_path,
            output_path,
            task="total",
            roi_subset=["brain", "skull"],
            ml=True,
            nr_thr_resamp=1,
            nr_thr_saving=1,
            quiet=True,
            device=device,
            robust_crop=True,
        )
    elif task in {"ventricle_parts", "brain_structures"}:
        totalsegmentator(
            input_path,
            output_path,
            task=task,
            ml=True,
            nr_thr_resamp=1,
            nr_thr_saving=1,
            quiet=True,
            device=device,
            robust_crop=True,
        )
    else:
        raise ValueError(f"Unsupported TotalSegmentator task: {task}")


def _run_tasks(totalsegmentator, input_path, output_dir, tasks, device):
    outputs = {}
    errors = {}
    for task in tasks:
        output_path = output_dir / f"{task}.nii.gz"
        try:
            _run_task(totalsegmentator, input_path, output_path, task, device)
            if output_path.exists():
                outputs[task] = str(output_path)
            else:
                errors[task] = "did not create an output file"
        except Exception as task_error:
            # Keep the first real traceback visible when upstream reports only worker death.
            print(re.sub(r'aca_[A-Za-z0-9_-]+', '[REDACTED]', traceback.format_exc()), file=sys.stderr)
            errors[task] = re.sub(r'aca_[A-Za-z0-9_-]+', '[REDACTED]', str(task_error))
        except SystemExit as task_exit:
            # The upstream license check exits instead of raising Exception.
            # Preserve preceding public-model outputs and report this task missing.
            errors[task] = (
                f"TotalSegmentator stopped task {task} (exit {task_exit.code}); "
                "check its model and license configuration."
            )
    return outputs, errors


def main():
    config_path = Path(sys.argv[1])
    config = json.loads(config_path.read_text(encoding="utf-8"))
    totalseg_root = Path(config["totalseg_root"])
    sys.path.insert(0, str(totalseg_root))

    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    input_path = Path(config["input_path"])
    device = config.get("device") or "cpu"
    outputs = {}
    errors = {}
    notes = []

    try:
        # Load the scientific DLLs before PyTorch's native thread runtime.
        # Reversing this order can also crash this Windows build at shutdown.
        for module_name in ("numpy", "scipy", "sklearn", "pandas", "pyarrow", "SimpleITK"):
            importlib.import_module(module_name)
        import torch
        torch.get_num_threads()
        # The upstream API selects CUDA before lazily importing nnU-Net.
        # On Windows that can break native dependency loading (1114/6714).
        # Set its path environment and preload dependencies before GPU discovery.
        from totalsegmentator.config import setup_nnunet
        setup_nnunet()
        importlib.import_module("totalsegmentator.nnunet")
        from totalsegmentator.python_api import totalsegmentator

        outputs, errors = _run_tasks(
            totalsegmentator,
            input_path,
            output_dir,
            config.get("tasks", []),
            device,
        )

        manifest = {
            "status": (
                "success"
                if not errors
                else "partial_success"
                if outputs
                else "error"
            ),
            "device": device,
            "outputs": outputs,
            "errors": errors,
            "notes": notes,
        }
        Path(config["manifest_path"]).write_text(
            json.dumps(manifest, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:
        error_manifest = {
            "status": "error",
            "device": device,
            "outputs": outputs,
            "errors": errors,
            "notes": notes,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            Path(config["manifest_path"]).write_text(
                json.dumps(error_manifest, ensure_ascii=False),
                encoding="utf-8",
            )
        finally:
            print(error_manifest["traceback"], file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
