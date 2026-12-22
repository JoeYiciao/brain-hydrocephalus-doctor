const unavailableReasonsZh = {
    missing_skull_mask: "缺少頭骨遮罩",
    missing_venous_sinuses_mask: "缺少靜脈竇／大腦鐮候選遮罩",
    missing_septum_pellucidum_mask: "缺少透明隔遮罩",
    input_geometry_mismatch: "輸入遮罩與來源 CT 幾何不一致",
    insufficient_central_falx_support: "中央大腦鐮候選支撐不足",
    insufficient_continuous_falx_support: "找不到連續且足夠的大腦鐮候選區",
    ambiguous_lateral_falx_support: "大腦鐮候選區左右分支無法可靠區分",
    insufficient_balanced_falx_support: "大腦鐮候選區太少或太零碎",
    insufficient_superior_inferior_span: "大腦鐮候選區的上下高度不足，無法建立 3D 中線平面",
    insufficient_anterior_posterior_span: "大腦鐮候選區的前後跨度不足",
    insufficient_falx_surface_rank: "大腦鐮候選區近似一條線，無法穩定建立平面",
    unstable_falx_plane_inliers: "大腦鐮候選平面的穩定支撐比例不足",
    excessive_falx_plane_residual: "大腦鐮候選區與擬合平面的誤差過大",
    excessive_falx_support_thickness: "大腦鐮候選區太厚或左右分離，無法建立可靠平面",
    disconnected_midline_plane: "理論中線平面無法形成單一連續區域",
    invalid_midline_plane_orientation: "理論中線平面方向無效",
    midline_plane_rendering_failed: "理論中線平面無法建立為完整 3D 平面",
    non_sagittal_falx_plane: "候選平面的方向不符合中線面",
    missing_robust_falx_endpoints: "找不到穩定的前、後大腦鐮候選端點",
    empty_theoretical_midline_plane_mask: "理論中線平面不在有效影像範圍內",
    falx_endpoint_plane_direction_conflict: "前後端點走向與 3D 平面不一致",
    invalid_theoretical_midline_plane: "理論中線平面資料無效",
    no_valid_septum_midline_observations: "透明隔中心線沒有可量測的點",
};

const unavailableReasonsEn = {
    missing_skull_mask: "Skull mask unavailable",
    missing_venous_sinuses_mask: "Venous sinus / falx proxy mask unavailable",
    missing_septum_pellucidum_mask: "Septum pellucidum mask unavailable",
    input_geometry_mismatch: "Input mask geometry does not match the source CT",
    insufficient_central_falx_support: "Insufficient central falx-proxy support",
    insufficient_continuous_falx_support: "No sufficiently continuous falx-proxy support is available",
    ambiguous_lateral_falx_support: "Lateral falx-proxy branches cannot be distinguished reliably",
    insufficient_balanced_falx_support: "Falx-proxy support is too sparse or fragmented",
    insufficient_superior_inferior_span: "Falx-proxy height is insufficient for a 3D midline plane",
    insufficient_anterior_posterior_span: "Falx-proxy anterior-posterior span is insufficient",
    insufficient_falx_surface_rank: "Falx-proxy support is line-like and cannot define a stable plane",
    unstable_falx_plane_inliers: "Falx-proxy plane has insufficient stable inliers",
    excessive_falx_plane_residual: "Falx-proxy plane residual is too large",
    excessive_falx_support_thickness: "Falx-proxy support is too thick or split laterally for a reliable plane",
    disconnected_midline_plane: "The theoretical midline plane cannot form one connected region",
    invalid_midline_plane_orientation: "The theoretical midline plane orientation is invalid",
    midline_plane_rendering_failed: "The theoretical midline plane cannot be rendered as a complete 3D plane",
    non_sagittal_falx_plane: "Candidate plane is not sagittal",
    missing_robust_falx_endpoints: "Stable anterior and posterior falx-proxy endpoints are unavailable",
    empty_theoretical_midline_plane_mask: "The theoretical midline plane lies outside the valid image extent",
    falx_endpoint_plane_direction_conflict: "Endpoint direction conflicts with the 3D plane",
    invalid_theoretical_midline_plane: "Theoretical midline plane is invalid",
    no_valid_septum_midline_observations: "No measurable septum centre point is available",
};

export const getMidlineUnavailableReasonText = (reason, language = "zh-TW") => {
    const unavailableReasons = language?.startsWith("en")
        ? unavailableReasonsEn
        : unavailableReasonsZh;
    return unavailableReasons[reason] || reason || "";
};

const planeQualityLabels = (source, english) => {
    const plane = source?.theoretical_midline_plane || {};
    const labels = [];
    if (plane.source === "totalsegmentator_venous_sinuses_dural_folds_falx_proxy") {
        labels.push(english
            ? "Source: TotalSegmentator venous sinus / dural-fold falx proxy"
            : "來源：TotalSegmentator 靜脈竇／硬腦膜褶的大腦鐮候選區");
    }
    const normal = Array.isArray(plane.normal_physical_xyz)
        ? plane.normal_physical_xyz.map(Number)
        : [];
    if (normal.length === 3 && normal.every(Number.isFinite)) {
        labels.push(english
            ? `Plane normal (patient L/P/S) ${normal.map((value) => value.toFixed(3)).join(" / ")}`
            : `平面法線（病人左／後／上）${normal.map((value) => value.toFixed(3)).join("／")}`);
    }
    const inlierFraction = Number(plane.inlier_fraction);
    const residualP95 = Number(plane.residual_p95_mm);
    const apSpan = Number(plane.anterior_posterior_span_mm);
    const siSpan = Number(plane.superior_inferior_span_mm);
    if (Number.isFinite(inlierFraction)) {
        labels.push(english
            ? `Stable support ${Math.round(inlierFraction * 100)}%`
            : `穩定支撐 ${Math.round(inlierFraction * 100)}%`);
    }
    if (Number.isFinite(residualP95)) {
        labels.push(english
            ? `Fit residual P95 ${residualP95.toFixed(2)} mm`
            : `擬合殘差 P95 ${residualP95.toFixed(2)} mm`);
    }
    if (Number.isFinite(apSpan) && Number.isFinite(siSpan)) {
        labels.push(english
            ? `Support span ${apSpan.toFixed(1)} × ${siSpan.toFixed(1)} mm`
            : `支撐跨度 ${apSpan.toFixed(1)} × ${siSpan.toFixed(1)} mm`);
    }
    return labels;
};

export const getMidlineShiftPresentation = (status, language = "zh-TW") => {
    const source = status || {};
    const english = language?.startsWith("en");
    const warnings = Array.isArray(source.warnings) ? [...source.warnings] : [];
    if (source.available && source.version !== "falx-plane-v3") {
        return {
            available: false,
            value: english ? "Unavailable" : "無法量測",
            direction: english
                ? "This is a legacy midline result. Rebuild the 3D theoretical midline plane."
                : "這是舊中線結果，請重新建立 3D 理論中線平面",
            slice: null,
            p95: null,
            warnings,
            quality: [],
        };
    }
    if (source.reason === "input_geometry_mismatch") {
        const mismatchKeys = Array.isArray(source.geometry_mismatch_keys)
            ? source.geometry_mismatch_keys.filter(Boolean)
            : [];
        if (mismatchKeys.length) {
            warnings.push(
                english
                    ? `Geometry mismatch inputs: ${mismatchKeys.join(", ")}`
                    : `幾何不一致的輸入：${mismatchKeys.join("、")}`,
            );
        }
    }
    if (!source.available) {
        const reasonText = getMidlineUnavailableReasonText(source.reason, language);
        return {
            available: false,
            value: english ? "Unavailable" : "無法量測",
            direction: reasonText && reasonText !== source.reason
                ? reasonText
                : (english ? "Measurement unavailable" : "量測資料不足"),
            slice: null,
            p95: null,
            warnings,
            quality: [],
        };
    }

    const directionLabels = english
        ? { left: "Shifted left", right: "Shifted right", midline: "On midline" }
        : { left: "向左偏移", right: "向右偏移", midline: "位於中線" };
    const sourceSliceIndex = Number(source.source_slice_index);
    const hasSourceSlice = Number.isInteger(sourceSliceIndex) && sourceSliceIndex >= 0;
    const p95Distance = Number(source.p95_distance_mm);
    return {
        available: true,
        value: `${Number(source.max_distance_mm || 0).toFixed(2)} mm`,
        direction: directionLabels[source.direction]
            || (english ? "Direction unavailable" : "方向無法判定"),
        slice: hasSourceSlice
            ? english
                ? `Axial slice ${sourceSliceIndex + 1}`
                : `第 ${sourceSliceIndex + 1} 張 axial 切片`
            : null,
        p95: Number.isFinite(p95Distance) ? `P95 ${p95Distance.toFixed(2)} mm` : null,
        warnings,
        quality: planeQualityLabels(source, english),
    };
};

export const resolveSliceNavigationRequest = (request, sourceId, sliceCount) => {
    if (!request || request.sourceId !== sourceId) return null;
    const requestedIndex = Number(request.index);
    const count = Number(sliceCount);
    if (!Number.isInteger(requestedIndex) || requestedIndex < 0 || !Number.isFinite(count)) {
        return null;
    }
    return Math.min(requestedIndex, Math.max(Math.trunc(count) - 1, 0));
};
