# BRAINING｜V009 醫師操作指南

**第一次使用：下載 → 完整解壓縮到 `C:\BRAINING` → 安裝 → 設定自己的授權 → 上傳 CT 分析。**

📄 [有截圖的 PDF 操作指南](docs/guide/BRAINING_V009_Doctor_Guide.pdf)  
說明更新：2026-12-23｜系統版本：V009

本系統整合頭部 CT 分割、腦室量測、影像檢視與水腦症研究提示。日常操作不需要 GitHub 帳號、不需要研究 Excel，也不需要重新訓練模型。結果供醫師對照 CT 參考，不能據此保證排除水腦症。

## 1. 使用前準備

| 項目 | 需要準備什麼 |
|---|---|
| 電腦 | Windows 10／11，64 位元 |
| 空間 | 安裝前至少約 12 GB 可用磁碟空間；病例、模型與輸出會繼續增加 |
| 網路 | 首次安裝、授權驗證及模型下載需連網 |
| 顯示卡 | 可用相容 NVIDIA GPU；沒有 CUDA 時使用 CPU，速度較慢 |
| 影像 | 一份 CT 體積檔案，格式 `.nii` 或 `.nii.gz`；不直接上傳 JPG／PNG 或整個 DICOM 資料夾 |
| 授權 | 使用者自己的 TotalSegmentator License key，任務選 `brain_structures` |

## 2. 下載完整醫師版

1. 開啟 [醫師版下載頁](https://github.com/JoeYiciao/brain-hydrocephalus-doctor)。
2. 點綠色 **Code → Download ZIP**，不需要登入 GitHub。
3. 等待下載完成。完整 ZIP 目前約 1.5 GB；畫面若仍持續增加 MB，請繼續等待。

![下載位置：Code → Download ZIP](docs/guide/assets/01_github_download.png)

五份推論權重位於 `ICHSeg-main/預訓練權重檔/checkpoint/fold_0` 至 `fold_4`，檔名皆為 `checkpoint_final.pth`，每份約 333 MiB。若只有幾百 bytes，可能下載到 Git LFS 指標，請取得完整發布包，不要略過模型檢查。

## 3. 完整解壓縮到 C:\BRAINING

1. 對 ZIP 按右鍵 → **全部解壓縮**，不要直接在 ZIP 視窗執行。
2. 把解壓後的專案根資料夾（可能叫 `brain-hydrocephalus-doctor-main`）改名 **BRAINING**，移到 C 槽根目錄。
3. 確認直接看得到下列檔案，不要多套一層資料夾：

```text
C:\BRAINING\
├─ BRAINING_Setup.exe
├─ setup.ps1
├─ start_braining.bat
├─ stop_braining.bat
├─ Brain Hemorrhage Interface\
├─ ICHSeg-main\
└─ TotalSegmentator-master\
```

應是 `C:\BRAINING\setup.ps1`，不要變成 `C:\BRAINING\brain-hydrocephalus-doctor-main\setup.ps1`。

若 C 槽空間或寫入權限不適合，可用 `D:\BRAINING`。避免桌面、OneDrive 或多層長名稱路徑。內部檔名保持不變。已有舊版或病例時先備份，不要直接覆蓋；安裝後搬動資料夾需重新建置環境。

## 4. 第一次安裝

1. 雙擊 `C:\BRAINING\BRAINING_Setup.exe`。
2. 依提示安裝必要工具；出現 Windows 安裝確認時，核對是本次啟動的安裝程序再決定。
3. 等待模型檢查、套件安裝及必要模型下載。過程保持連網，不要重複啟動安裝。
4. 若停在授權提示，依下節操作。已有可用授權時，可能直接繼續。
5. 看到 **`BRAINING setup completed successfully.`** 且可開啟系統網頁，才算安裝完成。

預設網址：[http://127.0.0.1:5174](http://127.0.0.1:5174)。安裝成功後若未開啟，可執行 `start_braining.bat`。保留 Backend 與 Frontend 終端機；關閉會停止對應服務。時間依網路及硬體而異，不保證固定分鐘數。

## 5. 申請授權與貼上金鑰

### A. 申請自己的金鑰

1. 開啟 [官方授權申請頁](https://backend.totalsegmentator.com/license-academic/)。安裝程式需要授權時，也會自動開啟。
2. 填寫 **Name（姓名）**、**Email（可收信的信箱）**、**Institution（所屬機構）**。
3. 在 **Tasks** 選 **`brain_structures`**。
4. 閱讀 **Open License Agreement** 與各項條件，確認用途符合且同意後，**全部 5 個必要核取方塊都要勾選**，再按 **Submit**。包含：同意授權協議、**ACADEMIC, NON-COMMERCIAL USE**、**INTERNAL USE**、**REGULATED USES**、**NO WARRANTY**。頁面可能需要向下捲動，勿只勾選最上方一項；若有條件不符合或不同意，請勿勾選送出。免費授權有非商業學術及內部使用等條件；請以官方最新條款為準，醫師身分不代表所有診療或商業用途均適用。
5. 依申請結果頁或 **TotalSegmentator License** 官方郵件取得金鑰。若顯示 Email 已註冊，先找先前郵件或向官方查詢，不需反覆換信箱。

![官方空白申請表；Tasks 請選 brain_structures，圖中未填個人資料](docs/guide/assets/02_license_form.png)

![需要閱讀並同意的全部五項條件；符合且同意後全部勾選，再按 Submit](docs/guide/assets/02b_license_agreements.png)

### B. 在安裝視窗貼上金鑰

1. 申請成功的綠色區塊會顯示 **Your license number is:**，以及 **Activate it by running:** 指令。**不要直接按指令區塊的複製按鈕，也不要複製整行指令。** 請用滑鼠手動反白選取 **`aca_` 開頭的完整金鑰本身**，再按 **Ctrl+C**。可從 **Your license number is:** 後方選取；若從指令列選取，也只能選最後面的 `aca_…`。此版接受總長 18 字元；不要一起選入 `totalseg_set_license -l`、空白、引號或其他文字。
2. 回到 PowerShell 安裝視窗，找到：

   ```text
   Paste your aca_ TotalSegmentator license (input is hidden):
   ```

3. 點一下視窗，按 **Ctrl+V**，再按 **Enter**。只顯示星號或不顯示原文字是正常的，不要重複貼上。
4. 等待官方驗證、下載與建置。若視窗已關閉，重新開啟 `BRAINING_Setup.exe` 即可。

金鑰通常只需在同一帳號及設定位置設定一次。不要公開金鑰、貼到聊天室或放進錯誤截圖。本專案不附開發者的個人金鑰。換電腦或帳號時，須依授權條款重新設定。

本版已修正 PowerShell 5.1 傳送金鑰時的 BOM 問題。最新版若仍驗證失敗，保留不含金鑰的錯誤文字，聯絡維護者或官方，不要自行略過授權驗證。此處的驗證是授權檢查，不是臨床準確度驗證。

## 6. 日常使用：上傳、分析、查看結果

1. 執行 `C:\BRAINING\start_braining.bat`，開啟 [本機網頁](http://127.0.0.1:5174)。
2. 在 **上傳檔案** 頁點擊腦部圖示或 **選擇檔案**，選取 CT 的 `.nii`／`.nii.gz`。選完先確認檔名，尚未代表分析完成。
3. 點 **模型** 或 **開啟病例庫**，勾選要分析案例右側的核取方塊。
4. 按 **依序分析已選取的 1 個案例**。選多例時，完整分析一次執行一例，其餘排隊。
5. 等待完成，期間不要關閉 Backend／Frontend 或重複啟動分析。
6. 點 **分析** 或上方最近分析案例，確認目前 CT 的檔名正確。

![上傳介面；檔名為示意資料](docs/guide/assets/03_upload.png)

![病例庫介面；勾選右側方塊，再按下方依序分析。此為示意案例](docs/guide/assets/04_case_library.png)

### 結果要看什麼？

- 用 **3D + 2D 同步雙視圖**、**放大 3D**、**放大 2D** 對照原始 CT。
- 在圖層清單切換出血、原始解剖、中線量測與血轉水後重建結果。
- 查看體積、Evans index、偏移量及品質警告；缺值不等於零，遮罩不完整時須回看影像。
- V009 有三種提示：**疑似水腦症，需醫師確認**／**本次未觸發疑似提示，仍需醫師確認**／**評估資訊不足**。
- 未觸發提示不代表排除水腦症，模型分數不是個人患病機率；必要數值不足時不會用零補值。

## 7. 報告、原始 CT、遮罩及量測存在哪裡？

以下為安裝在 `C:\BRAINING` 且未自訂環境變數時的預設位置；使用 D 槽時改為 `D:\BRAINING`。

| 輸出 | 取得方式／位置 |
|---|---|
| 閱讀報告 PDF | 分析完成、選到該例後，按右上 **下載報告（PDF）**；位置依瀏覽器下載設定 |
| 原始 CT＋遮罩 | `C:\BRAINING\segmentation_exports\UploadedCases\case_<CT雜湊>\` |
| 遮罩總表 | `C:\BRAINING\segmentation_exports\export_manifest.json` 與同層 `匯出核對與缺檔清單.md` |
| 量測 CSV | `C:\BRAINING\dataexcel\data.csv`；完成分析新增紀錄，重跑也會增加紀錄 |

分析完成後會嘗試自動匯出，不需按「匯出全部」或提供研究 Excel。請核對該例 `export_manifest.json` 的時間；`ct_filename` 為原檔名，`latest_analysis_order` 是分析順序。

```text
segmentation_exports\UploadedCases\case_<原始CT完整SHA256>\
├─ original_ct.nii.gz       原始CT
├─ export_manifest.json    原檔名、時間、已匯出與缺少項目
├─ original\              原始解剖遮罩
├─ reconstructed\         血轉水後腦室重建遮罩
├─ hemorrhage\            出血及腦室內外血塊遮罩
├─ intracranial\           顱內相關遮罩
└─ measurements\          中線、偏移與Evans量測標記
```

每例最多 26 份遮罩／標記，另附原始 CT。未成功取得的項目列在 manifest 的 `missing`，不會捏造檔案。相同 CT 檔案重跑更新同一資料夾；不同內容即使同名也分開保存。重新壓縮或轉存可能改變雜湊，會視為新檔案。

**網頁刪除病例，不會刪除獨立匯出或已記錄的 CSV。**這些資料仍含 CT 與病例資訊，請依單位規範備份、控管與刪除，不要上傳公開 GitHub。分析前先關閉正在開啟 `data.csv` 的 Excel。

## 8. 停止及問題排除

結束後執行 `C:\BRAINING\stop_braining.bat`；下次只需 `start_braining.bat`，不必每次安裝。

| 情況 | 下一步 |
|---|---|
| 網頁打不開 | 檢查兩個服務視窗；先 stop 再 start，查看錯誤文字 |
| 金鑰格式錯誤 | 只複製 `aca_` 開頭的完整金鑰，不要貼整行指令 |
| 新金鑰仍被拒絕 | 使用最新版並確認不是舊剪貼簿內容；保留無金鑰錯誤訊息，聯絡維護者或官方 |
| `unexpected_asset_size`／雜湊不符 | 取得含換行修正的完整最新版，不要關掉檢查或手動改參數 |
| 權重只有幾百 bytes | 取得包含模型本體的完整發布包 |
| 評估資訊不足／量測缺值 | 看品質警告與遮罩，不要當作陰性，請維護者檢查 |
| CSV 待同步 | 關閉 Excel 等待重試，檢查磁碟空間及寫入權限 |
| 找不到遮罩匯出 | 確認分析完成，查看後端訊息與 manifest 時間；分類完成不代表每個部位都能匯出 |

回報請附操作步驟、版本、錯誤文字及已遮蔽個資的截圖。不要在公開 Issue 放金鑰或病人影像。授權問題可依 [官方申請頁](https://backend.totalsegmentator.com/license-academic/) 底部聯絡方式詢問。

## 系統版本與進階文件

V009 使用 N04 四項特徵與邏輯迴歸（C=10），門檻 0.3820467623145289，未使用 Evans OR。51 例內部留一法準確率 88.2%、敏感度 68.8%、特異度 97.1%，不是新病例的表現保證。

本版不提供專題重新訓練入口。nnU-Net 內部 trainer 模組為推論相依程式。第三方程式及權重維持各自授權；進階安裝參考 [WINDOWS_SETUP.txt](WINDOWS_SETUP.txt)。

截圖來源為公開下載頁、官方空白授權頁及使用示意案例的介面，不含病人 CT、個人 Email 或實際金鑰。官方網站外觀可能更新。
