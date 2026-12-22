import assert from "node:assert/strict";
import test from "node:test";

import { createObjectUrlCache } from "../src/utils/objectUrlCache.js";

test("evicts the least recently used URL and releases it", () => {
    const releasedUrls = [];
    const cache = createObjectUrlCache(2, (url) => releasedUrls.push(url));

    cache.remember("first", "blob:first");
    cache.remember("second", "blob:second");
    assert.equal(cache.read("first"), "blob:first");
    cache.remember("third", "blob:third");

    assert.equal(cache.has("first"), true);
    assert.equal(cache.has("second"), false);
    assert.deepEqual(releasedUrls, ["blob:second"]);
});

test("releases duplicate and cleared URLs exactly once", () => {
    const releasedUrls = [];
    const cache = createObjectUrlCache(2, (url) => releasedUrls.push(url));

    cache.remember("slice", "blob:kept");
    assert.equal(cache.remember("slice", "blob:duplicate"), "blob:kept");
    cache.clear();
    cache.clear();

    assert.deepEqual(releasedUrls, ["blob:duplicate", "blob:kept"]);
});
