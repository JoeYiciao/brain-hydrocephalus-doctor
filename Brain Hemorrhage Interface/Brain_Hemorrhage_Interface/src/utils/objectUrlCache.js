export const createObjectUrlCache = (maxEntries, revokeObjectUrl = URL.revokeObjectURL) => {
    const entries = new Map();

    return {
        has: (key) => entries.has(key),
        read: (key) => {
            if (!entries.has(key)) return null;

            const url = entries.get(key);
            entries.delete(key);
            entries.set(key, url);
            return url;
        },
        remember: (key, url) => {
            if (entries.has(key)) {
                revokeObjectUrl(url);
                return entries.get(key);
            }

            entries.set(key, url);
            while (entries.size > maxEntries) {
                const [oldestKey, oldestUrl] = entries.entries().next().value;
                revokeObjectUrl(oldestUrl);
                entries.delete(oldestKey);
            }
            return url;
        },
        clear: () => {
            entries.forEach((url) => revokeObjectUrl(url));
            entries.clear();
        },
    };
};
