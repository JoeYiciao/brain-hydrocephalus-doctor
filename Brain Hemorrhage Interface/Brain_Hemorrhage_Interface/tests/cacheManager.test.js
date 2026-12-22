import assert from "node:assert/strict";
import test from "node:test";

import { getCacheData } from "../src/utils/cacheManager.js";

const createStorage = () => {
    const values = new Map();
    return {
        get length() {
            return values.size;
        },
        getItem: (key) => values.get(key) ?? null,
        key: (index) => [...values.keys()][index] ?? null,
        removeItem: (key) => values.delete(key),
        setItem: (key, value) => values.set(key, String(value)),
    };
};

test("rejects browser analysis data from the previous cache version", () => {
    const previousStorage = globalThis.localStorage;
    const storage = createStorage();
    Object.defineProperty(globalThis, "localStorage", {
        configurable: true,
        value: storage,
    });

    try {
        const cacheKey = "brain_analysis_55_5mm";
        storage.setItem(
            cacheKey,
            JSON.stringify({ version: "1.27.0", timestamp: 1, data: { anatomyData: [] } }),
        );

        assert.equal(getCacheData(cacheKey), null);
        assert.equal(storage.getItem(cacheKey), null);
    } finally {
        if (previousStorage === undefined) {
            delete globalThis.localStorage;
        } else {
            Object.defineProperty(globalThis, "localStorage", {
                configurable: true,
                value: previousStorage,
            });
        }
    }
});
