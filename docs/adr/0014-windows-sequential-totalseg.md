# Windows TotalSegmentator 前處理與輸出改用同一程序

status: accepted

## 問題與證據

下載版以 Windows、Anaconda Python 3.13.13、PyTorch 2.13.0+cu126 執行時，
nnU-Net 的前處理程序將 Tensor 放進 multiprocessing queue，觸發
`Couldn't register wait on event, error code: <1008>`，其後被彙整為 `Background workers died`。
出血分割成功不代表此階段成功；有頭骨顯示也不能證明所有解剖模型已完成。

## 決策

僅發布副本在 Windows 呼叫既有 predict_from_files_sequential；其他平台維持原路徑。
保留相同模型、權重、前處理、裁切、logits 與重採樣函式，不降低解析度或另補遮罩。
不支援 Windows 分區呼叫時明確拒絕，以免重複處理分區。
背景任務失敗時保留原 traceback 並遮蔽可能的金鑰，再由後端輸出診斷。
不更動原始研究專案、既有病例結果或 V009 分類參數。

## 驗證範圍

以獨立診斷輸出重現錯誤，並在同一來源 CT 測試修正後任務。
檢查重建輸出的幾何、非空解剖標籤；無人工真值，僅證明執行與輸出合理性，
不將本次檢查宣稱為 Dice／HD95 或臨床解剖準確度驗證。

三個原始 CT 任務均已完成：brain_skull、brain_structures、ventricle_parts，輸出幾何與來源一致，標籤非空。
完整網頁重跑及其他薄切案例尚待驗證，既有結果不自動覆寫。
