# Patient-coordinate display without changing source CT

The source-index mesh and slice renderer previously assumed identity image direction.
Case 37 (LPS direction diag(1,-1,-1)) therefore appeared inverted and its axial
slider ran superior to inferior. Case 36 has positive native axis directions.

Expose read-only SimpleITK image geometry through `/display-geometry/{source_id}`.
Transform every 3D mesh layer from source z,y,x millimetres using the same full
LPS direction matrix, then map LPS to scene left/superior/anterior axes. Correct
the left/right scene markers accordingly. Preserve the small native obliquity.

Keep server slice indices and measurement navigation in source index space.
Map the display slider to source indices and flip the final composite canvas,
including CT and overlays together. For case 36 all 2D mappings remain identity;
for case 37 axial order is reversed and the axial composite is flipped vertically.
No resampling, file rewriting, segmentation, classifier or measurement changes.

Block display while geometry is unavailable instead of guessing direction.
Permuted native planes are explicitly unsupported in the 2D native-slice viewer;
they must not be silently labelled axial/coronal/sagittal. The 3D transform accepts
the full direction matrix.

Validation: actual case 36/37 metadata endpoint, source SHA256 before/after,
unit tests for mesh transforms, obliquity and index mapping; browser test with
an asymmetric red/blue composite verifies pixels, slider endpoints and switching
37 -> 36 -> 37. Production frontend build passed. These checks verify display
geometry, not segmentation accuracy or anatomical ground truth.
