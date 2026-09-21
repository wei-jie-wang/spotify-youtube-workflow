# MVP 操作與驗收

1. 設定 `.env`，執行 login 完成 Spotify OAuth。
2. import-spotify 讀取所有分頁；檢查曲目數、順序、多位藝人及快照一致。
3. map-youtube 每首搜尋後儲存快取與報表；若失敗，resume 只補缺少的搜尋。
4. 核對官方頻道證據，更新 YAML 並執行 review 離線重算。
5. 查看 review.md，確認候選影片與版本，使用 approve 保存人工決定。
6. validate 檢查結果。不同 Spotify ID 指向同一影片時需處理，不能直接核准。
7. 修改規則時單獨 commit；程式修改與規則修改盡量分開。

自動 matched 與人工 approved 分別保存。refresh 與規則變動不撤銷人工決定。若要修正人工選擇，對同曲目再次 approve 新候選，舊決定保留在 previous。

停止條件：授權失敗、配額不足、來源變動或資料異常時，指令非零結束，不略過錯誤。YouTube 既有進度可續跑。Spotify 匯入失敗不輸出部分成功資料。

Phase 2 的 playlist 寫入、差異同步與自動更新皆未實作。
