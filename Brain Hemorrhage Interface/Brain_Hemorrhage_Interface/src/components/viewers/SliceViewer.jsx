import { useState, useEffect, useMemo, useRef, useCallback } from "react";
import {
    LuMaximize2,
    LuMinimize2,
    LuPanelRightClose,
    LuPanelRightOpen,
    LuRotateCcw,
    LuZoomIn,
    LuZoomOut,
} from "react-icons/lu";
import useDisplayGeometry from "../../hooks/useDisplayGeometry";
import { sliceDisplay, displaySliceIndex } from "../../utils/patientDisplay";
import MaskLayerGroups from "../common/MaskLayerGroups";
import useMaskGroupExpansion from "../../hooks/useMaskGroupExpansion";
import { getAnatomyColor } from "../../utils/anatomyColors";
import {
    defaultVisibleAnatomyKeys,
    toggleAnatomyVisibilityKey,
} from "../../utils/anatomyVisibility";
import { createObjectUrlCache } from "../../utils/objectUrlCache";
import { resolveSliceNavigationRequest } from "../../utils/midlineShiftPresentation";
import {
    getSliceControlsPresentation,
    toggleSliceControls,
} from "../../utils/sliceControlsPresentation";
import {
    buildMaskLayerGroups,
    toggleMaskGroupVisibility,
} from "../../utils/maskLayerGroups";

const MAX_CLIENT_SLICE_CACHE = 96;
const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

const axisOptions = [
    { axis: "z", nameKey: "slice.axial", fallback: "Axial", spacingIndex: 2 },
    { axis: "y", nameKey: "slice.coronal", fallback: "Coronal", spacingIndex: 1 },
    { axis: "x", nameKey: "slice.sagittal", fallback: "Sagittal", spacingIndex: 0 },
];

const getAnatomyLabel = (item, language) =>
    language?.startsWith("en")
        ? item?.english_name || item?.name || item?.key
        : item?.name || item?.english_name || item?.key;

const buildSliceUrl = ({
    activeUrl,
    activeAxis,
    index,
    showMask,
    sourceId,
    showAnatomy,
    anatomyKeys,
}) => {
    const params = new URLSearchParams({
        axis: activeAxis,
        index: String(index),
        overlay: String(showMask),
    });
    if (sourceId) params.set("source_id", sourceId);
    if (showAnatomy) {
        params.set("anatomy_overlay", "true");
        if (anatomyKeys?.length) params.set("anatomy_keys", anatomyKeys.join(","));
    }
    return `${activeUrl}/get_slice?${params.toString()}`;
};

const buildBatchUrl = ({
    activeUrl,
    activeAxis,
    activeIndex,
    activeCount,
    direction,
    showMask,
    sourceId,
    showAnatomy,
    anatomyKeys,
}) => {
    const backwardLookahead = direction < 0 ? 18 : 5;
    const forwardLookahead = direction < 0 ? 5 : 18;
    const start = Math.max(0, activeIndex - backwardLookahead);
    const end = Math.min(Math.max(activeCount - 1, 0), activeIndex + forwardLookahead);
    const params = new URLSearchParams({
        axis: activeAxis,
        center: String(activeIndex),
        start: String(start),
        end: String(end),
        overlay: String(showMask),
    });
    if (sourceId) params.set("source_id", sourceId);
    if (showAnatomy) {
        params.set("anatomy_overlay", "true");
        if (anatomyKeys?.length) params.set("anatomy_keys", anatomyKeys.join(","));
    }
    return `${activeUrl}/get_slices_batch?${params.toString()}`;
};

const getSliceCacheKey = ({ activeAxis, index, showMask, sourceId, showAnatomy, anatomyKeys }) =>
    `${sourceId || "current"}|${activeAxis}|${index}|${showMask ? 1 : 0}|${showAnatomy ? 1 : 0}|${(anatomyKeys || []).join(",")}`;

const base64ToObjectUrl = (base64Image) => {
    const binary = window.atob(base64Image);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) {
        bytes[index] = binary.charCodeAt(index);
    }
    return URL.createObjectURL(new Blob([bytes], { type: "image/png" }));
};

const SliceViewer = ({
    sourceId = null,
    dimensions = [0, 0, 0],
    spacing = [1, 1, 1],
    anatomyData = [],
    navigationRequest = null,
    isFocused = false,
    onToggleFocus,
    t,
    language,
}) => {
    const [activeAxis, setActiveAxis] = useState("z");
    const [indexByAxis, setIndexByAxis] = useState({ z: 0, y: 0, x: 0 });
    const [imageUrl, setImageUrl] = useState(null);
    const [hasRenderedSlice, setHasRenderedSlice] = useState(false);
    const [showMask, setShowMask] = useState(true);
    const [visibleAnatomyKeys, setVisibleAnatomyKeys] = useState([]);
    const [expandedMaskGroupKeys, toggleMaskGroupExpanded] = useMaskGroupExpansion();
    const [sliceToolsOpen, setSliceToolsOpen] = useState(false);
    const [zoom, setZoom] = useState(1);
    const [pan, setPan] = useState({ x: 0, y: 0 });
    const zoomRef = useRef(1);
    const canvasRef = useRef(null);
    const imageContainerRef = useRef(null);
    const imageDecodeSeqRef = useRef(0);
    const lastDrawnUrlRef = useRef(null);
    const moveDirectionRef = useRef(1);
    const pendingIndexRef = useRef(null);
    const frameRequestRef = useRef(null);
    const dragStateRef = useRef(null);
    const sliceUrlCache = useMemo(
        () => createObjectUrlCache(MAX_CLIENT_SLICE_CACHE),
        [],
    );
    const activeUrl = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
    const anatomyItems = useMemo(
        () => (Array.isArray(anatomyData) ? anatomyData : []).filter((item) => item?.key),
        [anatomyData],
    );
    const maskLayerGroups = useMemo(
        () => buildMaskLayerGroups(anatomyItems),
        [anatomyItems],
    );
    const sortedVisibleAnatomyKeys = useMemo(
        () => [...visibleAnatomyKeys].sort(),
        [visibleAnatomyKeys],
    );
    const showAnatomy = anatomyItems.length > 0 && sortedVisibleAnatomyKeys.length > 0;
    const controlsPresentation = getSliceControlsPresentation({
        isFocused,
        requestedOpen: sliceToolsOpen,
    });

    const dimensionZ = Number(dimensions?.[0]) || 0;
    const dimensionY = Number(dimensions?.[1]) || 0;
    const dimensionX = Number(dimensions?.[2]) || 0;
    const axisCounts = useMemo(
        () => ({ z: dimensionZ, y: dimensionY, x: dimensionX }),
        [dimensionZ, dimensionY, dimensionX],
    );
    const initialVisibleAnatomyKeys = useMemo(
        () => defaultVisibleAnatomyKeys(anatomyItems),
        [anatomyItems],
    );

    const {geometry, error: geometryError} = useDisplayGeometry(sourceId);
    const display = sliceDisplay(activeAxis, geometry);
    const flipX = display?.flipX || false;
    const flipY = display?.flipY || false;
    const activeCount = Math.max(axisCounts[activeAxis] || 1, 1);
    const activeIndex = Math.min(indexByAxis[activeAxis] || 0, activeCount - 1);
    const activeOption =
        axisOptions.find((option) => option.axis === activeAxis) || axisOptions[0];
    const sliceThickness = Number(spacing?.[activeOption.spacingIndex]) || 1;
    const displayIndex = displaySliceIndex(activeIndex, activeCount, display?.reverse);
    const title = `${t?.(activeOption.nameKey) || activeOption.fallback} (${displayIndex + 1}/${activeCount}) - ${t?.("slice.thickness") || "Thickness"} ${sliceThickness.toFixed(2)} mm`;
    const cacheScopeKey = `${sourceId || "current"}|${activeAxis}|${showMask ? 1 : 0}|${showAnatomy ? 1 : 0}|${sortedVisibleAnatomyKeys.join(",")}|${axisCounts.z}x${axisCounts.y}x${axisCounts.x}`;

    const readCachedUrl = useCallback((cacheKey) => sliceUrlCache.read(cacheKey), [sliceUrlCache]);

    const rememberSliceUrl = useCallback(
        (cacheKey, url) => sliceUrlCache.remember(cacheKey, url),
        [sliceUrlCache],
    );

    const clearSliceCache = useCallback(() => sliceUrlCache.clear(), [sliceUrlCache]);

    const clearCanvas = () => {
        const canvas = canvasRef.current;
        if (!canvas) return;
        const context = canvas.getContext("2d");
        if (!context) return;
        context.clearRect(0, 0, canvas.width, canvas.height);
        lastDrawnUrlRef.current = null;
        setHasRenderedSlice(false);
    };

    const paintImageToCanvas = useCallback((image) => {
        const canvas = canvasRef.current;
        const container = canvas?.parentElement;
        if (!canvas || !container) return;

        const displayWidth = Math.max(1, container.clientWidth);
        const displayHeight = Math.max(1, container.clientHeight);
        const pixelRatio = window.devicePixelRatio || 1;
        const canvasWidth = Math.round(displayWidth * pixelRatio);
        const canvasHeight = Math.round(displayHeight * pixelRatio);

        if (canvas.width !== canvasWidth || canvas.height !== canvasHeight) {
            canvas.width = canvasWidth;
            canvas.height = canvasHeight;
        }

        const context = canvas.getContext("2d");
        if (!context) return;
        context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
        context.clearRect(0, 0, displayWidth, displayHeight);
        context.imageSmoothingEnabled = true;
        context.imageSmoothingQuality = "high";

        const fitScale = Math.min(displayWidth / image.naturalWidth, displayHeight / image.naturalHeight);
        const targetWidth = image.naturalWidth * fitScale * zoom;
        const targetHeight = image.naturalHeight * fitScale * zoom;
        const maxPanX = Math.max(0, (targetWidth - displayWidth) / 2);
        const maxPanY = Math.max(0, (targetHeight - displayHeight) / 2);
        const offsetX = (displayWidth - targetWidth) / 2 + clamp(pan.x, -maxPanX, maxPanX);
        const offsetY = (displayHeight - targetHeight) / 2 + clamp(pan.y, -maxPanY, maxPanY);
        context.save();
        context.translate(offsetX + (flipX ? targetWidth : 0), offsetY + (flipY ? targetHeight : 0));
        context.scale(flipX ? -1 : 1, flipY ? -1 : 1);
        context.drawImage(image, 0, 0, targetWidth, targetHeight);
        context.restore();
        setHasRenderedSlice(true);
    }, [pan.x, pan.y, zoom, flipX, flipY, geometry]);

    const drawSliceUrl = useCallback((url) => {
        if (!url) return;
        lastDrawnUrlRef.current = url;
        const decodeSeq = imageDecodeSeqRef.current + 1;
        imageDecodeSeqRef.current = decodeSeq;
        const image = new Image();
        image.decoding = "async";
        image.onload = () => {
            if (decodeSeq !== imageDecodeSeqRef.current) return;
            paintImageToCanvas(image);
        };
        image.src = url;
    }, [paintImageToCanvas]);

    useEffect(() => {
        const frameId = window.requestAnimationFrame(() => {
            setIndexByAxis({
                z: Math.max(0, Math.floor((axisCounts.z || 1) / 2)),
                y: Math.max(0, Math.floor((axisCounts.y || 1) / 2)),
                x: Math.max(0, Math.floor((axisCounts.x || 1) / 2)),
            });
        });
        return () => window.cancelAnimationFrame(frameId);
    }, [axisCounts.z, axisCounts.y, axisCounts.x]);

    useEffect(() => {
        const safeIndex = resolveSliceNavigationRequest(
            navigationRequest,
            sourceId,
            axisCounts.z,
        );
        if (safeIndex === null) return;
        const frameId = window.requestAnimationFrame(() => {
            setActiveAxis("z");
            setIndexByAxis((current) => ({ ...current, z: safeIndex }));
            const requestedAnatomyKey = navigationRequest?.anatomyKey;
            if (requestedAnatomyKey && anatomyItems.some((item) => item.key === requestedAnatomyKey)) {
                setVisibleAnatomyKeys((current) => (
                    current.includes(requestedAnatomyKey)
                        ? current
                        : [...current, requestedAnatomyKey]
                ));
            }
            zoomRef.current = 1;
            setZoom(1);
            setPan({ x: 0, y: 0 });
        });
        return () => window.cancelAnimationFrame(frameId);
    }, [navigationRequest, sourceId, axisCounts.z, anatomyItems]);

    useEffect(() => {
        const frameId = window.requestAnimationFrame(() => {
            setVisibleAnatomyKeys(initialVisibleAnatomyKeys);
        });
        return () => window.cancelAnimationFrame(frameId);
    }, [initialVisibleAnatomyKeys]);

    useEffect(() => {
        const frameId = window.requestAnimationFrame(() => {
            clearSliceCache();
            setImageUrl(null);
            clearCanvas();
        });
        return () => window.cancelAnimationFrame(frameId);
    }, [cacheScopeKey, clearSliceCache]);

    useEffect(() => {
        return () => {
            clearSliceCache();
            if (frameRequestRef.current) {
                window.cancelAnimationFrame(frameRequestRef.current);
            }
        };
    }, [clearSliceCache]);

    useEffect(() => {
        drawSliceUrl(imageUrl);
    }, [drawSliceUrl, imageUrl]);

    useEffect(() => {
        const container = canvasRef.current?.parentElement;
        if (!container || typeof ResizeObserver === "undefined") return undefined;
        const observer = new ResizeObserver(() => {
            if (lastDrawnUrlRef.current) drawSliceUrl(lastDrawnUrlRef.current);
        });
        observer.observe(container);
        return () => observer.disconnect();
    }, [drawSliceUrl]);

    useEffect(() => {
        const cacheKey = getSliceCacheKey({
            activeAxis,
            index: activeIndex,
            showMask,
            sourceId,
            showAnatomy,
            anatomyKeys: sortedVisibleAnatomyKeys,
        });
        const cachedUrl = readCachedUrl(cacheKey);
        if (cachedUrl) {
            const frameId = window.requestAnimationFrame(() => setImageUrl(cachedUrl));
            return () => window.cancelAnimationFrame(frameId);
        }

        const controller = new AbortController();
        const timer = window.setTimeout(async () => {
            try {
                const res = await fetch(
                    buildSliceUrl({
                        activeUrl,
                        activeAxis,
                        index: activeIndex,
                        showMask,
                        sourceId,
                        showAnatomy,
                        anatomyKeys: sortedVisibleAnatomyKeys,
                    }),
                    { signal: controller.signal },
                );
                if (!res.ok) return;
                const blob = await res.blob();
                if (controller.signal.aborted) return;
                const url = rememberSliceUrl(cacheKey, URL.createObjectURL(blob));
                setImageUrl(url);
            } catch (error) {
                if (error.name !== "AbortError") console.error(error);
            }
        }, 0);

        return () => {
            window.clearTimeout(timer);
            controller.abort();
        };
    }, [activeIndex, activeAxis, activeUrl, showMask, sourceId, showAnatomy, sortedVisibleAnatomyKeys, readCachedUrl, rememberSliceUrl]);

    useEffect(() => {
        const controller = new AbortController();
        const timer = window.setTimeout(async () => {
            const cacheFetchedSlice = async (sliceIndex) => {
                const cacheKey = getSliceCacheKey({
                    activeAxis,
                    index: sliceIndex,
                    showMask,
                    sourceId,
                    showAnatomy,
                    anatomyKeys: sortedVisibleAnatomyKeys,
                });
                if (sliceUrlCache.has(cacheKey)) return;

                const res = await fetch(
                    buildSliceUrl({
                        activeUrl,
                        activeAxis,
                        index: sliceIndex,
                        showMask,
                        sourceId,
                        showAnatomy,
                        anatomyKeys: sortedVisibleAnatomyKeys,
                    }),
                    { signal: controller.signal },
                );
                if (!res.ok) return;
                const blob = await res.blob();
                if (controller.signal.aborted) return;
                rememberSliceUrl(cacheKey, URL.createObjectURL(blob));
            };

            const warmNearbyWithIndividualRequests = async () => {
                const direction = moveDirectionRef.current;
                const offsets =
                    direction < 0
                        ? [-18, -17, -16, -15, -14, -13, -12, -11, -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5]
                        : [-5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18];
                const candidates = offsets
                    .map((offset) => activeIndex + offset)
                    .filter((index) => index >= 0 && index < activeCount);
                await Promise.all(candidates.map((sliceIndex) => cacheFetchedSlice(sliceIndex)));
            };

            try {
                const res = await fetch(
                    buildBatchUrl({
                        activeUrl,
                        activeAxis,
                        activeIndex,
                        activeCount,
                        direction: moveDirectionRef.current,
                        showMask,
                        sourceId,
                        showAnatomy,
                        anatomyKeys: sortedVisibleAnatomyKeys,
                    }),
                    { signal: controller.signal },
                );
                if (!res.ok) {
                    await warmNearbyWithIndividualRequests();
                    return;
                }
                const data = await res.json();
                if (controller.signal.aborted || !Array.isArray(data.slices)) return;

                data.slices.forEach((item) => {
                    const cacheKey = getSliceCacheKey({
                        activeAxis,
                        index: item.index,
                        showMask,
                        sourceId,
                        showAnatomy,
                        anatomyKeys: sortedVisibleAnatomyKeys,
                    });
                    if (sliceUrlCache.has(cacheKey)) return;
                    rememberSliceUrl(cacheKey, base64ToObjectUrl(item.image));
                });
            } catch (error) {
                if (error.name !== "AbortError") console.error(error);
            }
        }, 45);

        return () => {
            window.clearTimeout(timer);
            controller.abort();
        };
    }, [activeIndex, activeAxis, activeCount, activeUrl, showMask, sourceId, showAnatomy, sortedVisibleAnatomyKeys, rememberSliceUrl, sliceUrlCache]);

    const updateIndex = (value) => {
        const nextIndex = Number.parseInt(value, 10);
        const safeNextIndex = Number.isNaN(nextIndex) ? 0 : nextIndex;
        const currentIndex = indexByAxis[activeAxis] || 0;
        const direction = Math.sign(safeNextIndex - currentIndex);
        if (direction !== 0) moveDirectionRef.current = direction;
        pendingIndexRef.current = safeNextIndex;

        if (frameRequestRef.current) return;
        frameRequestRef.current = window.requestAnimationFrame(() => {
            frameRequestRef.current = null;
            const pendingIndex = pendingIndexRef.current;
            pendingIndexRef.current = null;
            setIndexByAxis((current) => ({
                ...current,
                [activeAxis]: pendingIndex ?? 0,
            }));
        });
    };

    const toggleAllAnatomy = () => {
        setVisibleAnatomyKeys((current) =>
            current.length > 0 ? [] : anatomyItems.map((item) => item.key),
        );
    };

    const toggleAnatomyKey = (key) => {
        setVisibleAnatomyKeys((current) => toggleAnatomyVisibilityKey(current, key));
    };

    const toggleMaskGroup = (group) => {
        setVisibleAnatomyKeys((current) => toggleMaskGroupVisibility(group.items, current));
    };

    const setSliceZoom = useCallback((nextZoom) => {
        const requestedZoom = typeof nextZoom === "function"
            ? nextZoom(zoomRef.current)
            : nextZoom;
        const safeZoom = clamp(Number(requestedZoom) || 1, 1, 4);
        zoomRef.current = safeZoom;
        setZoom(safeZoom);
        if (safeZoom === 1) setPan({ x: 0, y: 0 });
    }, []);

    const resetSliceZoom = () => setSliceZoom(1);

    const handleSlicePointerDown = (event) => {
        if (zoom <= 1) return;
        event.currentTarget.setPointerCapture?.(event.pointerId);
        dragStateRef.current = {
            pointerId: event.pointerId,
            startX: event.clientX,
            startY: event.clientY,
            startPan: pan,
        };
    };

    const handleSlicePointerMove = (event) => {
        const dragState = dragStateRef.current;
        if (!dragState || dragState.pointerId !== event.pointerId) return;
        setPan({
            x: dragState.startPan.x + event.clientX - dragState.startX,
            y: dragState.startPan.y + event.clientY - dragState.startY,
        });
    };

    const handleSlicePointerEnd = (event) => {
        if (dragStateRef.current?.pointerId !== event.pointerId) return;
        dragStateRef.current = null;
        event.currentTarget.releasePointerCapture?.(event.pointerId);
    };

    useEffect(() => {
        const container = imageContainerRef.current;
        if (!container) return undefined;

        const handleWheel = (event) => {
            event.preventDefault();
            const multiplier = event.deltaY < 0 ? 1.18 : 1 / 1.18;
            setSliceZoom((currentZoom) => currentZoom * multiplier);
        };

        container.addEventListener("wheel", handleWheel, { passive: false });
        return () => container.removeEventListener("wheel", handleWheel);
    }, [setSliceZoom, geometry]);

    if (!geometry || !display) return <div role="status">{geometryError || (geometry ? "此影像的原生切面方向尚不支援。" : "正在讀取影像方向…")}</div>;

    return (
        <div className={`slice-view-box slice-controls-${controlsPresentation.placement}`}>
            {controlsPresentation.toggleVisible && (
                <button
                    className="slice-tools-toggle"
                    type="button"
                    onClick={() => setSliceToolsOpen((current) => toggleSliceControls(current))}
                    aria-expanded={controlsPresentation.drawerOpen}
                    aria-controls="slice-tools-drawer"
                >
                    {controlsPresentation.drawerOpen
                        ? <LuPanelRightClose aria-hidden="true" />
                        : <LuPanelRightOpen aria-hidden="true" />}
                    <span>{t?.("slice.tools") || "2D tools"}</span>
                </button>
            )}

            <aside
                id="slice-tools-drawer"
                className="slice-tools-drawer"
                hidden={!controlsPresentation.drawerOpen}
                aria-label={t?.("slice.tools") || "2D tools"}
            >
                <div className="slice-toolbar">
                    <div className="slice-tabs">
                        {axisOptions.map((option) => (
                            <button
                                key={option.axis}
                                type="button"
                                className={`slice-tab ${activeAxis === option.axis ? "active" : ""}`}
                                onClick={() => {
                                    setActiveAxis(option.axis);
                                    resetSliceZoom();
                                }}
                            >
                                {t?.(option.nameKey) || option.fallback}
                            </button>
                        ))}
                    </div>
                    <div className="slice-toolbar-actions">
                        {onToggleFocus && (
                            <button
                                className={`slice-focus-button ${isFocused ? "active" : ""}`}
                                type="button"
                                onClick={onToggleFocus}
                                aria-pressed={isFocused}
                                aria-label={isFocused ? t?.("analysis.restoreView") : t?.("analysis.focusView")}
                                title={isFocused ? t?.("analysis.restoreView") : t?.("analysis.focusView")}
                            >
                                {isFocused ? <LuMinimize2 aria-hidden="true" /> : <LuMaximize2 aria-hidden="true" />}
                                <span>{isFocused ? t?.("analysis.restoreView") : t?.("analysis.focusView")}</span>
                            </button>
                        )}
                        {anatomyItems.length > 0 && (
                            <button
                                className={`slice-mask-toggle anatomy-toggle ${showAnatomy ? "active" : ""}`}
                                onClick={toggleAllAnatomy}
                                type="button"
                                aria-pressed={showAnatomy}
                            >
                                {showAnatomy
                                    ? t?.("slice.hideAnatomy") || "Hide anatomy"
                                    : t?.("slice.showAnatomy") || "Show anatomy"}
                            </button>
                        )}
                        <button
                            className={`slice-mask-toggle ${showMask ? "active" : ""}`}
                            onClick={() => setShowMask((value) => !value)}
                            type="button"
                        >
                            {showMask
                                ? t?.("slice.hideMask") || "Hide mask"
                                : t?.("slice.showMask") || "Show mask"}
                        </button>
                    </div>
                </div>

                {anatomyItems.length > 0 && (
                    <div className="slice-anatomy-panel">
                        <MaskLayerGroups
                            groups={maskLayerGroups}
                            visibleKeys={visibleAnatomyKeys}
                            expandedGroupKeys={expandedMaskGroupKeys}
                            onToggleGroupExpanded={toggleMaskGroupExpanded}
                            onToggleGroupVisibility={toggleMaskGroup}
                            onToggleItem={toggleAnatomyKey}
                            getItemLabel={(item) => getAnatomyLabel(item, language)}
                            getItemColor={getAnatomyColor}
                            t={t}
                            variant="slice"
                        />
                    </div>
                )}
            </aside>

            <div className="slice-view-content">
                <div className="slice-header">
                <span className="slice-title">{title}</span>
                <div className="slice-zoom-tools" role="group" aria-label={t?.("analysis.sliceZoomControls") || "CT zoom controls"}>
                    <button
                        type="button"
                        onClick={() => setSliceZoom(zoom / 1.25)}
                        disabled={zoom <= 1}
                        aria-label={t?.("analysis.zoomOut") || "Zoom out"}
                        title={t?.("analysis.zoomOut") || "Zoom out"}
                    >
                        <LuZoomOut aria-hidden="true" />
                    </button>
                    <output className="slice-zoom-value" aria-live="polite">
                        {Math.round(zoom * 100)}%
                    </output>
                    <button
                        type="button"
                        onClick={() => setSliceZoom(zoom * 1.25)}
                        disabled={zoom >= 4}
                        aria-label={t?.("analysis.zoomIn") || "Zoom in"}
                        title={t?.("analysis.zoomIn") || "Zoom in"}
                    >
                        <LuZoomIn aria-hidden="true" />
                    </button>
                    <button
                        type="button"
                        onClick={resetSliceZoom}
                        disabled={zoom === 1 && pan.x === 0 && pan.y === 0}
                        aria-label={t?.("analysis.resetZoom") || "Reset zoom"}
                        title={t?.("analysis.resetZoom") || "Reset zoom"}
                    >
                        <LuRotateCcw aria-hidden="true" />
                    </button>
                </div>
                </div>

                <div
                    ref={imageContainerRef}
                    className={`slice-image-container ${zoom > 1 ? "is-zoomed" : ""}`}
                    onPointerDown={handleSlicePointerDown}
                    onPointerMove={handleSlicePointerMove}
                    onPointerUp={handleSlicePointerEnd}
                    onPointerCancel={handleSlicePointerEnd}
                    onDoubleClick={resetSliceZoom}
                >
                    <canvas
                        ref={canvasRef}
                        className="slice-canvas"
                        aria-label={t?.("clinical.slice.ctSlice") || "CT slice"}
                    />
                    {!hasRenderedSlice && (
                        <div className="spinner"></div>
                    )}
                </div>
                <div className="slice-controls">
                    <input
                        type="range"
                        min="0"
                        max={activeCount - 1}
                        value={displayIndex}
                        onChange={(e) => updateIndex(displaySliceIndex(e.target.value, activeCount, display?.reverse))}
                        className="slice-slider"
                    />
                </div>
            </div>
        </div>
    );
};

export default SliceViewer;
