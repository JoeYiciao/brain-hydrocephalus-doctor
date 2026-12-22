export const getAnatomyKey = (item, index = 0) =>
    item?.key || item?.name || `anatomy-${index}`;

export const defaultVisibleAnatomyKeys = (items) =>
    (Array.isArray(items) ? items : [])
        .map((item, index) => ({ item, key: getAnatomyKey(item, index) }))
        .filter(({ item }) => item?.default_enabled !== false)
        .map(({ key }) => key);

export const toggleAnatomyVisibilityKey = (keys, key) => {
    const current = Array.isArray(keys) ? keys : [];
    return current.includes(key)
        ? current.filter((item) => item !== key)
        : [...current, key];
};

export const toggleLayerVisible = (visible) => !visible;
