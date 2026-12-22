# 醫師版無 Excel 匯出
status: accepted

僅此發布副本改用原始 CT 檔案完整 SHA-256 作為案例識別，UploadedCases 作為中性群組。
不依賴研究 Excel 或環境變數 BRAINING_CASE_WORKBOOK，不建立臨床標籤。
預設匯出至此專案內 segmentation_exports；不影響 V009 參數、前處理或遮罩計算。
保留原有暫存完成後原子替換、來源檔案雜湊檢查、缺檔清單與重跑順序保護。
