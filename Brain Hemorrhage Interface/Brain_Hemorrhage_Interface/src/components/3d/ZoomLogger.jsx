import { useFrame } from "@react-three/fiber";
import * as THREE from "three";

const ZoomLogger = ({ zoomRef }) => {
    useFrame((state) => {
        if (zoomRef.current) {
            const currentDistance = state.camera.position.distanceTo(
                new THREE.Vector3(0, 0, 0),
            );
            let zoomLevel = (180 / currentDistance).toFixed(1);
            if (zoomLevel < 0.1) zoomLevel = 0.1;
            zoomRef.current.innerText = `${zoomLevel}x`;
        }
    });
    return null;
};

export default ZoomLogger;
