import * as THREE from "three";
import { useMemo } from "react";
import GenericModel from "./GenericModel";
import { getAnatomyColor } from "../../utils/anatomyColors";

const isCandidateStructure = (item) => item?.key?.includes("candidate");

const getAnatomyOpacity = (item) => {
    // Keep the skull readable as bone while leaving enough transparency for
    // ventricular comparison underneath it.
    if (item?.key === "skull") return 0.31;

    const sourceOpacity = Number(item?.opacity);
    if (isCandidateStructure(item)) {
        return Math.min(Math.max(Number.isFinite(sourceOpacity) ? sourceOpacity : 0.3, 0.3), 0.36);
    }

    return Math.max(Number.isFinite(sourceOpacity) ? sourceOpacity : 0.56, 0.56);
};

const createSceneTransform = (dimensions, spacing, targetSize = 95) => {
    if (!Array.isArray(dimensions) || !Array.isArray(spacing)) return null;
    if (dimensions.length < 3 || spacing.length < 3) return null;

    const ranges = [
        Number(dimensions[0]) * Number(spacing[2]),
        Number(dimensions[1]) * Number(spacing[1]),
        Number(dimensions[2]) * Number(spacing[0]),
    ];
    if (ranges.some((value) => !Number.isFinite(value) || value <= 0)) return null;

    const center = [ranges[0] / 2, ranges[1] / 2, ranges[2] / 2];
    const maxDimension = Math.max(...ranges);
    const scale = targetSize / maxDimension;

    const mapSourceToScene = ([z, y, x]) => [
        (x - center[2]) * scale,
        (z - center[0]) * scale,
        -(y - center[1]) * scale,
    ];

    return { ranges, center, scale, mapSourceToScene };
};

const normalizeSceneModels = (models, targetSize = 95, transform = null) => {
    if (transform) {
        return models.map((model) => {
            if (!model?.vertices?.length || !model?.faces?.length) return model;
            return {
                ...model,
                vertices: model.vertices.map((vertex) =>
                    transform.mapSourceToScene(vertex),
                ),
            };
        });
    }

    const allVertices = models
        .filter((model) => model?.vertices?.length && model?.faces?.length)
        .flatMap((model) => model.vertices);

    if (allVertices.length === 0) return models;

    const sourceMin = [Infinity, Infinity, Infinity];
    const sourceMax = [-Infinity, -Infinity, -Infinity];
    allVertices.forEach(([x, y, z]) => {
        sourceMin[0] = Math.min(sourceMin[0], x);
        sourceMin[1] = Math.min(sourceMin[1], y);
        sourceMin[2] = Math.min(sourceMin[2], z);
        sourceMax[0] = Math.max(sourceMax[0], x);
        sourceMax[1] = Math.max(sourceMax[1], y);
        sourceMax[2] = Math.max(sourceMax[2], z);
    });

    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    allVertices.forEach(([x, y, z]) => {
        min[0] = Math.min(min[0], x);
        min[1] = Math.min(min[1], y);
        min[2] = Math.min(min[2], z);
        max[0] = Math.max(max[0], x);
        max[1] = Math.max(max[1], y);
        max[2] = Math.max(max[2], z);
    });

    const center = [
        (min[0] + max[0]) / 2,
        (min[1] + max[1]) / 2,
        (min[2] + max[2]) / 2,
    ];
    const maxDimension = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2]);
    const scale = maxDimension > 0 ? targetSize / maxDimension : 1;

    return models.map((model) => {
        if (!model?.vertices?.length || !model?.faces?.length) return model;
        return {
            ...model,
            vertices: model.vertices.map(([x, y, z]) => {
                const nx = (x - center[0]) * scale;
                const ny = (y - center[1]) * scale;
                const nz = (z - center[2]) * scale;
                return [nz, nx, -ny];
            }),
        };
    });
};

const smoothModelData = (model, iterations = 2, strength = 0.28) => {
    if (!model?.vertices?.length || !model?.faces?.length) return model;

    const neighbors = Array.from({ length: model.vertices.length }, () => new Set());
    model.faces.forEach(([a, b, c]) => {
        neighbors[a]?.add(b);
        neighbors[a]?.add(c);
        neighbors[b]?.add(a);
        neighbors[b]?.add(c);
        neighbors[c]?.add(a);
        neighbors[c]?.add(b);
    });

    let vertices = model.vertices.map((vertex) => [...vertex]);
    for (let iteration = 0; iteration < iterations; iteration += 1) {
        vertices = vertices.map((vertex, index) => {
            const connected = [...neighbors[index]];
            if (connected.length === 0) return vertex;

            const average = connected.reduce(
                (sum, neighborIndex) => {
                    const neighbor = vertices[neighborIndex];
                    return [
                        sum[0] + neighbor[0],
                        sum[1] + neighbor[1],
                        sum[2] + neighbor[2],
                    ];
                },
                [0, 0, 0],
            ).map((value) => value / connected.length);

            return [
                vertex[0] + (average[0] - vertex[0]) * strength,
                vertex[1] + (average[1] - vertex[1]) * strength,
                vertex[2] + (average[2] - vertex[2]) * strength,
            ];
        });
    }

    return {
        ...model,
        vertices,
    };
};

const limitModelFaces = (model, maxFaces = 16000) => {
    if (!model?.faces?.length || model.faces.length <= maxFaces) return model;
    const step = model.faces.length / maxFaces;
    const faces = Array.from({ length: maxFaces }, (_, index) =>
        model.faces[Math.floor(index * step)],
    ).filter(Boolean);
    return { ...model, faces };
};

const ModelContent = ({
    brainData,
    lesionData,
    skullData,
    intracranialData,
    anatomyData = [],
    showLesion = true,
    dimensions,
    spacing,
}) => {
    const sceneTransform = useMemo(
        () => createSceneTransform(dimensions, spacing, 95),
        [dimensions, spacing],
    );
    const anatomyMeshModels = useMemo(
        () =>
            (Array.isArray(anatomyData) ? anatomyData : [])
                .map((item) => {
                    const mesh = item?.mesh || item;
                    if (!mesh?.vertices?.length || !mesh?.faces?.length) return null;
                    return {
                        ...mesh,
                        key: item.key,
                        name: item.name,
                        english_name: item.english_name,
                        color: item.color,
                        opacity: item.opacity,
                    };
                })
                .filter(Boolean),
        [anatomyData],
    );
    const normalizedModels = useMemo(
        () => normalizeSceneModels(
            [brainData, lesionData, skullData, intracranialData, ...anatomyMeshModels],
            95,
            sceneTransform,
        ),
        [brainData, lesionData, skullData, intracranialData, anatomyMeshModels, sceneTransform],
    );
    const sceneBrainData = normalizedModels[0];
    const sceneLesionData = normalizedModels[1];
    const sceneSkullData = normalizedModels[2];
    const sceneIntracranialData = normalizedModels[3];
    const sceneAnatomyData = normalizedModels.slice(4);
    const smoothedLesionData = useMemo(
        () => smoothModelData(sceneLesionData, 4, 0.32),
        [sceneLesionData],
    );
    const smoothedBrainData = useMemo(
        () => smoothModelData(sceneBrainData, 1, 0.1),
        [sceneBrainData],
    );
    const smoothedSkullData = useMemo(
        () => smoothModelData(sceneSkullData, 0, 0),
        [sceneSkullData],
    );
    const thinnedIntracranialData = useMemo(
        () => limitModelFaces(sceneIntracranialData, 14000),
        [sceneIntracranialData],
    );
    const smoothedIntracranialData = useMemo(
        () => smoothModelData(thinnedIntracranialData, 1, 0.08),
        [thinnedIntracranialData],
    );
    const smoothedAnatomyData = useMemo(
        () =>
            sceneAnatomyData.map((item) =>
                item.key === "skull" ? item : smoothModelData(item, 2, 0.16),
            ),
        [sceneAnatomyData],
    );

    return (
        <group>
            {smoothedBrainData && (
                <>
                    <GenericModel
                        modelData={smoothedBrainData}
                        color="#c9effa"
                        opacity={0.16}
                        transparent={true}
                        targetSize={95}
                        normalize={false}
                        roughness={0.7}
                        metallic={0.02}
                        emissive="#0e3448"
                        emissiveIntensity={0.22}
                        side={THREE.DoubleSide}
                        depthWrite={false}
                        renderOrder={1}
                    />
                </>
            )}
            {smoothedIntracranialData && (
                <GenericModel
                    modelData={smoothedIntracranialData}
                    color="#00c2ff"
                    opacity={0.68}
                    transparent={true}
                    targetSize={82}
                    normalize={false}
                    roughness={0.52}
                    metallic={0.02}
                    emissive="#006e8f"
                    emissiveIntensity={0.82}
                    side={THREE.DoubleSide}
                    depthWrite={false}
                    wireframe={true}
                    renderOrder={3}
                />
            )}
            {smoothedAnatomyData.map((item) => {
                const key = item.key || item.name;
                if (item.key === "skull") {
                    return (
                        <GenericModel
                            key={key}
                            modelData={item}
                            color={getAnatomyColor(item)}
                            opacity={getAnatomyOpacity(item)}
                            transparent={true}
                            targetSize={90}
                            normalize={false}
                            roughness={0.84}
                            metallic={0}
                            emissive="#221a10"
                            emissiveIntensity={0.025}
                            side={THREE.DoubleSide}
                            depthWrite={false}
                            flatShading={false}
                            proceduralTexture="bone"
                            renderOrder={2}
                        />
                    );
                }
                return (
                    <GenericModel
                        key={key}
                        modelData={item}
                        color={getAnatomyColor(item)}
                        opacity={getAnatomyOpacity(item)}
                        transparent={true}
                        targetSize={82}
                        normalize={false}
                        roughness={0.58}
                        metallic={0.02}
                        emissive="#0b3242"
                        side={THREE.DoubleSide}
                        depthWrite={false}
                        renderOrder={isCandidateStructure(item) ? 4 : 5}
                    />
                );
            })}
            {smoothedSkullData && (
                <GenericModel
                    modelData={smoothedSkullData}
                    color="#e7ddc8"
                    opacity={0.31}
                    transparent={true}
                    targetSize={90}
                    normalize={false}
                    roughness={0.84}
                    metallic={0}
                    emissive="#221a10"
                    emissiveIntensity={0.025}
                    side={THREE.DoubleSide}
                    depthWrite={false}
                    flatShading={false}
                    proceduralTexture="bone"
                    renderOrder={2}
                />
            )}
            {showLesion && smoothedLesionData && (
                <GenericModel
                    modelData={smoothedLesionData}
                    color="#ff4d4d"
                    opacity={0.72}
                    transparent={true}
                    targetSize={82}
                    normalize={false}
                    roughness={0.62}
                    metallic={0.02}
                    emissive="#8c121c"
                    emissiveIntensity={0.36}
                    side={THREE.FrontSide}
                    depthWrite={true}
                    renderOrder={5}
                />
            )}
        </group>
    );
};

export default ModelContent;
