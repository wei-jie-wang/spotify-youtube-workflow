# Spotify → YouTube Workflow 交接文件

更新日期：2026-12-29。這是工作交接摘要，另一台電腦或新的助理可由此接手。逐日的執行紀錄與數字在 `CHANGELOG.md`；兩者不一致時，以較新的 CHANGELOG 條目和實際檔案為準。

## 一句話現況

第一階段（把 Spotify 歌單對應到 YouTube 官方影片）的程式已完成並通過 CI。真實歌單「少年遊」311 首已搜尋 309 首，其中 74 首已配對（自動 50、人工核准 24）、227 首等人工審核、8 首找不到。加密的線上審核頁已發布，審核者的第一批決定檔（24 筆）已於 2026-12-15 匯入。

使用者於 2026-12-12 同意開始第二階段（把配對結果寫進 YouTube 私人播放清單），先用已 matched 的曲目測試。2026-12-21 試寫過 3 首；2026-12-28 使用者決定改為先寫入全部曲目（含待審核的暫定影片）、審核後再替換，2026-12-28 與 12-29 分兩天寫完：私人清單現有 301 首（正式 74、暫定 227），另有 10 首沒有可用影片而未寫入。接下來等審核者的決定檔回來，匯入後重跑寫入以替換。見下方「第二階段」。

## 接手後先做的三件事

1. 讀 `AGENTS.md`、本文件、`CHANGELOG.md` 最後兩段、`README.md`。
2. 確認這台電腦上有沒有歌單資料（`data/playlists/少年遊-0gh4ZDRLKmIVfGJNnN5RtC/`）。資料不在 Git 裡，見「換電腦要帶的東西」。
3. 第二階段的首次寫入已完成。之後每次 `publish --write` 仍要等使用者明確說「寫入」才執行；「可以了」之類的話不算同意。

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

| # | 步驟 | 狀態（2026-12-28） |
|---|---|---|
| 1 | 匯入 Spotify 歌單 | 完成：311 首，保留原始順序 |
| 2 | 藝人別名表 | 第一輪完成：161 個 Artist ID 中 70 筆有已確認別名、77 筆保留原名、14 筆待查 |
| 3 | 搜尋 YouTube 候選 | 309 / 311 首。第 310、311 首未搜尋（1 首失敗待重試、1 首未搜尋） |
| 4 | 登錄官方頻道 | 3 個：滾石唱片、福茂唱片、相信音樂 |
| 5 | 自動比對 | matched 74（含人工核准 24）、review 227、not_found 8（另 2 首未搜尋） |
| 6 | 人工審核 | 已匯入 24 筆（審核者 LU 第一批，#2 至 #31 之間），其餘審核中 |
| 7 | 寫入 YouTube 播放清單（第二階段） | 已授權新帳號（頻道 Lowei）；首次寫入完成（2026-12-29）：清單 301 首，正式 74、暫定 227，未寫入 10；等審核結果回來再替換 |

使用者已表示不需要再排程搜尋。剩下 2 首在審核頁上標示「請手動更新」，由審核者貼網址補上；要補搜的話手動跑一次 `resume` 即可。

隨時可用下列指令重算並查看數字（不花配額）：

```bash
.venv/bin/python -m app review "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
```

## Repository 與 Git

- Repository：https://github.com/wei-jie-wang/spotify-youtube-workflow （公開）。**必須維持公開**：2026-12-29 發現 repo 被改成私人（原因不明），GitHub Pages 因此關閉、審核頁網址 404；改回公開並重新啟用 Pages（來源 `gh-pages`）後恢復，內容與密碼不變。
- `main`：程式碼。本文件更新前的最新 commit 是 `58ac478`，本機與遠端一致，CI 通過。
- `gh-pages`：只放加密審核頁的 `index.html` 與 `.nojekyll`，最新 commit `5c31653`（2026-12-15 匯出）。GitHub Pages 從這個分支發布。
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
| `tokens/` | 很小 | `youtube-client.json` 要帶（或在新電腦重新下載）；其餘 token 可重新登入取得。不要進 Git、不要貼到對話。 |
| `.venv/` | — | 不要搬，在新電腦重建。 |

用隨身碟、AirDrop 或加密壓縮檔搬移都可以。不要為了搬移而把這些加入 Git。

`data/playlists/少年遊-0gh4ZDRLKmIVfGJNnN5RtC/` 內的主要檔案：

- `spotify.json`：原始曲目
- `artist-inventory.json`：每首曲目對應的 Spotify Artist ID；別名靠它才會套用
- `youtube-candidates.json`：搜尋狀態與候選；以網址提供的影片在各曲目的 `manual`
- `youtube-mapping.json`：配對結果，第二階段的輸入
- `approvals.json`：人工核准，目前 24 筆
- `dashboard.html`、`review.md`、`mapping-history.json`、`channel-survey.md`

## 環境

需求 Python 3.9 以上。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m app validate-all
```

目前 76 項測試。Windows 的指令寫法見 `README.md`。相依套件：PyYAML、jsonschema、cryptography。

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
- 只在 Chrome 驗證過。真實決定檔的匯入已於 2026-12-15 完成第一次，24 筆全部成功。

## 第二階段（寫入 YouTube 播放清單）

### 目前的狀態

使用者於 2026-12-12 明確同意開始第二階段，OAuth 用戶端檔在 `tokens/youtube-client.json`（不要讀出或貼出內容）。

- 2026-12-21：曾在使用者自己的帳號建立過一份 3 首的測試清單，第 4 筆遇到 HTTP 409 停下。該記錄已封存為歌單資料夾中的 `youtube-playlist.<帳號>-test-20261221.json`；程式不讀它，不要刪除或修改。
- 2026-12-28：改以另一個帳號（頻道名稱 Lowei）授權。使用者決定**先寫入全部曲目，審核後再替換要更新的部分**，因此新增 `--provisional`。當天建立新的私人清單並寫入 195 首（第 1–198 首，扣掉 3 首無可用影片），配額用完停下，核對結果與記錄一致；剩 106 首。
- 2026-12-29：配額重置後以同一行指令續寫，106 首全部加入，沒有失敗。清單「少年遊（YouTube 測試）」共 301 首：正式 74（其中 24 首為審核者核准）、暫定 227。唯讀預覽核對「與記錄一致」，沒有待加入、待更換或待移除的項目。清單 ID 記在 `youtube-playlist.json`，不寫進本文件。
- 未寫入的 10 首：沒有候選 #56、#132、#278、#308；候選全部被排除 #101、#215、#299、#300；未搜尋 #310、#311。要在審核頁貼上網址並核准後重跑才會加入。
- 授權約 2027-01-04 到期（同意畫面在「測試中」，7 天）。之後要更新清單，得先由清單所屬帳號的持有人在這台電腦重新 `youtube-login`；使用者本人的帳號不是清單擁有者。
- 使用者自己的帳號裡還留著 2026-12-21 那份 3 首的測試清單，本工具不會也不能刪它，要刪得由使用者在 YouTube 手動處理。

### 使用者接下來要做的事

審核者的決定檔回來後：先 `import-review --dry-run` 檢查，再匯入，然後跑下面兩行。核准的就是暫定那支時只改記錄、不花配額；核准別支時在原位置更換，每首 100 單位。

```bash
.venv/bin/python -m app publish "少年遊-0gh4ZDRLKmIVfGJNnN5RtC" --provisional           # 預覽
.venv/bin/python -m app publish "少年遊-0gh4ZDRLKmIVfGJNnN5RtC" --provisional --write   # 使用者確認後才執行；配額用完隔天重跑同一行
```

清單名稱只能在第一次建立時以 `--title` 指定。之後每次匯入審核決定後，重跑同樣兩行即可替換。

### 規則與行為重點

- `AGENTS.md` 已改為：只允許寫入本工具建立並記錄在 `youtube-playlist.json` 的私人播放清單；不得列出、修改、刪除任何其他清單；寫入需明確加 `--write`，預設是預覽。
- OAuth：loopback（只綁 `127.0.0.1`、隨機 port）、PKCE S256、`state` 檢查、`access_type=offline`、`prompt=consent`；scope 只有 `https://www.googleapis.com/auth/youtube`。同意畫面在「測試中」時 refresh token 7 天到期，程式會提示重新 `youtube-login`。
- 寫入紀錄存在歌單資料夾的 `youtube-playlist.json`，與來源、候選、配對、核准分開；`publish` 不改其他檔案。每筆寫入前記下「進行中」、完成後記下結果，所以中斷或配額用完後重跑不會重複加入。
- 每次 `--write` 先核對：清單不存在或不是私人 → 停下；有非本工具加入的項目 → 停下、不刪除；順序被人調整過 → 停下。
- `--provisional` 只決定要不要加入新的暫定曲目；已寫入的暫定曲目不帶旗標也會留著。核准同一支影片只改記錄，核准別支則原位置更換。完整規則見 `README.md`。
- HTTP 409／500／502／503／504：等待 5、15、45 秒，每次先核對清單再決定補記或重試；配額用完不重試。
- 配額（2026-12-12 對照官方文件）：建立清單、加入、刪除各 50 單位，`playlists.list`／`playlistItems.list` 各 1 單位，每日 10,000 單位。

### 尚未驗證

- 已實測（2026-12-28、12-29）：建立私人清單、依序加入 301 首、暫定寫入、配額用完停下、隔天續跑、寫入後核對。
- 仍只有離線測試：更換、暫定轉為正式、移除，以及 409／5xx 的等待、核對與重試（這兩天的寫入沒有遇到）。
- `snippet.position` 在真實清單**中間**插入的行為：目前都是依序加在尾端；之後補上略過的曲目時才會用到（若 YouTube 回 `manualSortRequired`，需在 YouTube Studio 把排序改為「手動」）。
- 影片無法加入時的錯誤：程式把 404 `videoNotFound` 與 403 `forbidden` 視為單首失敗並繼續，其他錯誤一律停下；私人影片實際回傳哪一種尚未實測。

## 程式結構

| 檔案 | 職責 |
|---|---|
| `app/__main__.py` | CLI：`login`、`import-spotify`、`map-youtube`、`resume`、`review`、`approve`、`serve`、`export-review`、`import-review`、`youtube-login`、`publish`、`validate`、`validate-all` |
| `app/youtube_account.py` | 第二階段的 YouTube OAuth（loopback、PKCE）、token 刷新、帶授權的 API 呼叫 |
| `app/publish.py` | 第二階段：預覽、寫入私人播放清單（含暫定曲目）、核對、重試與 checkpoint |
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
| `tests/` | 76 項離線測試 |
| `examples/demo/` | 合成示範資料，不是真實歌單 |

## YouTube 配額（第一階段）

搜尋一次花 100 單位，每日約 100 次搜尋（註：2026-12-12 查官方配額頁，現在寫的是 `search.list` 每次 1 單位、另有每日 100 次的獨立上限，未實測）；以網址查單一影片花 1 單位。配額在太平洋時間午夜重置，約為台灣時間下午 4 點。用完時 API 回 HTTP 429，程式會保留進度並停下，之後 `resume` 可續跑。

先前那台 macOS 上用過 launchd 的一次性排程跑 `resume`，都已執行完並自行移除，目前沒有任何排程。

## 使用者已確認的決定

需求層面：

1. 原始來源、搜尋候選、比對規則、人工核准必須分離；重算不可覆蓋人工核准。
2. 需求文件中的 198 首只是範例，實際曲目數以 API 為準（目前 311 首）。
3. 第一階段不做 YouTube 播放清單寫入。第二階段已於 2026-12-12 由使用者同意開始：只寫入本工具建立的私人測試清單，預設預覽、`--write` 才寫入。2026-12-28 決定先寫入全部曲目（待審核的用暫定影片），審核後再替換。

別名：

4. 只使用 `confirmed` 的 `confirmed_aliases`。依 Artist ID 套用，同名不同 ID 不合併。
5. 搜尋先用別名；只有當結果中沒有任何標題同時包含曲名與所有藝人時，才以 Spotify 原始名稱補搜一次。

官方頻道：

6. 登錄需要證據網址。目前只登錄「唱片公司官網直接連到該頻道」的 3 個頻道。
7. 唱片公司頻道的 `artists` 採寬鬆認定：列出在該頻道有吻合影片的歌單藝人。影片仍須通過曲名、藝人與版本比對。
8. 只有 Wikidata 或 MusicBrainz 線索的 9 個頻道暫不登錄。VEVO 頻道維持不登錄。
9. Topic 頻道仍須登錄並附證據才會自動配對，優先序低於官方影片。

審核與介面：

10. 不新增「非官方影片」類型。審核頁不讓審核者選影片類型；審核說明欄位保留。審核者選了非官方上傳的影片（伴唱、KTV、個人頻道）時，以審核者的決定為主，照常匯入，不退回重選（使用者 2026-12-15 確認）。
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
- 審核頁會向 `i.ytimg.com` 載入縮圖、向 Google Fonts 載入標題字體；線上審核頁另會以影片 ID 向 `www.youtube.com/oembed` 查詢審核者貼上的影片標題（不需金鑰）。禁止嵌入的影片查不到標題，要等匯入時才知道。
- 自動判定的影片類型可能不準（例如標題沒寫 Official MV 的官方 MV 會被記成「藝人官方頻道其他影片」），只影響紀錄分類，不影響配對到哪支影片。
- 頻道證據的查核由 sub agent 完成，主對話沒有逐筆複查。

## 可貼給下一個助理的接手提示

> 請先閱讀本 repository 的 AGENTS.md、HANDOFF.md、CHANGELOG.md 最後兩段，以及 README.md，並照 HANDOFF.md「使用者的工作習慣」回覆與操作（繁體中文、commit 與 push 前一律先問）。第一階段已完成：歌單「少年遊」311 首已搜尋 309 首，matched 74、review 227、not_found 8；加密的線上審核頁已發布在 GitHub Pages，第一批決定檔已匯入，其餘審核中。第二階段（寫入私人 YouTube 播放清單）已實作並已授權帳號（頻道 Lowei）：我決定用 `publish --provisional` 先寫入全部曲目、審核後再替換；首次寫入已於 2026-12-29 完成，清單共 301 首（正式 74、暫定 227），另有 10 首沒有可用影片。接下來是等審核者的決定檔，匯入後重跑寫入來替換。請先確認這台電腦上有沒有 `data/`、`.env` 與 `tokens/youtube-client.json`（只確認存在，不要讀出內容），再帶我看預覽。不要自行執行 `--write`；不要輸出任何憑證內容。
