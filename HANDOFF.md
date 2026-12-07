# Spotify → YouTube Workflow 交接文件

更新日期：2026-12-06。這是工作交接摘要，另一台電腦或新的助理可由此接手。逐日的執行紀錄與數字在 `CHANGELOG.md`；兩者不一致時，以較新的 CHANGELOG 條目和實際檔案為準。

## 一句話現況

程式功能已齊備並通過 CI。第一個真實歌單「少年遊」（311 首）搜尋到 107 首就用完 YouTube 每日配額，其中 21 首已自動配對、84 首等人工審核。接下來的工作是：等配額繼續搜尋、登錄更多官方頻道、在審核網頁上做人工審核。

不要把「程式完成」解讀為「少年遊已轉換完成」。Phase 2（建立或修改 YouTube 播放清單）未實作，也不在目前授權範圍。

## 六個步驟與進度

| # | 步驟 | 狀態（2026-12-06） |
|---|---|---|
| 1 | 匯入 Spotify 歌單 | 完成：311 首，保留原始順序 |
| 2 | 藝人別名表 | 第一輪完成：161 個 Artist ID 中 70 筆有已確認別名、77 筆保留原名、14 筆待查；186 首的搜尋會改用別名 |
| 3 | 搜尋 YouTube 候選 | 107 / 311 首；第 108 首遇 HTTP 429 停止，其餘 203 首未搜尋 |
| 4 | 登錄官方頻道 | 3 個：滾石唱片、福茂唱片、相信音樂 |
| 5 | 自動比對 | 已搜尋的 107 首中 matched 21、review 84、not_found 2 |
| 6 | 人工審核 | 0 首；審核網頁已可使用 |

隨時可用下列指令重算並查看數字（不花配額），進度網頁也會同步更新：

```bash
.venv/bin/python -m app review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
```

## Repository 與 Git

- Repository：https://github.com/wei-jie-wang/spotify-youtube-workflow （私有），分支 `main`
- 最新 commit：`cb53a6b`，本機與遠端一致，工作目錄乾淨（本文件更新前）
- CI：GitHub Actions，Ubuntu 24.04 與 Windows × Python 3.9 與 3.12，最近一次四個組合全部通過

提交與推送的規矩：

- **commit 或 push 前一律先問使用者**，每次都要明確同意。
- 這台 macOS 電腦上，使用者指定用 `wei-jie-wang <vicwong00@gmail.com>` 身分提交。repo 的 Git 設定沒有改，做法是每次以 `git -c user.name=... -c user.email=...` 帶入。其他電腦依 `AGENTS.md`：使用該機貢獻者自己的身分，不要照抄。
- GitHub CLI 同時登入 `vic-wj-wang` 與 `wei-jie-wang`，平常啟用的是 `vic-wj-wang`，它對此 repo 沒有權限（會得到 404）。推送流程：`gh auth switch --user wei-jie-wang` → 確認身分與權限 → `git push origin main` → 切回 `vic-wj-wang`。查看 CI 時可用 `GH_TOKEN="$(gh auth token --user wei-jie-wang)"` 只對單一指令生效，不必切換。
- 2026-12-06 第一次切換帳號時，遠端在助理執行 push 之前就被更新，推測是編輯器的自動同步，未確認。之後沒有再發生。commit 後請留意是否被自動推送。
- 比對規則（`rules/youtube-matching.yaml`）的變更與程式變更分開 commit。

## 程式結構

| 檔案 | 職責 |
|---|---|
| `app/__main__.py` | CLI：`login`、`import-spotify`、`map-youtube`、`resume`、`review`、`approve`、`serve`、`export-review`、`import-review`、`validate`、`validate-all` |
| `app/spotify.py` | PKCE OAuth、token 刷新、分頁讀取、快照檢查 |
| `app/youtube.py` | 搜尋（每次最多 10 個候選）、以網址查單一影片 |
| `app/aliases.py` | 依 Spotify Artist ID 解析每首曲目各藝人的可用名稱與搜尋名稱 |
| `app/matching.py` | 曲名／藝人／版本比對、來源類型與信心判斷，含 Topic 頻道名稱計入藝人比對 |
| `app/workflow.py` | 匯入、逐首 checkpoint、搜尋快取、人工核准、手動候選、報表與歷史、程序鎖 |
| `app/dashboard.py` | 產生進度網頁 `dashboard.html` |
| `app/server.py` | 本機審核服務（`serve`） |
| `app/remote.py` | 給其他人審核：加密靜態頁匯出（`export-review`）與決定檔匯入（`import-review`） |
| `app/storage.py`、`app/validation.py`、`app/api.py` | 原子寫入與 hash、資料驗證、HTTP 重試（錯誤訊息不含 API key） |
| `rules/youtube-matching.yaml` | 類型優先序、排除與版本模式、Topic 政策、已登錄的官方頻道 |
| `tests/` | 43 項離線測試 |
| `examples/demo/` | 合成示範資料，不是真實歌單 |

## 資料位置（皆不納入 Git）

`data/`、`cache/`、`tokens/`、`.env`、`.venv/` 都被 Git 忽略，不會隨 clone 移轉。

- `data/playlists/少年遊-0gh4ZDRLKmIVfGJNnN5RtC/`
  - `spotify.json`、`spotify.md`：原始曲目
  - `artist-inventory.json`：每首曲目對應的 Spotify Artist ID；別名要靠它才會套用
  - `youtube-candidates.json`：搜尋狀態與候選；使用者以網址提供的影片在各曲目的 `manual`
  - `youtube-mapping.json`、`youtube-mapping.md`、`review.md`、`mapping-history.json`
  - `approvals.json`：人工核准（第一次核准後才會出現）
  - `dashboard.html`：進度網頁
  - `channel-survey.md`：候選頻道線索整理（528 個頻道，非官方認定）
- `data/artists/`：`aliases.json`（別名表）、`aliases.md`、`aliases-review.md`（14 筆待查）、`README.md`（查核標準）
- `cache/youtube-search.json`：跨歌單的搜尋快取；`cache/artist-research/`：別名查核的來源回應
- `tokens/spotify.json`：Spotify 授權

換電腦時，若要沿用搜尋進度與審核紀錄，需另外安全地搬移 `data/` 與 `cache/`。不要為了搬移而把它們加入 Git。

## 環境

需求 Python 3.9 以上。這台電腦的 `.venv` 是用系統 Python 3.9.6 建立的；`cache/python/` 裡有先前留下的 x86_64 Python 3.12，在這台 arm64 機器上無法啟動，可忽略。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m app validate-all
.venv/bin/python -m app --root examples/demo validate-all
```

`.env` 需要 `SPOTIFY_CLIENT_ID` 與 `YOUTUBE_API_KEY`，這台電腦已填好且實際呼叫成功過。不要把 secret 的值輸出到對話或 log。Windows 的指令寫法見 `README.md`。

## 日常操作

```bash
# 繼續搜尋（配額重置後）
.venv/bin/python -m app resume "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"

# 改了規則或別名後離線重算，不花配額
.venv/bin/python -m app review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"

# 啟動審核網頁（http://127.0.0.1:8765/）
.venv/bin/python -m app serve "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
```

### YouTube 配額

搜尋一次花 100 單位，預設每日約 100 次搜尋；以網址查單一影片花 1 單位。配額在太平洋時間午夜重置，約為台灣時間下午 4 點。2026-12-05 用了 113 次查詢後得到 HTTP 429，一小時後重試仍是 429，推測為每日配額用盡；程式只回報狀態碼，未從回應內容確認。剩下的 204 首（含 1 首失敗待重試）預計還要兩到三天。

### 已排定的一次性排程

這台電腦用 launchd 排了 2026-12-06 16:12 執行一次 `resume`：

- 排程：`~/Library/LaunchAgents/com.spotify-youtube-workflow.resume.plist`，執行後自動移除
- 腳本與紀錄：`~/.local/share/spotify-youtube-workflow/`（`resume.sh`、`resume.command`、`resume.log`）
- 它會開啟「終端機」視窗來執行。純背景執行會被 macOS 隱私保護擋住，讀不到桌面資料夾裡的專案。
- 電腦需開機且使用者已登入；睡眠中會在喚醒後補跑，關機則不會執行。

接手時先看 `resume.log` 是否有紀錄，再決定要不要手動跑。之後幾天的搜尋尚未排程。

### 審核網頁

`serve` 啟動後，展開任一首曲目可以：核准候選影片、把已配對的曲目改用另一支、貼上 YouTube 網址加入候選後再核准。決定寫入 `approvals.json`，與 `approve` 指令相同，先前的決定保留在 `previous`。

- 只接受本機連線，寫入需帶每次啟動產生的權杖。
- 搜尋執行期間，審核操作會回報「另一個 workflow 正在執行」，等搜尋結束即可。
- 直接以檔案開啟的 `dashboard.html` 是唯讀的。
- 核准的寫入邏輯有測試涵蓋，但截至本文件更新時，還沒有人在瀏覽器裡實際送出過核准。第一筆請留意是否正常。

### 讓其他人審核

`export-review` 匯出以密碼保護的單一 HTML（AES-256-GCM，WebCrypto 解密），審核者在瀏覽器做決定、下載決定檔；擁有者先 `import-review --dry-run` 檢查，再正式匯入。頁面與密碼要分開傳遞。詳見 README。截至 2026-12-06 只以無頭瀏覽器驗證過，尚無真人使用，也還沒有對真實資料做過非 dry-run 的匯入。

## 使用者已確認的決定

需求層面：

1. 依 `PROJECT_BRIEF.md` 完成 MVP，不做 YouTube 播放清單的建立或寫入。
2. 原始來源、搜尋候選、比對規則、人工核准必須分離；重算不可覆蓋人工核准。
3. 需求文件中的 198 首只是範例，實際曲目數以 API 為準（目前 311 首）。

別名：

4. 只使用 `confirmed` 的 `confirmed_aliases`；候選別名、`needs_review`、`source_only` 一律不用。依 Artist ID 套用，同名不同 ID 不合併。
5. 搜尋先用別名；只有當結果中沒有任何標題同時包含曲名與所有藝人時，才以 Spotify 原始名稱補搜一次。

官方頻道：

6. 登錄需要證據網址。目前只登錄「唱片公司官網直接連到該頻道」的 3 個頻道。
7. 唱片公司頻道的 `artists` 採寬鬆認定：列出在該頻道有吻合影片的歌單藝人，以官方頻道自行上傳視為關係依據。影片仍須通過曲名、藝人與版本比對。
8. 只有 Wikidata 或 MusicBrainz 線索的 9 個頻道暫不登錄。VEVO 頻道因找不到可引用的網址，維持不登錄。
9. Topic 頻道仍須登錄並附證據才會自動配對，優先序低於官方影片。

審核與介面：

10. 不新增「非官方影片」類型。審核頁不再讓審核者選影片類型（使用者表示會造成困擾），核准時記錄系統依標題與頻道判定的類型；`approve` 指令仍可自行指定。
11. 進度網頁的視覺方向：歐美精品時尚感，黑白為主但不是簡約風。標題與數字用 Dela Gothic One，內文用黑體，影片縮圖用彩色，狀態色為黑、藍、朱紅。使用者否決過灰藍樸素配色、紫粉霓虹配色、黑白縮圖，以及金色與暗紅的狀態色。

## 建議的下一步

1. **繼續搜尋**：每天配額重置後跑 `resume`，直到 311 首全部搜尋完。
2. **登錄更多頻道**：每搜尋一批就會出現新的頻道。可重新整理頻道線索、查核證據，請使用者確認後再寫入規則檔。每次登錄後跑 `review` 離線重算。
3. **人工審核**：使用者在審核網頁處理 review 的曲目。其中 4 首是同一官方頻道有多支同類型影片，需要人挑。
4. **別名待查的 14 筆**：見 `data/artists/aliases-review.md`。

## 已知限制

- 多人署名的曲目：Spotify 有時把製作人、錄音師也列為藝人（最多 19 位）。規則要求標題包含所有署名，這些曲目會進人工審核。
- Topic 頻道使用英文名（例如「Chang Yu-Shen - Topic」）而該拼法不在已確認別名裡時，仍對不上。
- `artist-inventory.json` 是先前以人工流程產生的，`import-spotify` 不會自動保存 Artist ID。匯入新歌單時別名不會生效，CLI 會提示。
- 每首歌一次基本查詢、最多 10 個候選，可能找不到實際存在的影片；可用「貼上網址」補救。
- 曲名與藝人是文字比對，不分析聲音或畫面。中文標題若曲名與藝人之間沒有分隔符號，可能比對不到。
- 來源歌單變動後不會自動同步；需用不同的 `--root` 匯入新快照。
- 進度網頁會向 `i.ytimg.com` 載入縮圖、向 Google Fonts 載入標題字體；歌單資料本身只內嵌於本機檔案。
- 頻道證據的查核由 sub agent 完成，主對話沒有逐筆複查。3 個已登錄頻道的證據網址記在規則檔裡，可自行點開確認。

## 可貼給下一個助理的接手提示

> 請先閱讀本 repository 的 AGENTS.md、HANDOFF.md、CHANGELOG.md 最後幾段，以及 README.md。程式已完成並通過 CI，最新 commit 為 cb53a6b。真實歌單「少年遊」搜尋到 107 / 311 首，受 YouTube 每日配額限制。請先用 `review` 指令確認目前數字，並檢查 `~/.local/share/spotify-youtube-workflow/resume.log` 是否有排程執行紀錄，再協助繼續搜尋、登錄官方頻道與人工審核。保留來源順序、候選、快取與人工核准；不要降低證據要求來提高配對數；不做 YouTube 播放清單寫入；commit 與 push 前一律先詢問；不要輸出任何憑證內容。
