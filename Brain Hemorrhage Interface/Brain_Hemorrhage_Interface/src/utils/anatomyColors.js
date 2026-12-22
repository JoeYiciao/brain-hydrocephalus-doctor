// Keep the client legend and 3D materials aligned with the anatomy pipeline.
// These are the original structure colours emitted by backend/anatomy_pipeline.py.
export const LEGACY_ANATOMY_COLORS = Object.freeze({
    ventricle_l: "#a78bfa",
    ventricle_r: "#fb7185",
    theoretical_midline_plane: "#facc15",
    midline_shift_measurement: "#ef4444",
    evans_anterior_horn_measurement: "#f59e0b",
    evans_intracranial_width_measurement: "#22c55e",
    third_ventricle: "#facc15",
    fourth_ventricle: "#f97316",
    blood_restored_third_ventricle: "#2dd4bf",
    blood_restored_fourth_ventricle: "#14b8a6",
    venous_sinuses: "#22d3ee",
    skull: "#e7ddc8",
});

export const getAnatomyColor = (item) => {
    const suppliedColor = typeof item?.color === "string" ? item.color.trim() : "";
    return suppliedColor || LEGACY_ANATOMY_COLORS[item?.key] || "#60a5fa";
};
