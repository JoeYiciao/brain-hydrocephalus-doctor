

# Model Card for SwinUNETR Brain Hemorrhage Segmentation

A 3D medical image segmentation model based on Swin Transformer + U-Net architecture for automated detection and segmentation of intracranial hemorrhage from CT scans.

## Model Details

### Model Description

This is a **SwinUNETR (Swin Transformer + U-Net)** model fine-tuned specifically for **brain hemorrhage segmentation** from 3D CT scans. The model leverages the power of Vision Transformers (specifically Swin Transformer) for hierarchical feature extraction combined with U-Net's decoder architecture for pixel-wise segmentation.

The model processes volumetric NIfTI (.nii, .nii.gz) CT scans and outputs binary segmentation masks identifying hemorrhagic regions with high precision. It's designed to assist radiologists in rapid triage and analysis of critical brain trauma cases.

- **Developed by:** Muhammed Kerem Demirbent
- **Model date:** January 2026
- **Model type:** 3D Medical Image Segmentation (Swin Transformer + U-Net)
- **Language(s):** Python, Javascript
- **License:** Research and Educational Use Only (Not for Clinical Deployment)

### Model Sources

- **Repository:** [GitHub - Brain_Hemorrhage_Segmentation_With_NIFTI](https://github.com/MuhammedKeremDemirbent/Brain_Hemorrhage_Segmentation_With_NIFTI)
- **Paper:** Based on "Swin UNETR: Swin Transformers for Semantic Segmentation of Brain Tumors in MRI Images" (MONAI)
- **Dataset:** PhysioNet CT-ICH + Hugging Face BHSD

## Uses

### Direct Use

This model is intended for:

1. **Research and Educational Purposes**
   - Academic studies on medical image analysis
   - Benchmarking segmentation algorithms
   - Teaching AI applications in radiology

2. **Computer-Aided Detection (CAD) Prototyping**
   - Rapid triage tool for emergency departments
   - Second-opinion system for radiologists
   - Preliminary analysis before expert review

3. **Dataset Annotation Assistance**
   - Semi-automated labeling of hemorrhage regions
   - Quality control for manual annotations

### Downstream Use

The model architecture can be adapted for future applications (not currently implemented):

- **Transfer Learning:** Fine-tune for other brain pathology segmentation tasks:
  - Brain tumors (gliomas, meningiomas)
  - Ischemic stroke lesions
  - Multiple sclerosis lesions
  
- **Multi-Class Extension:** Extend to classify hemorrhage subtypes:
  - Subdural hematoma
  - Epidural hematoma
  - Intraparenchymal hemorrhage
  - Subarachnoid hemorrhage
  
- **Clinical Integration (Future):**
  - PACS (Picture Archiving and Communication Systems) integration
  - HL7/DICOM workflow automation
  - Real-time hospital deployment

> [!NOTE]
> These are **potential applications** for researchers and developers who want to extend this work. They are not part of the current implementation.

### Out-of-Scope Use

⚠️ **This model should NOT be used for:**
- **Clinical diagnosis without expert oversight** - Not FDA/CE approved
- **Automatic treatment decisions** - Requires radiologist validation
- **Non-brain medical imaging** - Trained specifically on brain CT
- **MRI scans** - Optimized for CT Hounsfield Unit ranges

## Bias, Risks, and Limitations

### Technical Limitations
- **False Positives:** Calcifications and bone artifacts can sometimes be misclassified
- **Domain Shift:** Performance may degrade on CT scanners from manufacturers not in training data
- **Slice Thickness Variation:** Trained on resampled data; thick-slice CT scans may perform poorly

## Bias, Risks, and Limitations

### Data Limitations
- **Limited Dataset Availability:** Publicly available 3D NIfTI datasets for brain hemorrhage are extremely scarce compared to 2D medical images. The model is trained on a limited number of volumes (~265 patients), which restricts its generalization capability.
- **Data Imbalance:** Despite augmentation, the number of samples with specific hemorrhage subtypes (e.g., small epidural hematomas) is low compared to the background class.
- **Synthetic Data Usage:** To overcome data scarcity, synthetic data augmentation was utilized, which may introduce non-physiological patterns.

### Technical Limitations (NIfTI Challenges)
- **High Resource Consumption:** 3D volumetric data (NIfTI) is significantly larger in file size compared to standard 2D images. This results in high GPU VRAM usage and storage requirements during both training and inference.
- **Preprocessing Complexity:** Working with NIfTI format (.nii.gz) requires complex preprocessing steps (orientation alignment, voxel resampling, Hounsfield Unit windowing) that are prone to implementation errors if not handled correctly.
- **Computational Latency:** Due to the large volume of data per patient (3D matrices), inference times are slower than typical 2D segmentation models.

### Risks
- **Over-reliance:** Users may trust model output without verification.
- **False Negatives:** Small hemorrhages might be missed due to resolution downsampling required to fit the volumes into GPU memory.

### Recommendations

Users should:
1. Always have board-certified radiologists review model outputs
2. Use as a triage/screening tool, not definitive diagnosis
3. Validate on local data before deployment
4. Monitor performance continuously in production
5. Do NOT use for legal/forensic purposes without validation

## How to Get Started with the Model

### Installation

```powershell
git clone https://github.com/sarahouo227/Brain_Hemorrhage_Segmentation_With_NIFTI.git
cd Brain_Hemorrhage_Segmentation_With_NIFTI
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

### Usage

Start the maintained web interface with `start_braining.bat`, open `http://127.0.0.1:5174`, and upload a NIfTI file. For scripted validation, use the maintained utilities under `scripts/` and the repeatable checks documented in `WINDOWS_SETUP.txt`.

## Training Details

### Training Data

**Dataset:** Custom curated dataset combining:
- **PhysioNet CT-ICH (v1.3.1):** Computed Tomography Images for Intracranial Hemorrhage Detection
- **Hugging Face BHSD:** Brain Hemorrhage Segmentation Dataset

**Dataset Statistics:**
- Total patients: 265
- Hemorrhage cases: ~215
- No Hemorrhage cases: ~50 (augmented with synthetic data)
- Train/Test split: 80% / 20%
- Data format: NIfTI (.nii.gz)
- Input dimensions: Resampled to 512x512x32 voxels
- Intensity range: Hounsfield Units (HU) clipped to [0, 100]

See [datasetcard.md](datasetcard.md) for complete dataset documentation.

### Training Procedure

#### Preprocessing

1. **DICOM → NIfTI Conversion:** Raw DICOM slices converted to volumetric NIfTI format
2. **Slice Equalization:** Variable-depth scans resampled to fixed 32 slices (z-axis)
3. **Intensity Windowing:** HU values clipped to [0, 100] range (brain window)
4. **Augmentation:**
   - Random affine transformations
   - Intensity shift and scaling

#### Training Hyperparameters

```python
Model Architecture:
  - in_channels: 1
  - out_channels: 2 (background, hemorrhage)
  - feature_size: 48
  - patch_size: (2, 2, 2)
  - drop_rate: 0.10
  - attn_drop_rate: 0.10
  - use_checkpoint: True (gradient checkpointing)

Loss Function:
  - Type: DiceFocalLoss
  - lambda_dice: 1.0
  - lambda_focal: 1.0
  - class_weights: [0.15, 0.85] (background, hemorrhage)

Optimizer:
  - Type: Adam (AMSGrad variant)
  - Learning rate: 2e-4
  - Weight decay: 1e-5 (L2 regularization)
  - Betas: (0.9, 0.999)

Scheduler:
  - Type: ReduceLROnPlateau
  - Mode: 'max' (track validation Dice)
  - Factor: 0.8
  - Patience: 4 epochs

Training:
  - Epochs: 200
  - Batch size: 4 (3D volumes)
  - Hardware: NVIDIA GPU with CUDA
```

**Training regime:** Mixed precision (FP16) training using PyTorch AMP

#### Speeds, Sizes, Times

- **Training time:** ~6 hours on NVIDIA A100
- **Inference time:** ~15-20 seconds per nifti files on GPU if you use interface just 4-5 seconds per nifti files.
- **Model size:** ~62.1 million parameters (~240 MB checkpoint file)

## Evaluation

### Testing Data, Factors & Metrics

#### Testing Data

The test set consists of **50 patients** (%20 of dataset) held out during training:
- 44 hemorrhage cases
- 6 control cases


#### Factors

Evaluation stratified by:
- **Hemorrhage size:** Small (<100 px³), Medium (100-1500 px³), Large (>1500 px³)
- **CT quality:** Standard vs. low-dose scans

#### Metrics

Primary metrics:
- **Dice Similarity Coefficient (DSC):** Measures overlap between prediction and ground truth
- **Sensitivity (Recall):** Hemorrhage detection rate
- **Specificity:** True negative rate
- **Precision:** Positive predictive value
- **Hausdorff Distance (HD95):** Boundary accuracy
- **Volumetric Error:** Absolute volume difference

### Results

| Metric | Value |
|--------|-------|
| **Mean Dice Score** | 0.76 |
| **Loss Score** | 0.11 |

#### Summary

The SwinUNETR model achieves a **Test Dice Score of 0.76**, demonstrating effective segmentation capability for intracranial hemorrhage tasks. The low loss score (0.11) indicates that the model has successfully converged and learned to distinguish hemorrhagic regions from background tissue with good consistency.

## Model Examination

### Interpretability

The model includes **Grad-CAM visualization** to highlight regions contributing to hemorrhage predictions. This allows clinicians to:
- Understand model focus areas
- Validate plausible detections
- Identify potential false positives

Additionally, an **uncertainty map** is generated showing regions where the model confidence is low , indicating ambiguous areas requiring expert review.

## Technical Specifications  

### Model Architecture and Objective

**Architecture:** SwinUNETR (Swin Transformer + U-Net Residual)

**Key Components:**
1. **Encoder:** Swin Transformer with shifted windows for efficient self-attention
   - 4 hierarchical stages with decreasing spatial resolution
   - Patch embedding: 3D patches of size 2×2×2
   - Feature dimensions: 48 (configurable)

2. **Decoder:** U-Net style decoder with skip connections
   - Transposed convolutions for upsampling
   - Concatenation with encoder features
   - Residual connections for gradient flow

3. **Output Head:** 1×1×1 convolution → Softmax (2 channels)

**Objective:** Minimize DiceFocalLoss combining:
- Dice Loss: Maximize overlap (region-based)
- Focal Loss: Focus on hard-to-classify pixels (pixel-based)

### Compute Infrastructure

#### Hardware
**Training:**
- GPU: NVIDIA A100 (40GB or 80GB)
- RAM: 64 GB system memory (Recommended for 3D data loading)
- Storage: 100 GB (Dataset + Checkpoints + Logs)

**Inference (Backend API):**
- GPU: NVIDIA RTX 3060 / GTX 1080 or better (8GB+ VRAM) - **Recommended**
- CPU: Intel i7 / AMD Ryzen 7 (8+ cores) - **Fallback (Slow)**
- RAM: 16 GB minimum (32 GB recommended for large NIfTI files)

#### Software

```
Core Framework:
  - Python 3.10+
  - PyTorch 2.0+
  - CUDA 11.7+ / cuDNN 8+

Medical Imaging:
  - MONAI 1.2+
  - NiBabel 5.0+
  - SimpleITK 2.2+

Backend (API):
  - FastAPI 0.104+
  - Uvicorn 0.24+

Visualization:
  - Trimesh 4.0+
  - scikit-image 0.21+

Frontend:
  - React 19.2+
  - Three.js 0.182+
  - Vite 7.2+
```

### Disclaimer

⚠️ **IMPORTANT LEGAL NOTICE:**

This model is a **research prototype** developed for educational and academic purposes. It is **NOT approved by regulatory agencies** (FDA, CE, etc.) and **MUST NOT be used for clinical decision-making** without validation by licensed medical professionals.

The developers assume **NO LIABILITY** for any consequences arising from the use of this model in clinical or commercial settings. All inference results must be verified by board-certified radiologists.

### Acknowledgments

- MONAI Framework for medical imaging tools
- PhysioNet and Hugging Face for dataset access
