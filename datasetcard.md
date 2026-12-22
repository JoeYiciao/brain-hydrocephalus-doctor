---
# Dataset Card
---

# Dataset Card: Brain Hemorrhage Segmentation 3D Data

## 📥 Getting the Dataset

The dataset is **not included** in this repository due to its large size. Please download it from Kaggle:

🔗 **[Download from Kaggle](https://www.kaggle.com/datasets/muhammedkerem/brain-hemorrhage-segmentation-3d-data)**

### Recommended Setup

After downloading from Kaggle, extract the dataset to:

```
Brain_Hemorrhage_Segmentation_With_NIFTI/Dataset/nifti_files_last_data/
```

> **Note:** The `Dataset/` folder is automatically ignored by Git (.gitignore). See the **Dataset Structure** section below for the complete folder organization.

---

<!-- Provide a quick summary of the dataset. -->

There are a total of 265 patient data in the data set. Data is in DICOM format.

## Dataset Details

### Dataset Description

<!-- Provide a longer summary of what this dataset is. -->

While there are nearly 220 bleeding patient data in the dataset, there are also 45 non-bleeding patient data. Synthetic data was used to augment the bleeding-free data. Our data is kept in 3D format and in NIFTI extension folders. Each patient's data is in DICOM format and is entered into the model divided into 32 slices.

- **Curated by:** Muhammed Kerem Demirbent
- **License:** {{ license | default("[More Information Needed]", true)}}

### Dataset Sources

<!-- Provide the basic links for the dataset. -->

- **Paper:** [Brain Hemorrhage Segmentation Dataset (BHSD)](https://huggingface.co/datasets/Wendy-Fly/BHSD)
- **Paper:** [Computed Tomography Images for Intracranial Hemorrhage Detection and Segmentation](https://physionet.org/content/ct-ich/1.3.1/masks/#files-panel)

## Uses

<!-- Address questions around how the dataset is intended to be used. -->

### Direct Use

<!-- This section describes suitable use cases for the dataset. -->

This dataset is designed for research and educational purposes in the field of medical image analysis. Primary use cases include:

- **Semantic Segmentation:** Training and evaluating 3D deep learning models (e.g., U-Net, SwinUNETR) to automatically segment intracranial hemorrhage regions.
- **Medical Object Detection:** Developing algorithms to detect the presence and location of brain bleeds.
- **Computer-Aided Diagnosis (CAD):** Assisting radiologists by highlighting suspicious areas in CT scans.
- **Benchmarking:** Serving as a baseline dataset to compare different segmentation architectures or loss functions.

## Dataset Structure

The dataset is organized following a standard directory structure for medical imaging tasks. All image and label files are in NIfTI format (`.nii.gz`).

- **File Format:** NIfTI (Neuroimaging Informatics Technology Initiative)
- **Data Type:** 3D Volumetric CT Scans
- **Directory Tree:**

```text
Brain_Hemorrhage_Segmentation_With_NIFTI/
└── Dataset/
    └── nifti_files_last_data/
        ├── TrainVolumes/        # Training Images (CT Scans - Input)
        │   ├── cerebral_0_0_0.nii.gz
        │   ├── cerebral_1_0_0.nii.gz
        │   └── ...
        ├── TrainSegmentation/   # Training Labels (Ground Truth - Masks)
        │   ├── cerebral_0_0_0.nii.gz
        │   ├── cerebral_1_0_0.nii.gz
        │   └── ...
        ├── TestVolumes/         # Testing Images (Unseen Data)
        │   ├── cerebral_161_0_0.nii.gz
        │   ├── cerebral_162_0_0.nii.gz
        │   └── ...
        └── TestSegmentation/    # Testing Labels (For Evaluation)
            ├── cerebral_161_0_0.nii.gz
            ├── cerebral_162_0_0.nii.gz
            └── ...
 ```
            
## Dataset Creation

### Source Data

<!-- This section describes the source data (e.g. news text and headlines, social media posts, translated sentences, ...). -->
The dataset is constructed from multiple sources to ensure diversity and robustness:
1.  **Public Repositories:** Retrospective CT scans were curated from **Hugging Face** and **PhysioNet** medical imaging archives.
2.  **Synthetic Data Generation:** To address class imbalance (specifically the scarcity of non-hemorrhagic/control samples), synthetic 3D volumes were generated and added to the training set. This ensures a balanced distribution between positive (bleed) and negative (healthy) classes.

#### Data Collection and Processing

<!-- This section describes the data collection and processing process such as data selection criteria, filtering and normalization methods, tools and libraries used, etc. -->
The raw data underwent a multi-stage preprocessing pipeline:

1.  **Exploratory Data Analysis (EDA):** Initial quality control and visual inspection were performed using **3D Slicer** to verify anatomical orientation and identify artifacts.
2.  **Data Structuring:** Raw NIfTI files were reorganized into a standardized directory structure for efficient loading.
3.  **Spatial Normalization (Slice Equalization):**
    * **Problem:** The raw CT scans had variable depth (different number of slices per patient), which is incompatible with 3D CNN architectures requiring fixed input sizes.
    * **Solution:** All volumes were resampled to a fixed depth (z-axis) using interpolation techniques to standardize the slice count across the entire dataset.
4.  **Serialization:** The processed and resized volumes were saved back into NIfTI format (`.nii.gz`) using the **Nibabel** library, ensuring that the new affine matrices and header information were correctly preserved for the deep learning model.



#### Features and the target

**Features (Input Data):**
The dataset consists of **3D Volumetric CT Scans** stored in NIfTI format.
- **Multi-View:** Since the data is volumetric, it represents the brain anatomy in three orthogonal planes: **Axial (top)**, **Coronal (front)**, and **Sagittal (side)**.
- **Data Type:** Single-channel grayscale intensity values (Hounsfield Units).

**Target Variables:**
The target variable is a **Binary Segmentation Mask** corresponding to each CT volume.
- **Label 1 (Foreground):** Regions identified as Intracranial Hemorrhage (visualized as white areas in segmentation overlays).
- **Label 0 (Background):** Healthy brain tissue and other anatomical structures.

**Project Goal:**
The primary objective of this dataset is to train deep learning models for the **rapid and automated detection** of brain hemorrhages. By enabling early and accurate diagnosis through AI, the project aims to minimize patient mortality and improve clinical outcomes.

<!-- If the dataset contains annotations which are not part of the initial data collection, use this section to describe them. -->

#### Annotation process

<!-- This section describes the annotation process such as annotation tools used in the process, the amount of data annotated, annotation guidelines provided to the annotators, interannotator statistics, annotation validation, etc. -->

The annotation process involves a hybrid approach combining expert manual labeling and synthetic generation:

1.  **Real-World Data (PhysioNet/Hugging Face):**
    - The ground truth segmentation masks for the real CT scans were originally created by board-certified radiologists.
    - The labeling process typically involved semi-automated segmentation tools (e.g., **ITK-SNAP**, **3D Slicer**) followed by manual refinement to ensure pixel-level accuracy of hemorrhage boundaries.
    - **Verification:** During our data curation phase, we visually inspected a random subset of these masks using **3D Slicer** to confirm their alignment with the resampled volumes.

2.  **Synthetic Data Augmentation:**
    - To address the class imbalance (scarcity of hemorrhage cases vs. healthy tissue), synthetic 3D volumes were generated.
    - For these samples, the segmentation masks were generated programmatically alongside the synthetic volumes, ensuring perfect correspondence between the image features and the label masks without human error.

#### Who are the annotators?

<!-- This section describes the people or systems who created the annotations. -->
- **Primary Annotators:** The original clinical annotations were performed by expert radiologists affiliated with the source institutions (PhysioNet and Hugging Face medical repositories).
- **Data Curation & Synthesis:** The standardization, resampling, synthetic data generation, and final dataset compilation were performed by **Muhammed Kerem Demirbent**. 


## Bias, Risks, and Limitations

<!-- This section is meant to convey both technical and sociotechnical limitations. -->
**Bias:**
- **Source Bias:** The real-world data originates from a limited number of medical centers, which may introduce bias towards specific CT scanner manufacturers or acquisition protocols.
- **Synthetic Domain Shift:** While synthetic data helps with class balance, it may not perfectly capture the biological texture and noise patterns of real human tissue, potentially introducing a minor domain gap.

**Risks:**
- **Not for Clinical Use:** This dataset and any models trained on it are strictly for **research and educational purposes**. They are not FDA/CE approved and must not be used for direct patient diagnosis or treatment planning.

**Limitations:**
- **Resolution Loss:** The resampling process (equalizing slice counts) might result in the loss of very small, petechial hemorrhages due to interpolation.
- **Hemorrhage Types:** The dataset treats "Hemorrhage" as a single binary class, without distinguishing between subtypes (e.g., Subdural, Epidural, Intraparenchymal) in the primary labels.



