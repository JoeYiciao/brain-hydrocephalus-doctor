---
status: accepted
---

# 以小型 Windows EXE 協調首次建置

可攜式專案包交付 `BRAINING_Setup.exe` 作為一鍵建置器。EXE 只從自身所在目錄啟動 `scripts/windows_bootstrap.ps1`；缺少 Git／Git LFS、Python 或 Node.js 時，以 Microsoft WinGet 的固定 package ID、x64 架構與官方來源安裝。實際 Python／npm 環境、模型雜湊、CPU／CUDA 選擇及 TotalSegmentator 任務仍由 `setup.ps1` 單獨擁有，避免兩套安裝規則漂移。

一鍵建置器以 Windows 10 build 17763／Windows 11 x64 為自動安裝界線。找不到 WinGet 時先嘗試 Microsoft 官方 App Installer 註冊；仍不可用則開啟官方 App Installer 頁面並安全停止，不改從未驗證網站下載。它不在一開始提升整個流程權限，個別 installer 需要時才由 Windows 顯示 UAC。

TotalSegmentator 個人授權不內建、不寫入 repo、log 或 child process arguments。使用者輸入採隱藏模式，僅經標準輸入交給 repo-local Python helper 呼叫官方設定 API，完成後重新執行相同 `setup.ps1`。WinGet 安裝前先集中列出 package ID、publisher 與將接受的 agreements，取得使用者明確確認後才安裝。

建置完成後，啟動器分別開啟可見的 Backend 與 Frontend 終端機供使用者觀察即時輸出；`stop_braining.bat` 依已驗證的程序紀錄一次停止兩個服務。關閉單一終端機只停止對應服務，不隱藏或背景吞掉錯誤。

## Consequences

- 使用者取得完整專案資料夾後可直接雙擊 `BRAINING_Setup.exe`；首次仍需網路、約 12 GB 空間，並可能確認 UAC／個人授權。
- EXE、來源、建置腳本、SHA-256、WinGet package manifest 與 relocated-path 測試都納入 Git。
- 無 App Installer 或被組織政策停用 WinGet 的電腦需要管理員先恢復 Microsoft App Installer；若要完全離線安裝，必須另立大容量 bundle 與再散布授權審查，不屬於本決策。
