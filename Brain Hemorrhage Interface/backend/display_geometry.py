"""Read-only patient-coordinate metadata; never reorient source images or masks."""
import numpy as np

DISPLAY_VERSION = 'patient-display-v1'


def display_geometry(image):
    direction = np.asarray(image.GetDirection(), dtype=float).reshape(3, 3)
    if not np.all(np.isfinite(direction)) or not np.allclose(direction.T @ direction, np.eye(3), atol=1e-4):
        raise ValueError('影像方向矩陣無效，無法安全顯示。')
    # Preserve native, possibly oblique slices. Do not silently relabel a permuted plane.
    native_axes_supported = bool(np.array_equal(np.argmax(np.abs(direction), axis=0), [0, 1, 2]))
    return {
        'version': DISPLAY_VERSION, 'coordinate_system': 'LPS',
        'direction': direction.ravel().tolist(),
        'size_xyz': list(image.GetSize()), 'spacing_xyz': list(image.GetSpacing()),
        'origin_xyz': list(image.GetOrigin()),
        'native_axes_supported': native_axes_supported,
        'axis_signs_xyz': [1 if direction[i, i] >= 0 else -1 for i in range(3)],
    }
