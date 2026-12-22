import { useMemo } from "react";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader";
import * as THREE from "three";

const seededRandom = (seed) => {
    let value = seed >>> 0;
    return () => {
        value = (value * 1664525 + 1013904223) >>> 0;
        return value / 4294967296;
    };
};

const createBoneTextureMaps = () => {
    if (typeof document === "undefined") return {};

    const size = 384;
    const random = seededRandom(1776);
    const colorCanvas = document.createElement("canvas");
    const bumpCanvas = document.createElement("canvas");
    colorCanvas.width = size;
    colorCanvas.height = size;
    bumpCanvas.width = size;
    bumpCanvas.height = size;

    const colorCtx = colorCanvas.getContext("2d");
    const bumpCtx = bumpCanvas.getContext("2d");
    const baseGradient = colorCtx.createLinearGradient(0, 0, size, size);
    baseGradient.addColorStop(0, "#fff7e7");
    baseGradient.addColorStop(0.42, "#e8dcc5");
    baseGradient.addColorStop(1, "#bba98d");
    colorCtx.fillStyle = baseGradient;
    colorCtx.fillRect(0, 0, size, size);
    bumpCtx.fillStyle = "#888";
    bumpCtx.fillRect(0, 0, size, size);

    for (let i = 0; i < 1300; i += 1) {
        const x = random() * size;
        const y = random() * size;
        const radius = 0.7 + random() * 2.2;
        const warm = random() > 0.38;
        const alpha = 0.025 + random() * 0.08;
        colorCtx.fillStyle = warm
            ? `rgba(88, 70, 48, ${alpha})`
            : `rgba(255, 250, 235, ${alpha * 0.85})`;
        colorCtx.beginPath();
        colorCtx.arc(x, y, radius, 0, Math.PI * 2);
        colorCtx.fill();

        bumpCtx.fillStyle = warm
            ? `rgba(42, 42, 42, ${alpha * 1.4})`
            : `rgba(230, 230, 230, ${alpha})`;
        bumpCtx.beginPath();
        bumpCtx.arc(x, y, radius * 0.85, 0, Math.PI * 2);
        bumpCtx.fill();
    }

    for (let i = 0; i < 95; i += 1) {
        const y = random() * size;
        const amplitude = 5 + random() * 20;
        const phase = random() * Math.PI * 2;
        const alpha = 0.015 + random() * 0.035;
        colorCtx.strokeStyle = `rgba(97, 77, 52, ${alpha})`;
        colorCtx.lineWidth = 0.6 + random() * 1.4;
        bumpCtx.strokeStyle = `rgba(52, 52, 52, ${alpha * 1.7})`;
        bumpCtx.lineWidth = colorCtx.lineWidth;

        for (const ctx of [colorCtx, bumpCtx]) {
            ctx.beginPath();
            for (let x = -12; x <= size + 12; x += 8) {
                const waveY =
                    y +
                    Math.sin(x * 0.026 + phase) * amplitude +
                    Math.sin(x * 0.071 + phase * 0.6) * amplitude * 0.22;
                if (x === -12) ctx.moveTo(x, waveY);
                else ctx.lineTo(x, waveY);
            }
            ctx.stroke();
        }
    }

    const colorTexture = new THREE.CanvasTexture(colorCanvas);
    colorTexture.colorSpace = THREE.SRGBColorSpace;
    colorTexture.wrapS = THREE.RepeatWrapping;
    colorTexture.wrapT = THREE.RepeatWrapping;
    colorTexture.repeat.set(2.4, 1.7);
    colorTexture.anisotropy = 4;

    const bumpTexture = new THREE.CanvasTexture(bumpCanvas);
    bumpTexture.wrapS = THREE.RepeatWrapping;
    bumpTexture.wrapT = THREE.RepeatWrapping;
    bumpTexture.repeat.copy(colorTexture.repeat);
    bumpTexture.anisotropy = 4;

    return { map: colorTexture, bumpMap: bumpTexture, roughnessMap: bumpTexture };
};

const applySphericalUvs = (geometry) => {
    const position = geometry.getAttribute("position");
    if (!position || position.count === 0) return;
    geometry.computeBoundingBox();
    const center = new THREE.Vector3();
    geometry.boundingBox.getCenter(center);
    const uv = new Float32Array(position.count * 2);

    for (let index = 0; index < position.count; index += 1) {
        const x = position.getX(index) - center.x;
        const y = position.getY(index) - center.y;
        const z = position.getZ(index) - center.z;
        const radius = Math.max(Math.sqrt(x * x + y * y + z * z), 1e-6);
        uv[index * 2] = 0.5 + Math.atan2(z, x) / (Math.PI * 2);
        uv[index * 2 + 1] = Math.acos(THREE.MathUtils.clamp(y / radius, -1, 1)) / Math.PI;
    }

    geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
};

const GenericModel = ({
    modelData,
    color,
    opacity,
    transparent,
    targetSize = 70,
    normalize = true,
    metallic = 0.1,
    roughness = 0.5,
    emissive = "#000000",
    emissiveIntensity = 0.5,
    blending = THREE.NormalBlending,
    wireframe = false,
    side = THREE.DoubleSide,
    depthWrite,
    renderOrder = 0,
    flatShading = false,
    proceduralTexture = null,
}) => {
    const shouldWriteDepth = depthWrite ?? !transparent;
    const textureMaps = useMemo(
        () => (proceduralTexture === "bone" ? createBoneTextureMaps() : {}),
        [proceduralTexture],
    );
    const sharedMaterial = useMemo(
        () =>
            new THREE.MeshStandardMaterial({
                color: color,
                transparent: transparent,
                opacity: opacity,
                roughness: roughness,
                metalness: metallic,
                emissive: emissive,
                emissiveIntensity,
                side,
                blending: blending,
                depthWrite: shouldWriteDepth,
                wireframe,
                flatShading,
                map: textureMaps.map || null,
                bumpMap: textureMaps.bumpMap || null,
                bumpScale: proceduralTexture === "bone" ? 0.82 : 0,
                roughnessMap: textureMaps.roughnessMap || null,
            }),
        [
            color,
            transparent,
            opacity,
            roughness,
            metallic,
            emissive,
            emissiveIntensity,
            blending,
            wireframe,
            side,
            shouldWriteDepth,
            flatShading,
            proceduralTexture,
            textureMaps,
        ],
    );

    const obj = useMemo(() => {
        if (!modelData) return null;

        if (typeof modelData === "string") {
            const loader = new OBJLoader();
            const parsedObj = loader.parse(modelData);
            parsedObj.traverse((child) => {
                if (child.isMesh) {
                    child.material = sharedMaterial;
                    child.renderOrder = renderOrder;
                }
            });
            return parsedObj;
        }

        if (
            typeof modelData === "object" &&
            Array.isArray(modelData.vertices) &&
            Array.isArray(modelData.faces) &&
            modelData.vertices.length > 0 &&
            modelData.faces.length > 0
        ) {
            const geometry = new THREE.BufferGeometry();
            const vertices = new Float32Array(modelData.vertices.flat());
            const indices = new Uint32Array(modelData.faces.flat());
            geometry.setAttribute("position", new THREE.BufferAttribute(vertices, 3));
            geometry.setIndex(new THREE.BufferAttribute(indices, 1));
            geometry.computeVertexNormals();
            geometry.computeBoundingBox();
            if (proceduralTexture) {
                applySphericalUvs(geometry);
            }

            if (normalize && geometry.boundingBox) {
                const center = new THREE.Vector3();
                const size = new THREE.Vector3();
                geometry.boundingBox.getCenter(center);
                geometry.boundingBox.getSize(size);

                const maxDimension = Math.max(size.x, size.y, size.z);
                if (maxDimension > 0) {
                    const scale = targetSize / maxDimension;
                    geometry.translate(-center.x, -center.y, -center.z);
                    geometry.scale(scale, scale, scale);
                    geometry.rotateX(-Math.PI / 2);
                }
            }

            const mesh = new THREE.Mesh(geometry, sharedMaterial);
            mesh.renderOrder = renderOrder;
            return mesh;
        }

        return null;
    }, [modelData, sharedMaterial, targetSize, normalize, renderOrder, proceduralTexture]);

    if (!obj) return null;
    return <primitive object={obj} />;
};

export default GenericModel;
