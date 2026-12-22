import { useState } from "react";

import { DEFAULT_EXPANDED_MASK_GROUP_KEYS } from "../utils/maskLayerGroups";

const useMaskGroupExpansion = () => {
    const [expandedMaskGroupKeys, setExpandedMaskGroupKeys] = useState(
        () => new Set(DEFAULT_EXPANDED_MASK_GROUP_KEYS),
    );

    const toggleMaskGroupExpanded = (groupKey) => {
        setExpandedMaskGroupKeys((current) => {
            const next = new Set(current);
            if (next.has(groupKey)) next.delete(groupKey);
            else next.add(groupKey);
            return next;
        });
    };

    return [expandedMaskGroupKeys, toggleMaskGroupExpanded];
};

export default useMaskGroupExpansion;
