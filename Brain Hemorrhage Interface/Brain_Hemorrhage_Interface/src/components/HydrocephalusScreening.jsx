import { useEffect, useState } from "react";
import "./HydrocephalusScreening.css";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const titles = {
    suspected: "疑似水腦症，需醫師確認",
    not_flagged: "本次未觸發疑似提示，仍需醫師確認",
    insufficient: "評估資訊不足",
};
const causes = {
    model_positive: "分類模型觸發提示",
    evans_ge_033: "有效 Evans index ≥ 0.33",
    model_input_unavailable: "分類模型所需量測不完整或不合理",
    evans_unavailable_or_invalid: "Evans 無法量測或已停用",
    known_frontal_horn_selection_error: "此例前角選點已確認錯誤，Evans 規則停用",
    screening_runtime_unavailable: "分類模組暫不可用",
};
const format = (n, digits = 4) => Number.isFinite(n) ? n.toFixed(digits) : "無法取得";

export default function HydrocephalusScreening({ sourceId, initialResult }) {
    const [record, setRecord] = useState(null);
    const [error, setError] = useState("");
    const latest = record?.screening || initialResult;
    // Cached V008.1 results must never appear under a V009 heading while refreshing.
    const data = latest?.version === "V009" ? latest : null;
    useEffect(() => {
        if (!sourceId) return undefined;
        const abort = new AbortController();
        fetch(`${API}/hydrocephalus-screening/${encodeURIComponent(sourceId)}`, { signal: abort.signal })
            .then(async (response) => {
                const body = await response.json();
                if (!response.ok) throw new Error(body.message || "分類提示讀取失敗");
                if (body.screening?.version !== "V009") throw new Error("後端仍為舊分類版本，請重新啟動系統");
                setRecord(body);
            })
            .catch((reason) => { if (!abort.signal.aborted) setError(reason.message); });
        return () => abort.abort();
    }, [sourceId]);
    const status = error ? "insufficient" : (data?.status || "insufficient");
    return (
        <section className={`hydro-screen hydro-screen--${status}`} aria-label="水腦症研究篩檢">
            <div className="hydro-screen__heading">
                <div><small>水腦症研究篩檢 · V009</small><h3 aria-live="polite">{titles[status]}</h3></div>
                <span className="hydro-screen__badge">研究用提示</span>
            </div>
            <p className="hydro-screen__rule">依四項體積與不對稱特徵分類；模型分數達保存門檻即提示。本版不使用 Evans OR 規則。</p>
            {!data && !error && <p>等待完整分析與量測結果。</p>}
            {data && !error && <ul>{(data.reasons || []).map((reason) => <li key={reason}>{causes[reason] || reason}</li>)}</ul>}
            {error && <p role="alert">{error}。目前無法確認最新分類提示，請重新載入。</p>}
            {data && <div className="hydro-screen__metrics">
                <div><small>模型分數／判定門檻</small><b>{format(data.model_score)} ／ {format(data.model_threshold)}</b></div>
                <div><small>判斷方式</small><b>V009 主方案 · 邏輯迴歸</b></div>
            </div>}
            <p className="hydro-screen__note">模型分數不是個人患病機率，未觸發提示不代表排除水腦症；仍需醫師確認。</p>
            <details><summary>本版驗證與適用範圍</summary><p>用於專題定義的未開刀外傷、腦室內及腦實質同時出血之研究評估。51 例含 4 例正常對照的同批巢狀留一法探索：準確率 88.2%，找出 11／16 例，漏判 5 例，誤報 1／35 例。這是選模流程的內部驗證結果，尚無獨立新病例驗證。</p></details>
        </section>
    );
}
