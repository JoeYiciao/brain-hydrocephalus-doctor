// Cache Manager Utility

const CACHE_PREFIX = 'brain_analysis_';
const CACHE_VERSION = '1.28.0';
const MAX_CACHE_ITEMS = 3;

export const generateCacheKey = (file) => {
    if (!file) return null;
    return `${CACHE_PREFIX}${file.name}_${file.size}_${file.lastModified}`;
};

const createCacheObject = (data) => {
    return {
        version: CACHE_VERSION,
        timestamp: Date.now(),
        fileName: data.fileName,
        data: {
            brainData: data.brainData,
            lesionData: data.lesionData,
            skullData: data.skullData,
            intracranialData: data.intracranialData,
            anatomyData: data.anatomyData || [],
            predictionResult: data.predictionResult,
            dimensions: data.dimensions,
            spacing: data.spacing,
        }
    };
};

export const saveCacheData = (key, data) => {
    try {
        const cacheObject = createCacheObject(data);
        const jsonString = JSON.stringify(cacheObject);

        const sizeInMB = new Blob([jsonString]).size / (1024 * 1024);
        console.log(`💾 Cache kaydediliyor: ${key} (${sizeInMB.toFixed(2)} MB)`);

        try {
            localStorage.setItem(key, jsonString);

            cleanOldCache();

            return true;
        } catch {
            console.warn('⚠️ Storage quota doldu, eski cache temizleniyor...');
            cleanOldCache(true);

            try {
                localStorage.setItem(key, jsonString);
                return true;
            } catch (retryError) {
                console.error('❌ Cache kaydedilemedi (quota exceeded):', retryError);
                return false;
            }
        }
    } catch (error) {
        console.error('❌ Cache kaydetme hatası:', error);
        return false;
    }
};


export const getCacheData = (key) => {
    try {
        const jsonString = localStorage.getItem(key);

        if (!jsonString) {
            return null;
        }

        const cacheObject = JSON.parse(jsonString);

        if (cacheObject.version !== CACHE_VERSION) {
            console.warn('⚠️ Eski cache versiyonu, siliniyor:', key);
            localStorage.removeItem(key);
            return null;
        }

        console.log(`✅ Cache'den yüklendi: ${cacheObject.fileName}`);

        cacheObject.timestamp = Date.now();
        localStorage.setItem(key, JSON.stringify(cacheObject));

        return cacheObject.data;
    } catch (error) {
        console.error('❌ Cache okuma hatası:', error);
        return null;
    }
};

export const cleanOldCache = (aggressive = false) => {
    try {
        const cacheKeys = [];

        for (let i = 0; i < localStorage.length; i++) {
            const key = localStorage.key(i);
            if (key && key.startsWith(CACHE_PREFIX)) {
                try {
                    const item = JSON.parse(localStorage.getItem(key));
                    cacheKeys.push({
                        key,
                        timestamp: item.timestamp || 0,
                        fileName: item.fileName || 'unknown'
                    });
                } catch {
                    localStorage.removeItem(key);
                }
            }
        }

        cacheKeys.sort((a, b) => b.timestamp - a.timestamp);

        const maxItems = aggressive ? Math.floor(MAX_CACHE_ITEMS / 2) : MAX_CACHE_ITEMS;
        if (cacheKeys.length > maxItems) {
            const toDelete = cacheKeys.slice(maxItems);
            toDelete.forEach(item => {
                console.log(`🗑️ Eski cache siliniyor: ${item.fileName}`);
                localStorage.removeItem(item.key);
            });
        }
    } catch (error) {
        console.error('❌ Cache temizleme hatası:', error);
    }
};

export const clearAllCache = () => {
    try {
        let count = 0;
        const keysToDelete = [];

        for (let i = 0; i < localStorage.length; i++) {
            const key = localStorage.key(i);
            if (key && key.startsWith(CACHE_PREFIX)) {
                keysToDelete.push(key);
            }
        }

        keysToDelete.forEach(key => {
            localStorage.removeItem(key);
            count++;
        });

        console.log(`🗑️ ${count} cache silindi`);
        return count;
    } catch (error) {
        console.error('❌ Cache temizleme hatası:', error);
        return 0;
    }
};

export const getCacheInfo = () => {
    try {
        let totalSize = 0;
        let count = 0;
        const items = [];

        for (let i = 0; i < localStorage.length; i++) {
            const key = localStorage.key(i);
            if (key && key.startsWith(CACHE_PREFIX)) {
                const value = localStorage.getItem(key);
                if (value) {
                    const size = new Blob([value]).size;
                    totalSize += size;
                    count++;

                    try {
                        const item = JSON.parse(value);
                        items.push({
                            fileName: item.fileName || 'unknown',
                            timestamp: item.timestamp,
                            sizeInMB: (size / (1024 * 1024)).toFixed(2)
                        });
                    } catch {
                        // Ignore malformed cache metadata while retaining its size in the summary.
                    }
                }
            }
        }

        return {
            count,
            sizeInMB: (totalSize / (1024 * 1024)).toFixed(2),
            items: items.sort((a, b) => b.timestamp - a.timestamp)
        };
    } catch (error) {
        console.error('❌ Cache info hatası:', error);
        return { count: 0, sizeInMB: 0, items: [] };
    }
};

export const hasCache = (key) => {
    try {
        return localStorage.getItem(key) !== null;
    } catch {
        return false;
    }
};
