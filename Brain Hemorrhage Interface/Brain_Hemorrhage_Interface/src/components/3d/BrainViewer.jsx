import { useEffect, useMemo, useRef, useState, Suspense } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, Stage, PerspectiveCamera, Text } from "@react-three/drei";
import ModelContent from "./ModelContent";
import useDisplayGeometry from "../../hooks/useDisplayGeometry";
import ZoomLogger from "./ZoomLogger";
import MaskLayerGroups from "../common/MaskLayerGroups";
import useMaskGroupExpansion from "../../hooks/useMaskGroupExpansion";
import { getAnatomyColor } from "../../utils/anatomyColors";
import {
    defaultVisibleAnatomyKeys,
    getAnatomyKey,
    toggleAnatomyVisibilityKey,
    toggleLayerVisible,
} from "../../utils/anatomyVisibility";
import {
    buildMaskLayerGroups,
    toggleMaskGroupVisibility,
} from "../../utils/maskLayerGroups";

const OrientationMarkers = ({ t }) => {
    const labels = [
        { text: t("clinical.analysis.orientationSuperior"), position: [0, 66, 0], color: "#77ddff" },
        { text: t("clinical.analysis.orientationInferior"), position: [0, -66, 0], color: "#77ddff" },
        { text: t("clinical.analysis.orientationLeft"), position: [76, 0, 0], color: "#b6e8f8" },
        { text: t("clinical.analysis.orientationRight"), position: [-76, 0, 0], color: "#b6e8f8" },
        { text: t("clinical.analysis.orientationAnterior"), position: [0, -46, 76], color: "#ff7c7c" },
        { text: t("clinical.analysis.orientationPosterior"), position: [0, 18, -76], color: "#ff7c7c" },
    ];

    return (
        <group>
            <axesHelper args={[58]} />
            {labels.map((label) => (
                <Text
                    key={label.text}
                    position={label.position}
                    fontSize={3.4}
                    color={label.color}
                    anchorX="center"
                    anchorY="middle"
                    outlineWidth={0.12}
                    outlineColor="#0c1c2b"
                >
                    {label.text}
                </Text>
            ))}
        </group>
    );
};

const getAnatomyLabel = (item, language) =>
    language?.startsWith("en")
        ? item?.english_name || item?.name || item?.key
        : item?.name || item?.english_name || item?.key;

const BrainViewer = ({
    sourceId,
    lesionData,
    anatomyData = [],
    dimensions,
    spacing,
    lesionStats,
    isVisible = true,
    t,
    language,
}) => {
    const {geometry, error: geometryError} = useDisplayGeometry(sourceId);
    const zoomTextRef = useRef(null);
    const [hiddenAnatomyKeys, setHiddenAnatomyKeys] = useState(() => new Set());
    const [expandedMaskGroupKeys, toggleMaskGroupExpanded] = useMaskGroupExpansion();
    const [showLesion, setShowLesion] = useState(true);

    let modeText = t("clinical.analysis.modeVolumetric");

    const anatomyItems = useMemo(
        () => (Array.isArray(anatomyData) ? anatomyData : []),
        [anatomyData],
    );
    const anatomySignature = anatomyItems
        .map((item, index) => `${getAnatomyKey(item, index)}:${item.default_enabled !== false ? 1 : 0}`)
        .join("|");

    useEffect(() => {
        const frameId = window.requestAnimationFrame(() => {
            setHiddenAnatomyKeys(new Set(
                anatomyItems
                    .map((item, index) => getAnatomyKey(item, index))
                    .filter((key) => !defaultVisibleAnatomyKeys(anatomyItems).includes(key)),
            ));
        });
        return () => window.cancelAnimationFrame(frameId);
    }, [anatomySignature, anatomyItems]);

    useEffect(() => {
        const frameId = window.requestAnimationFrame(() => setShowLesion(true));
        return () => window.cancelAnimationFrame(frameId);
    }, [sourceId]);

    const visibleAnatomyItems = anatomyItems.filter((item, index) => {
        const key = getAnatomyKey(item, index);
        return !hiddenAnatomyKeys.has(key);
    });
    const visibleAnatomyKeys = visibleAnatomyItems.map((item, index) => getAnatomyKey(item, index));
    const maskLayerGroups = useMemo(() => buildMaskLayerGroups(anatomyItems), [anatomyItems]);

    const hasLesionMesh = Boolean(lesionData?.vertices?.length && lesionData?.faces?.length);
    const showLayerPanel = anatomyItems.length > 0 || hasLesionMesh;

    const toggleAnatomyLayer = (key) => {
        setHiddenAnatomyKeys((prev) => {
            return new Set(toggleAnatomyVisibilityKey([...prev], key));
        });
    };

    const toggleMaskGroup = (group) => {
        setHiddenAnatomyKeys((currentHiddenKeys) => {
            const currentVisibleKeys = anatomyItems
                .map((item, index) => getAnatomyKey(item, index))
                .filter((key) => !currentHiddenKeys.has(key));
            const nextVisibleKeys = new Set(
                toggleMaskGroupVisibility(group.items, currentVisibleKeys),
            );
            return new Set(
                anatomyItems
                    .map((item, index) => getAnatomyKey(item, index))
                    .filter((key) => !nextVisibleKeys.has(key)),
            );
        });
    };

    const hideAllLayers = () => {
        setShowLesion(false);
        setHiddenAnatomyKeys(new Set(
            anatomyItems.map((item, index) => getAnatomyKey(item, index)),
        ));
    };

    const restoreDefaultLayers = () => {
        const defaultKeys = new Set(defaultVisibleAnatomyKeys(anatomyItems));
        setShowLesion(true);
        setHiddenAnatomyKeys(new Set(
            anatomyItems
                .map((item, index) => getAnatomyKey(item, index))
                .filter((key) => !defaultKeys.has(key)),
        ));
    };

    if (!geometry) return <div role="status">{geometryError || "正在讀取影像方向…"}</div>;

    return (
        <div className="brain-viewer-workspace">
            <div className="brain-canvas-container">
                <div className="hud-overlay">
                    <div className="hud-top-left">{t("analysis.view")}: {language?.startsWith("en") ? "Patient coordinates" : "病人座標（可旋轉）"}</div>
                    <div className="hud-top-right">
                        {t("analysis.mode")}: {modeText}
                    </div>
                    <div className="hud-bottom-left">
                        {t("analysis.zoom")}: <span ref={zoomTextRef}>1.0x</span>
                    </div>
                    <div className="hud-bottom-right">{t("analysis.rotation")}: {t("clinical.analysis.freeRotation")}</div>
                </div>

                <Canvas
                    shadows
                    dpr={[1, 1.5]}
                    gl={{ preserveDrawingBuffer: true }}
                    frameloop={isVisible ? "always" : "never"}
                >
                <PerspectiveCamera makeDefault position={[0, 0, 104]} fov={50} />

                <ambientLight intensity={0.36} />
                <pointLight
                    position={[100, 100, 100]}
                    intensity={1.9}
                    color="#ffffff"
                />
                <directionalLight
                    position={[-80, 80, 70]}
                    intensity={1.1}
                    color="#f5fbff"
                />
                <directionalLight
                    position={[90, -20, -60]}
                    intensity={0.55}
                    color="#00c2ff"
                />
                <spotLight
                    position={[0, 100, 0]}
                    angle={0.5}
                    penumbra={1}
                    intensity={1}
                    castShadow
                />
                <Suspense fallback={null}>
                    <Stage
                        environment={null}
                        intensity={0.1}
                        contactShadow={false}
                        adjustCamera={false}
                    >
                        <ModelContent
                            brainData={null}
                            lesionData={lesionData}
                            showLesion={showLesion}
                            skullData={null}
                            intracranialData={null}
                            anatomyData={visibleAnatomyItems}
                            dimensions={dimensions}
                            spacing={spacing}
                            geometry={geometry}
                            lesionStats={lesionStats}
                        />
                        <OrientationMarkers t={t} />
                    </Stage>
                </Suspense>

                    <OrbitControls
                        makeDefault
                        enableZoom={true}
                        minDistance={10}
                        maxDistance={400}
                    />
                    <ZoomLogger zoomRef={zoomTextRef} />
                </Canvas>
            </div>

            {showLayerPanel && (
                <aside
                    className="layer-toggle-panel"
                    aria-label={t("analysis.anatomyLayers", "\u89e3\u5256\u7d50\u69cb")}
                >
                    <header className="layer-shelf-heading">
                        <span>VISIBLE ANATOMY</span>
                        <h3>{t("clinical.analysis.layersAndStructures", "圖層與結構")}</h3>
                    </header>
                    {hasLesionMesh && (
                        <div className="layer-toggle-section">
                            <div className="layer-toggle-title">{t("analysis.modelLayers", "模型圖層")}</div>
                            <div
                                className="layer-toggle-list"
                                role="group"
                                aria-label={t("analysis.modelLayers", "模型圖層")}
                            >
                                <button
                                    className={`layer-toggle-button lesion ${showLesion ? "active" : ""}`}
                                    type="button"
                                    onClick={() => setShowLesion((visible) => toggleLayerVisible(visible))}
                                    aria-pressed={showLesion}
                                >
                                    <span className={`layer-toggle-check ${showLesion ? "active" : ""}`} />
                                    <span className="layer-toggle-swatch" style={{ backgroundColor: "#ff4d4d" }} />
                                    <span>{t("clinical.analysis.suspectedLesionVolume", "疑似出血體積")}</span>
                                </button>
                            </div>
                        </div>
                    )}
                    <div className="layer-toggle-section anatomy-layer-section">
                        <MaskLayerGroups
                            groups={maskLayerGroups}
                            visibleKeys={visibleAnatomyKeys}
                            expandedGroupKeys={expandedMaskGroupKeys}
                            onToggleGroupExpanded={toggleMaskGroupExpanded}
                            onToggleGroupVisibility={toggleMaskGroup}
                            onToggleItem={toggleAnatomyLayer}
                            getItemLabel={(item) => getAnatomyLabel(item, language)}
                            getItemColor={getAnatomyColor}
                            t={t}
                            variant="model"
                        />
                    </div>
                    <div className="layer-shelf-actions">
                        <button type="button" onClick={hideAllLayers}>
                            {t("clinical.analysis.hideAllLayers", "隱藏全部")}
                        </button>
                        <button type="button" onClick={restoreDefaultLayers}>
                            {t("clinical.analysis.restoreDefaultLayers", "恢復預設")}
                        </button>
                    </div>
                </aside>
            )}
        </div>
    );
};

export default BrainViewer;
