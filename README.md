# 腦內出血與水腦症自動化評估 — V009

醫師使用版：保留分析、預測與匯出，未附本專題的重新訓練入口或研究實驗腳本。

## 功能與版本
ICHSeg 出血分割、TotalSegmentator 解剖分割、血轉水與腦室重新分割、
體積／Evans index／透明隔偏移量測、2D／3D 檢視、V009 水腦症研究提示。
分類器使用 N04 四項特徵、邏輯迴歸 C=10、門檻 0.3820467623145289；不加 Evans OR。
必要數值不足時回報資訊不足，不用零補值。

## 安裝與啟動
1. 下載完整醫師版後，**先全部解壓縮到 `C:\BRAINING`**，再執行安裝。
   `C:\BRAINING` 裡面應直接有 `BRAINING_Setup.exe` 和 `setup.ps1`，
   不要變成 `C:\BRAINING\doctor_edition\setup.ps1`。
2. 保持內部檔名與目錄結構不變，不要在壓縮檔視窗內啟動程式。
   若 C 槽空間或權限不適合，可選擇 `D:\BRAINING`；避免多層長名稱路徑。
3. 閱讀 [WINDOWS_SETUP.txt](WINDOWS_SETUP.txt)，首次執行 `BRAINING_Setup.exe`，
   依提示安裝套件並自行設定 TotalSegmentator `brain_structures` 授權。
4. 完成後使用 `start_braining.bat` 啟動、`stop_braining.bat` 停止。

本副本未附 Python 環境、node_modules、病例、個人金鑰或 TotalSegmentator 下載快取。
首次建置需連網。請使用目前帳號可寫入的位置，不需將日常分析一律以系統管理員執行。
首次安裝後若搬動資料夾，需重新建置虛擬環境。
ICHSeg 五份推論權重應各約 333 MiB；若檔案只有幾百位元組，請重新取得包含模型本體的完整版本。

## TotalSegmentator 授權：申請、複製金鑰與設定

本系統的 `brain_structures` 任務需要 **TotalSegmentator 授權金鑰（License key）**，
用於透明隔、靜脈竇等腦部結構。這不是 GitHub 密碼，也不是 OpenAI API key。
官方提供非商業用途的免費授權；請依實際用途確認申請頁的條款，不要因使用者是醫師就自行認定適用。
參考：[官方專案授權說明](https://github.com/wasserth/TotalSegmentator)。

### 1. 申請授權

1. 用瀏覽器開啟 [TotalSegmentator 官方授權申請頁](https://backend.totalsegmentator.com/license-academic/)。
2. 依頁面要求填寫申請資料，閱讀使用條款；符合條件後送出申請。
   頁面欄位及領取方式可能調整，請以官方當下指示為準。
3. 依官方頁面或通知取得 **License key**。若尚未取得金鑰，先保留申請結果，取得後再進行下列設定。

### 2. 複製完整金鑰

1. 選取整串金鑰，包含開頭的 `aca_`，按 **Ctrl+C**。
2. 此專案附帶版本接受 **以 `aca_` 開頭、總長 18 個字元**的金鑰。
   不要複製金鑰以外的文字、引號或換行。
3. 若取得的內容不是這種格式，請先確認複製的是 TotalSegmentator License key；
   不要自行加上 `aca_`、刪掉字元或改造金鑰。無法確認時請向官方詢問。

### 3. 使用安裝程式設定（建議）

1. 確認已完整解壓縮到 `C:\BRAINING`，再雙擊 `BRAINING_Setup.exe`。
2. 等待安裝程式建立環境、安裝套件。偵測到尚未設定授權時，會開啟申請網頁，
   並在安裝視窗顯示類似以下提示：

   ```text
   Paste your aca_ TotalSegmentator license (input is hidden)
   ```

3. 點一下該安裝／PowerShell 視窗，按 **Ctrl+V** 貼上剛複製的金鑰，再按 **Enter**。
   這裡是隱藏輸入，畫面可能只顯示星號或不顯示原文字，屬正常情況；不要因此重複貼上。
4. 安裝程式會保存並驗證授權，成功後繼續建置和下載必要模型。過程中請保持網路連線。
5. 等待建置成功並開啟系統網頁；日後使用 `start_braining.bat` 啟動即可。
   若同一設定位置已有可用授權，安裝程式可能直接繼續，不再要求輸入。

**若剛才已關閉視窗，或尚未拿到金鑰而中止：**取得金鑰後重新執行 `BRAINING_Setup.exe`，
再次出現提示時貼上即可。請勿把金鑰寫進 README、程式碼或上傳到 GitHub。

### 4. 手動安裝停在授權檢查時

若你執行的是 `setup.ps1`，它遇到缺少授權時會停止，沒有上述自動貼上流程。
最簡單的方式是改執行同資料夾的 `BRAINING_Setup.exe`，讓它引導你輸入金鑰。
如果需要由資訊人員手動設定，請在套件已安裝、`.venv` 已建立後，於 PowerShell 執行以下整段：

```powershell
Set-Location -LiteralPath "C:\BRAINING"
$localTotalSeg = Join-Path (Get-Location) '.runtime\totalsegmentator'
if (-not $env:TOTALSEG_HOME_DIR -and (Test-Path -LiteralPath $localTotalSeg)) {
    $env:TOTALSEG_HOME_DIR = $localTotalSeg
}
if (-not $env:TOTALSEG_WEIGHTS_PATH -and $env:TOTALSEG_HOME_DIR -eq $localTotalSeg) {
    $env:TOTALSEG_WEIGHTS_PATH = Join-Path $localTotalSeg 'weights'
}
$licenseSecure = Read-Host '貼上 TotalSegmentator 授權金鑰後按 Enter' -AsSecureString
try {
    $licenseText = [System.Net.NetworkCredential]::new('', $licenseSecure).Password.Trim()
    if (-not $licenseText.StartsWith('aca_') -or $licenseText.Length -ne 18) {
        throw '金鑰格式不符：請確認包含 aca_ 且總長為 18 字元。'
    }
    $licenseText | & '.\.venv\Scripts\python.exe' -c 'import sys; from totalsegmentator.config import setup_totalseg, set_license_number; setup_totalseg(); set_license_number(sys.stdin.readline().lstrip(chr(65279)).strip())'
    if ($LASTEXITCODE -ne 0) { throw '授權設定失敗，請確認金鑰及網路連線後重試。' }
    Write-Host '授權已保存。請重新執行安裝。'
}
finally {
    Remove-Variable licenseText, licenseSecure -ErrorAction SilentlyContinue
}
```

若放在 `D:\BRAINING`，請先將第一行改成該位置。金鑰透過隱藏輸入取得，不要將實際金鑰直接寫在指令內。
看到「授權已保存」後，在同一 PowerShell 視窗重新執行：

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

### 5. 常見問題與完成確認

| 情況 | 處理方式 |
|---|---|
| `license number must start with 'aca_'` | 確認複製的是正確授權金鑰，包含 `aca_`；不要使用其他服務的金鑰。 |
| `license number must have exactly 18 characters` | 重新複製完整金鑰，移除不小心選到的引號或空白。 |
| 格式正確但官方驗證失敗 | 檢查網路，確認授權內容與適用用途；持續失敗請聯絡官方。 |
| 找不到 `.venv\Scripts\python.exe` | 尚未完成套件環境建立，請先執行 `BRAINING_Setup.exe`。 |
| 換帳號或電腦後又要求授權 | 請依授權條款重新設定；授權不會隨程式副本自動帶過去。 |

完成標準是：重新安裝時不再因缺授權而停止，且必要模型下載與建置成功。
這裡的驗證是**授權／模型取得檢查**，不是對分割或分類準確度的臨床驗證。
金鑰通常只需在同一電腦、帳號及設定位置設定一次；日常每次分析不需重新貼上。

## 資料與提示
上傳後的 CT、分析遮罩與量測會在本機產生，不應提交到 GitHub。
V009 的 88.2% 是 51 例留一法內部評估，不是對新病例準確率的保證。
此為研究輔助系統，提示需由醫師對照原始影像確認。
第三方程式及權重的原授權保留於各子資料夾；本副本不新增對它們的再授權。
尚未上傳 GitHub，未附舊 .git 提交歷史。

## 無 Excel 自動匯出
每次完成分析後，原始 CT 與可取得的遮罩存於：

```text
segmentation_exports/
  UploadedCases/
    case_<原始CT完整SHA256>/
      original_ct.nii.gz
      export_manifest.json
      original/
      reconstructed/
      hemorrhage/
      intracranial/
      measurements/
```

原檔名與分析順序記在 export_manifest.json；總表在 segmentation_exports 根目錄。
不讀取任何研究 Excel，不猜測資料集或醫師標籤。相同 CT 檔案重跑更新同一資料夾；
同檔名但不同內容分開保存。重新壓縮／轉存後的檔案可能具有不同雜湊，視為新檔案。
網頁刪除案例不會刪除獨立匯出；完整原始 CT 也會保存在此，請自行管理儲存空間與存取權限。
缺少的遮罩列於該例 manifest，不會捏造遮罩。

第三方 nnU-Net 可能在推論時匯入 trainer 類別，因此保留其內部 training 模組，
它們是推論相依程式，不是本專題提供的重新訓練功能。

