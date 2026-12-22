# Exploratory ICHSeg inference HU upper bound 100

At the user's request, compare an inference CT intensity upper bound of 100 HU
against the pretrained 78 HU cap. This deliberately changes only that part of
the intensity normalization previously preserved in ADR 0016. It is an
exploratory input-distribution change, not a demonstrated accuracy improvement.

In the dedicated ICHSeg worker, deep-copy checkpoint plans and override channel
0 percentile_99_5 to 100 before writing the generated inference plans.json.
nnU-Net reads these plans for preprocessing. Regenerating the plans from the
checkpoint must reapply the override consistently. Never mutate the checkpoint
dictionary or write checkpoint_final.pth. Do not modify the shared normalizer or
TotalSegmentator. Source CT files are read-only inputs.

Retain HU lower bound 21, original mean/std, five-fold ensemble, Gaussian
weighting, mirroring, patch size, spacing, step 0.5 and foreground threshold
strictly greater than 0.4. Existing results are retained for comparison.

Tests exercise the actual local CTNormalization implementation with values
below, within and above the window; compare all plan fields except the upper
bound; confirm repeated preparation preserves the override without changing
checkpoint bytes. Segmentation comparison on actual cases requires a new run;
these functional checks do not establish anatomical completeness.
