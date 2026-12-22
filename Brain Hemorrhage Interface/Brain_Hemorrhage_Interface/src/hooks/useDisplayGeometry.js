import {useEffect, useState} from 'react';
const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export default function useDisplayGeometry(sourceId) {
    const [state, setState] = useState({sourceId: null, geometry: null, error: null});
    useEffect(() => {
        if (!sourceId) return undefined;
        const controller = new AbortController();
        let active = true;
        fetch(`${API}/display-geometry/${encodeURIComponent(sourceId)}`, {signal: controller.signal})
            .then(async response => {
                if (!response.ok) throw new Error('無法取得影像方向，請確認後端已更新。');
                const data = await response.json();
                if (data.geometry?.version !== 'patient-display-v1') throw new Error('影像方向版本不符。');
                if (active) setState({sourceId, geometry: data.geometry, error: null});
            }).catch(error => {
                if (active && error.name !== 'AbortError') setState({sourceId, geometry: null, error: error.message});
            });
        return () => {active = false; controller.abort();};
    }, [sourceId]);
    if (state.sourceId !== sourceId || !sourceId) return {geometry: null, error: null};
    return state;
}
