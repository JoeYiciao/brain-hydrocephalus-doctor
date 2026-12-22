// Mesh vertices are source-index millimetres in z,y,x order, not physical LPS.
export function createPatientSceneTransform(dimensions, spacing, geometry, targetSize = 95) {
    if (!Array.isArray(dimensions) || !Array.isArray(spacing) || dimensions.length < 3 || spacing.length < 3) return null;
    const d = geometry?.direction;
    if (!Array.isArray(d) || d.length !== 9 || !d.every(Number.isFinite)) return null;
    const ranges = [dimensions[0] * spacing[2], dimensions[1] * spacing[1], dimensions[2] * spacing[0]];
    if (!ranges.every(v => Number.isFinite(v) && v > 0)) return null;
    const center = ranges.map(v => v / 2);
    const scale = targetSize / Math.max(...ranges);
    const mapSourceToScene = ([z, y, x]) => {
        const q = [x - center[2], y - center[1], z - center[0]];
        const p = [0, 1, 2].map(row => d[row * 3] * q[0] + d[row * 3 + 1] * q[1] + d[row * 3 + 2] * q[2]);
        // +X patient left, +Y superior, +Z anterior. All layers use this transform.
        return [p[0] * scale, p[2] * scale, -p[1] * scale];
    };
    return {ranges, center, scale, mapSourceToScene};
}

export function sliceDisplay(axis, geometry) {
    if (!geometry || geometry.native_axes_supported !== true) return null;
    if (!Array.isArray(geometry.axis_signs_xyz)) return null;
    const [x, y, z] = geometry.axis_signs_xyz;
    if (![x,y,z].every(s => s === 1 || s === -1)) return null;
    if (axis === 'z') return {reverse: z < 0, flipX: x < 0, flipY: y < 0};
    if (axis === 'y') return {reverse: y < 0, flipX: x < 0, flipY: z < 0};
    if (axis === 'x') return {reverse: x < 0, flipX: y < 0, flipY: z < 0};
    return null;
}

// Involution: the same function maps source -> display and display -> source.
export function displaySliceIndex(index, count, reverse) {
    const safe = Math.max(0, Math.min(count - 1, Math.trunc(Number(index) || 0)));
    return reverse ? count - 1 - safe : safe;
}
