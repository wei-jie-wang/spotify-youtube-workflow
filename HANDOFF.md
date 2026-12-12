# Spotify → YouTube Workflow 交接文件

更新日期：2026-12-12。這是工作交接摘要，另一台電腦或新的助理可由此接手。逐日的執行紀錄與數字在 `CHANGELOG.md`；兩者不一致時，以較新的 CHANGELOG 條目和實際檔案為準。

## 一句話現況

第一階段（把 Spotify 歌單對應到 YouTube 官方影片）的程式已完成並通過 CI。真實歌單「少年遊」311 首已搜尋 309 首，其中 50 首自動配對、251 首等人工審核、8 首找不到。加密的線上審核頁已發布，審核者的決定檔還沒回來。

使用者接下來想**先測試第二階段**（把配對結果寫進 YouTube 播放清單），不等審核回來。第二階段尚未實作，也還沒有得到使用者的正式授權，見下方「下一步：第二階段」。

## 接手後先做的三件事

1. 讀 `AGENTS.md`、本文件、`CHANGELOG.md` 最後兩段、`README.md`。
2. 確認這台電腦上有沒有歌單資料（`data/playlists/少年遊-0gh4ZDRLKmIVfGJNnN5RtC/`）。資料不在 Git 裡，見「換電腦要帶的東西」。
3. 問使用者是否正式開始第二階段。得到明確同意前，不要實作或執行任何 YouTube 播放清單寫入。

## 使用者的工作習慣

原本記在另一台電腦的個人設定裡，不會跟著 repo 走，新對話請照做：

- 回覆一律使用繁體中文（台灣用語）；程式碼、識別字、指令維持原文。
- **`git commit` 或 `git push` 前一律先詢問**，即使工作已完成並驗證過；每次都要使用者明確說「commit」或「push」。
- Commit 標題用英文並加 conventional prefix（如 `feat(scope): …`）；內文用繁體中文。PR 標題英文、內文繁體中文。
- 多步驟、大量讀檔或搜尋的工作交給 sub agent；一兩個指令能完成的事直接做。
- 使用者不是工程背景出身的讀者：說明要用白話、給可以直接貼上的指令，不要只丟術語。
- 不要把使用者的 email、歌單名稱或完整歌單內容送到外部服務。查證頻道時可以送出頻道名稱、頻道 ID、藝人名稱。
- 不要讀取或輸出 `.env`、token 或任何憑證內容。

## 進度

| # | 步驟 | 狀態（2026-12-12） |
|---|---|---|
| 1 | 匯入 Spotify 歌單 | 完成：311 首，保留原始順序 |
| 2 | 藝人別名表 | 第一輪完成：161 個 Artist ID 中 70 筆有已確認別名、77 筆保留原名、14 筆待查 |
| 3 | 搜尋 YouTube 候選 | 309 / 311 首。第 310、311 首未搜尋（1 首失敗待重試、1 首未搜尋） |
| 4 | 登錄官方頻道 | 3 個：滾石唱片、福茂唱片、相信音樂 |
| 5 | 自動比對 | matched 50、review 251、not_found 8（另 2 首未搜尋） |
| 6 | 人工審核 | 本機核准 0 筆；線上審核頁已發布，尚未收到任何決定檔 |
| 7 | 寫入 YouTube 播放清單（第二階段） | 未實作、未授權 |

使用者已表示不需要再排程搜尋。剩下 2 首在審核頁上標示「請手動更新」，由審核者貼網址補上；要補搜的話手動跑一次 `resume` 即可。

隨時可用下列指令重算並查看數字（不花配額）：

```bash
.venv/bin/python -m app review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
```

## Repository 與 Git

- Repository：https://github.com/wei-jie-wang/spotify-youtube-workflow （公開）
- `main`：程式碼。本文件更新前的最新 commit 是 `cd0d077`，本機與遠端一致，CI 通過。
- `gh-pages`：只放加密審核頁的 `index.html` 與 `.nojekyll`，最新 commit `5483cb2`。GitHub Pages 從這個分支發布。
- CI：GitHub Actions，Ubuntu 24.04 與 Windows × Python 3.9 與 3.12。

提交與推送：

- 身分依 `AGENTS.md`：使用**該機貢獻者自己的身分**，不要照抄別台電腦的設定。先前那台 macOS 上，使用者每次都指定「用 wei-jie-wang 身分」，做法是以 `git -c user.name=... -c user.email=...` 帶入，不改 repo 設定。在新電腦上請先問使用者要用哪個身分。
- 推送前確認 GitHub CLI 目前登入的帳號對 `wei-jie-wang/spotify-youtube-workflow` 有寫入權限。先前那台電腦同時登入兩個帳號，推送時切到 `wei-jie-wang`，推完切回原帳號。
- 比對規則（`rules/youtube-matching.yaml`）的變更與程式變更分開 commit。

## 換電腦要帶的東西

`data/`、`cache/`、`tokens/`、`.env`、`.venv/` 都被 Git 忽略，`git clone` 不會帶過去。

| 項目 | 大小 | 需要嗎 |
|---|---|---|
| `data/` | 約 9 MB | **要**。搜尋結果、配對結果、別名表都在這裡。沒有它，第二階段沒有東西可寫入。 |
| `cache/youtube-search.json` | 數 MB | 建議帶。之後離線重算或補搜時可省配額。 |
| `cache/` 其餘內容 | 約 70 MB | 不需要（舊的 Python 與查核暫存）。 |
| `.env` | 很小 | 要，內含 `SPOTIFY_CLIENT_ID` 與 `YOUTUBE_API_KEY`。請用安全的方式搬移，不要貼到對話、不要進 Git。 |
| `tokens/` | 很小 | 不需要。Spotify 授權過期可重新 `login`；第二階段不會用到 Spotify。 |
| `.venv/` | — | 不要搬，在新電腦重建。 |

用隨身碟、AirDrop 或加密壓縮檔搬移都可以。不要為了搬移而把這些加入 Git。

`data/playlists/少年遊-0gh4ZDRLKmIVfGJNnN5RtC/` 內的主要檔案：

- `spotify.json`：原始曲目
- `artist-inventory.json`：每首曲目對應的 Spotify Artist ID；別名靠它才會套用
- `youtube-candidates.json`：搜尋狀態與候選；以網址提供的影片在各曲目的 `manual`
- `youtube-mapping.json`：配對結果，第二階段的輸入
- `approvals.json`：人工核准。目前還沒有這個檔案，第一次核准或匯入決定檔後才會出現
- `dashboard.html`、`review.md`、`mapping-history.json`、`channel-survey.md`

## 環境

需求 Python 3.9 以上。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m app validate-all
```

目前 44 項測試。Windows 的指令寫法見 `README.md`。相依套件：PyYAML、jsonschema、cryptography。

## 審核

### 本機審核

```bash
.venv/bin/python -m app serve "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
```

開啟 http://127.0.0.1:8765/ ，展開曲目可核准候選、改選另一支、貼 YouTube 網址加入候選。決定立刻寫入 `approvals.json`。只接受本機連線。

### 線上審核（給其他人）

- 網址：https://wei-jie-wang.github.io/spotify-youtube-workflow/
- 頁面內容以密碼加密（PBKDF2-HMAC-SHA256 600,000 次、AES-256-GCM，瀏覽器端解密）。**密碼只有使用者知道**，沒有記錄在任何檔案或對話裡，助理不需要也不應該詢問。
- 目前線上版本是 2026-12-07 18:17 匯出的，含 309 首。

流程：

1. 使用者在終端機跑 `export-review`，自己輸入密碼（至少 12 個字元）：
   ```bash
   .venv/bin/python -m app export-review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC" --out ~/review-export
   ```
2. 使用者說「push」後，助理把 `~/review-export/index.html` 提交到 `gh-pages` 分支並推送。推送前先確認檔案是新產生的，且原始碼中找不到任何歌名、藝人或歌單名稱。
3. 審核者在頁面上做決定，填名稱後按「匯出決定檔」，把下載的 JSON 傳給使用者。
4. 使用者匯入：
   ```bash
   .venv/bin/python -m app import-review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC" <決定檔.json> --dry-run
   .venv/bin/python -m app import-review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC" <決定檔.json>
   ```

要知道的行為：

- 審核者的決定存在他們自己的瀏覽器，重新整理、關機都還在。**使用者重新匯出並上傳新版後**，舊版上還沒匯出的決定就看不到了，所以更新線上頁面前要先請審核者匯出。助理提過改成「依歌單版本保存」可避免這個問題，使用者問過細節但**還沒決定要不要改**。
- 決定檔是累積的，審核者可以審一段匯出一次；重複匯入時相同的決定會自動跳過。
- 審核者改選了已匯入的曲目時，匯入會列為「略過衝突」，加 `--overwrite` 才覆寫。
- 審核者以網址提出的影片，匯入時每筆用 1 單位 YouTube 配額查證。
- 匯入時只核對歌單版本，無法驗證決定檔真的來自審核者本人。
- 審核頁沒有影片類型選單（使用者要求拿掉），類型由系統依標題與頻道判定；審核說明欄位保留（使用者要求保留）。
- 只在 Chrome 驗證過。對真實資料還沒有做過非 dry-run 的匯入。

## 下一步：第二階段（寫入 YouTube 播放清單）

### 目前的狀態

使用者在 2026-12-12 問能不能先測試第二階段。助理回答可以，並提出下面的做法；使用者接著表示設定 OAuth 要到另一台電腦做，因此建立這份交接文件。**使用者還沒有說「開始做第二階段」**，請在新對話裡先取得明確同意。

### 開始前必須處理

1. **解除規則限制**：`AGENTS.md` 目前寫著「No YouTube playlist writes in the MVP」。使用者同意後，連同 `AGENTS.md`、`README.md` 與本文件一起更新。
2. **OAuth 授權**：現有的 `YOUTUBE_API_KEY` 只能讀取，寫入播放清單要用 OAuth 登入使用者的 YouTube 帳號。這一步只有使用者本人能做。
3. **配額**：依助理記憶，建立播放清單與每加入一支影片各約 50 單位，每日 10,000 單位，也就是一天約 200 支，且與搜尋共用配額。**實作前請對照 YouTube Data API 官方文件確認這些數字**。

### 帶使用者設定 OAuth 的步驟（實作時請對照 Google 官方文件確認畫面）

1. 到 Google Cloud Console，選擇當初建立 YouTube API 金鑰的同一個專案。
2. 設定 OAuth 同意畫面：使用者類型選「外部」，發布狀態維持「測試中」，把使用者自己的 Google 帳號加入測試使用者。
3. 建立憑證 → OAuth 用戶端 ID → 應用程式類型選「電腦版應用程式」。
4. 下載用戶端設定檔，放在專案的 `tokens/` 底下（已被 Git 忽略）。不要貼到對話。
5. 程式第一次執行時會開瀏覽器請使用者登入並同意，之後把取得的 token 存在 `tokens/`。

注意：同意畫面在「測試中」狀態時，授權可能約 7 天就過期，需要重新登入。程式要能處理過期並提示重新授權。

### 助理建議、使用者尚未否決的測試設計

- 新建一個**私人**的測試播放清單，不碰帳號裡任何既有的播放清單。
- 先放目前 matched 的 50 首，依歌單原順序；review 與 not_found 的曲目跳過並明確列出。
- 先做預覽模式：列出會加入的影片但不寫入，使用者看過再正式執行。
- 逐首記錄寫入狀態，可中斷續跑，重跑不重複加入；配額用完時明確回報並可隔天續跑。
- 寫入紀錄與來源、候選、配對、人工核准分開存放。
- 既有慣例可參考 `app/spotify.py`（PKCE OAuth 與 token 刷新）、`app/workflow.py`（checkpoint、程序鎖、原子寫入）。

實作後照 `AGENTS.md` 跑測試與 `validate-all`，並更新 README、CHANGELOG 與本文件。

## 程式結構

| 檔案 | 職責 |
|---|---|
| `app/__main__.py` | CLI：`login`、`import-spotify`、`map-youtube`、`resume`、`review`、`approve`、`serve`、`export-review`、`import-review`、`validate`、`validate-all` |
| `app/spotify.py` | PKCE OAuth、token 刷新、分頁讀取、快照檢查 |
| `app/youtube.py` | 搜尋（每次最多 10 個候選）、以網址查單一影片 |
| `app/aliases.py` | 依 Spotify Artist ID 解析每首曲目各藝人的可用名稱與搜尋名稱 |
| `app/matching.py` | 曲名／藝人／版本比對、來源類型與信心判斷，含 Topic 頻道名稱計入藝人比對 |
| `app/workflow.py` | 匯入、逐首 checkpoint、搜尋快取、人工核准、手動候選、報表與歷史、程序鎖 |
| `app/dashboard.py` | 產生進度網頁 `dashboard.html`，也是審核頁的共用版面 |
| `app/server.py` | 本機審核服務（`serve`） |
| `app/remote.py` | 給其他人審核：加密靜態頁匯出（`export-review`）與決定檔匯入（`import-review`） |
| `app/storage.py`、`app/validation.py`、`app/api.py` | 原子寫入與 hash、資料驗證、HTTP 重試（錯誤訊息不含 API key） |
| `rules/youtube-matching.yaml` | 類型優先序、排除與版本模式、Topic 政策、已登錄的官方頻道 |
| `tests/` | 44 項離線測試 |
| `examples/demo/` | 合成示範資料，不是真實歌單 |

## YouTube 配額（第一階段）

搜尋一次花 100 單位，每日約 100 次搜尋；以網址查單一影片花 1 單位。配額在太平洋時間午夜重置，約為台灣時間下午 4 點。用完時 API 回 HTTP 429，程式會保留進度並停下，之後 `resume` 可續跑。

先前那台 macOS 上用過 launchd 的一次性排程跑 `resume`，都已執行完並自行移除，目前沒有任何排程。

## 使用者已確認的決定

需求層面：

1. 原始來源、搜尋候選、比對規則、人工核准必須分離；重算不可覆蓋人工核准。
2. 需求文件中的 198 首只是範例，實際曲目數以 API 為準（目前 311 首）。
3. 第一階段不做 YouTube 播放清單寫入。第二階段是否開始，待使用者在新對話確認。

別名：

4. 只使用 `confirmed` 的 `confirmed_aliases`。依 Artist ID 套用，同名不同 ID 不合併。
5. 搜尋先用別名；只有當結果中沒有任何標題同時包含曲名與所有藝人時，才以 Spotify 原始名稱補搜一次。

官方頻道：

6. 登錄需要證據網址。目前只登錄「唱片公司官網直接連到該頻道」的 3 個頻道。
7. 唱片公司頻道的 `artists` 採寬鬆認定：列出在該頻道有吻合影片的歌單藝人。影片仍須通過曲名、藝人與版本比對。
8. 只有 Wikidata 或 MusicBrainz 線索的 9 個頻道暫不登錄。VEVO 頻道維持不登錄。
9. Topic 頻道仍須登錄並附證據才會自動配對，優先序低於官方影片。

審核與介面：

10. 不新增「非官方影片」類型。審核頁不讓審核者選影片類型；審核說明欄位保留。
11. 給其他人審核採「靜態頁＋匯回決定檔」，內容以密碼保護，放在 GitHub Pages 的 `gh-pages` 分支。
12. 尚未搜尋的曲目列在清單最後，並標示請手動更新。
13. 視覺方向：歐美精品時尚感，黑白為主但不是簡約風。標題與數字用 Dela Gothic One，內文用黑體，影片縮圖用彩色，狀態色為黑、藍、朱紅。使用者否決過灰藍樸素配色、紫粉霓虹配色、黑白縮圖，以及金色與暗紅的狀態色。

## 已知限制

- 多人署名的曲目：Spotify 有時把製作人、錄音師也列為藝人。規則要求標題包含所有署名，這些曲目會進人工審核。
- Topic 頻道使用英文名而該拼法不在已確認別名裡時，仍對不上。
- `artist-inventory.json` 是先前以人工流程產生的，`import-spotify` 不會自動保存 Artist ID。匯入新歌單時別名不會生效，CLI 會提示。
- 每首歌一次基本查詢、最多 10 個候選，可能找不到實際存在的影片；可用「貼上網址」補救。
- 曲名與藝人是文字比對，不分析聲音或畫面。
- 來源歌單變動後不會自動同步。
- 審核頁會向 `i.ytimg.com` 載入縮圖、向 Google Fonts 載入標題字體。
- 自動判定的影片類型可能不準（例如標題沒寫 Official MV 的官方 MV 會被記成「藝人官方頻道其他影片」），只影響紀錄分類，不影響配對到哪支影片。
- 頻道證據的查核由 sub agent 完成，主對話沒有逐筆複查。

## 可貼給下一個助理的接手提示

> 請先閱讀本 repository 的 AGENTS.md、HANDOFF.md、CHANGELOG.md 最後兩段，以及 README.md，並照 HANDOFF.md「使用者的工作習慣」回覆與操作（繁體中文、commit 與 push 前一律先問）。第一階段已完成：歌單「少年遊」311 首已搜尋 309 首，matched 50、review 251、not_found 8；加密的線上審核頁已發布在 GitHub Pages，決定檔尚未回來。我想先測試第二階段，把目前已配對的曲目寫進一個私人的 YouTube 測試播放清單。請先確認這台電腦上有沒有 `data/` 與 `.env`，再跟我確認是否正式開始第二階段，然後帶我設定 YouTube 的 OAuth。開始前不要寫入任何 YouTube 播放清單；不要輸出任何憑證內容。
