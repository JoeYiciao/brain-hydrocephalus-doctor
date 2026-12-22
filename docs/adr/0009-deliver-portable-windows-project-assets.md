---
status: accepted
---

# 以分層資產交付建立可攜式 Windows 專案包

任務 12 將專案整理為支援 Windows 10／11 64 位元的可攜式專案包：不可由公開來源重建的 ICHSeg 五折模型權重以 Git LFS 隨分支交付；TotalSegmentator 權重、Python／npm 套件與其他公開相依資產則由首次連網建置流程下載。這項取捨避免把虛擬環境、快取與第三方模型副本永久放進 Git，同時確保換電腦後不會遺失專案自有的關鍵模型。

## Consequences

- 新使用者必須先安裝 Git 與 Git LFS、相容的 Python，以及 Node.js／npm，並在首次建置時連網。
- 建置流程必須驗證五個 ICHSeg 權重及所需 TotalSegmentator 資產，不可默默依賴開發者電腦上的檔案。
- 啟動與驗證流程只能從儲存庫位置推導路徑，且必須在沒有 NVIDIA CUDA 時自動使用 CPU。
- 虛擬環境、套件快取、病例資料、分析輸出與建置產物不屬於可攜式專案包，可安全清除並重新產生。
