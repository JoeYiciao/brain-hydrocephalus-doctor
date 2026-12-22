# ICHSeg foreground threshold 0.4, sliding window step 0.5

The user requested an exploratory comparison using the existing ICHSeg weights,
with tile step restored from 0.25 to 0.5 and foreground probability > 0.4 instead
of binary-class argmax. No other model or preprocessing settings are changed.

Keep all five folds, mirroring, Gaussian weighting, input plans, intensity
normalization, checkpoint and geometry handling unchanged. Validate the expected
background=0 / ICH=1 label schema before interpreting foreground channel 1.

Request nnU-Net probability export inside its existing TemporaryDirectory.
After the existing resampling, inverse crop and transpose, threshold the native
source-grid foreground channel with strict > 0.4. Copy source image geometry to
the UInt8 output. Do not threshold an already-binary mask, change the shared
TotalSegmentator label manager or fill holes. Missing or malformed probability
arrays fail explicitly rather than silently falling back to argmax.

The temporary .npz/.pkl intermediates are removed with the prediction directory.
This is not a diagnostic mode or a persistent probability export. Source CT,
existing analysis outputs, classifier and model weights are untouched.

Tests verify threshold boundaries, thin/thick slice geometry, invalid inputs,
source-file hashes, invocation through the actual worker orchestration with a
stub predictor, fixed inference settings and temporary directory cleanup. These
are functional tests, not evidence of improved segmentation accuracy; a new
analysis is required to compare outputs on the same cases.
