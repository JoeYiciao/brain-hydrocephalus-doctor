import { getAnatomyKey } from "../../utils/anatomyVisibility";
import { getMaskGroupSelectionState } from "../../utils/maskLayerGroups";

const MaskLayerGroups = ({
    groups,
    visibleKeys,
    expandedGroupKeys,
    onToggleGroupExpanded,
    onToggleGroupVisibility,
    onToggleItem,
    getItemLabel,
    getItemColor,
    t,
    variant = "default",
}) => {
    const expandedKeys = new Set(expandedGroupKeys || []);
    const visibleKeySet = new Set(visibleKeys || []);

    return (
        <div className={`mask-layer-groups mask-layer-groups-${variant}`}>
            {groups.map((group) => {
                const expanded = expandedKeys.has(group.key);
                const selection = getMaskGroupSelectionState(group.items, visibleKeys);
                const label = t?.(group.labelKey, group.fallbackLabel) || group.fallbackLabel;
                const toggleLabel = t?.(
                    "analysis.maskGroups.toggleGroup",
                    "Toggle all masks in this group",
                ) || "Toggle all masks in this group";
                const contentId = `mask-layer-group-${variant}-${group.key}`;

                return (
                    <section className="mask-layer-group" key={group.key}>
                        <div className="mask-layer-group-heading">
                            <button
                                className="mask-layer-group-disclosure"
                                type="button"
                                onClick={() => onToggleGroupExpanded(group.key)}
                                aria-expanded={expanded}
                                aria-controls={contentId}
                            >
                                <span className={`mask-layer-group-chevron ${expanded ? "expanded" : ""}`} aria-hidden="true">›</span>
                                <span className="mask-layer-group-label">{label}</span>
                                <span className="mask-layer-group-count">
                                    {selection.visibleCount}/{selection.totalCount}
                                </span>
                            </button>
                            <button
                                className={`mask-layer-group-toggle ${selection.checked ? "checked" : ""} ${selection.indeterminate ? "indeterminate" : ""}`}
                                type="button"
                                role="checkbox"
                                aria-checked={selection.indeterminate ? "mixed" : selection.checked}
                                aria-label={`${label}: ${toggleLabel}`}
                                onClick={() => onToggleGroupVisibility(group)}
                                disabled={selection.totalCount === 0}
                            >
                                <span aria-hidden="true" />
                            </button>
                        </div>
                        <div
                            id={contentId}
                            className="mask-layer-group-items"
                            role="group"
                            aria-label={label}
                            hidden={!expanded}
                        >
                            {group.items.map((item, index) => {
                                const itemKey = getAnatomyKey(item, index);
                                const visible = visibleKeySet.has(itemKey);
                                return (
                                    <button
                                        className={`mask-layer-item ${visible ? "active" : ""}`}
                                        key={itemKey}
                                        type="button"
                                        onClick={() => onToggleItem(itemKey)}
                                        aria-pressed={visible}
                                    >
                                        <span className={`mask-layer-item-check ${visible ? "active" : ""}`} aria-hidden="true" />
                                        <span className="mask-layer-item-swatch" style={{ backgroundColor: getItemColor(item) }} aria-hidden="true" />
                                        <span>{getItemLabel(item)}</span>
                                    </button>
                                );
                            })}
                        </div>
                    </section>
                );
            })}
        </div>
    );
};

export default MaskLayerGroups;
