# Spotify → YouTube Playlist Workflow

可重複執行、可中斷續跑的 Python CLI MVP。保留 Spotify 曲目順序，保存 YouTube 搜尋候選，依 YAML 規則產生影片對照與人工審核清單。第二階段可把配對結果寫入一個由本工具建立的**私人** YouTube 播放清單（預設只預覽，加 `--write` 才寫入），不會碰帳號中其他播放清單。

## 快速開始

需求：Python 3.9+、Windows、macOS 或 Linux。請在本專案目錄執行。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp .env.example .env
```

Windows PowerShell 可使用以下指令建立環境；若已有 `.env`，請保留現有設定：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Windows 後續指令請將 `python` 替換為 `.\.venv\Scripts\python.exe`，不需啟用環境。

在 `.env` 填入 `SPOTIFY_CLIENT_ID` 與 `YOUTUBE_API_KEY`。Spotify 使用 PKCE，不需要 Client Secret；寫入 YouTube 播放清單另需 OAuth 用戶端檔，見下方「寫入 YouTube 播放清單」。勿將真實憑證貼到程式碼或提交 Git。

1. 在 Spotify Developer Dashboard 建立 App，將 Redirect URI 設為 `http://127.0.0.1:8888/callback`，需與 `.env` 完全一致。
2. Spotify App 與登入帳號必須符合其 Developer Dashboard 的存取資格、允許使用者與歌單權限。若回傳 403，先檢查目前的開發模式限制與歌單權限。
3. 在 Google Cloud 專案啟用 YouTube Data API v3 並建立 API Key。
4. 執行授權，手動開啟終端機顯示的 Spotify 網址。瀏覽器導回本機後，token 保存於 `tokens/spotify.json`，後续會自動刷新。macOS / Linux 使用權限 0600；Windows 使用資料夾繼承的檔案存取權限。

```bash
python -m app login
python -m app import-spotify "https://open.spotify.com/playlist/0gh4ZDRLKmIVfGJNnN5RtC"
python -m app map-youtube "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
python -m app validate "少年遊-0gh4ZDRLKmIVfGJNnN5RtC"
```

`import-spotify` 會列印實際 slug；若歌單改名，請使用列印的值。曲目數由 API 取得，不將需求文件的 198 首視為現況。

## 日常操作

```bash
# 配額耗盡、連線失敗或中斷後繼續
python -m app resume "<playlist-slug>"

# 修改規則後，僅重算既有候選，不呼叫 API
python -m app review "<playlist-slug>"

# 明確要求重新搜尋（会消耗配額）
python -m app map-youtube "<playlist-slug>" --refresh

# 人工查看影片並確認後，核准已儲存的候選
python -m app approve "<playlist-slug>" 34 "VIDEO_ID_11" \
  --source-type official_music_video --note "已核對藝人官網連結與歌曲版本"

python -m app validate-all
python -m unittest discover -s tests -v
```

### 在網頁上審核

```bash
python -m app serve "<playlist-slug>"
```

啟動本機審核網頁（預設 `http://127.0.0.1:8765/`，`--port` 可更換，Ctrl-C 結束）。展開任一首曲目即可：

- 核准某個候選影片，或把已配對的曲目改用另一支；需填寫審核說明；影片類型由系統依標題與頻道判定後記錄，審核者不需選擇。決定寫入 `approvals.json`，與 `approve` 指令相同，先前的決定會保留在 `previous`。
- 清單裡沒有合適影片時，貼上 YouTube 影片網址加入候選（以 `videos.list` 查詢標題與頻道，每次 1 單位配額），再照一般方式核准。這類影片保存在 candidates 的 `manual`，與搜尋結果分開，`--refresh` 不會清掉。

服務只接受本機連線，寫入需帶有每次啟動產生的權杖；搜尋（`map-youtube` / `resume`）執行期間，審核操作會回報「另一個 workflow 正在執行」，稍後再試即可。直接用檔案開啟的 `dashboard.html` 為唯讀。

### 讓其他人審核（加密的靜態頁）

不架伺服器、不交出 YouTube 金鑰：匯出一個以密碼保護的單一 HTML 檔給審核者，審核者在自己的瀏覽器做決定後下載決定檔，擁有者再匯入。

```bash
# 匯出；互動輸入兩次密碼（至少 12 個字元）。腳本可改用環境變數 REVIEW_PASSWORD，密碼不接受命令列參數
python -m app export-review "<playlist-slug>" --out /path/to/review-export

# 匯入審核者的決定檔；先用 --dry-run 檢查（不寫入、不用配額）
python -m app import-review "<playlist-slug>" review-decisions-XXXX.json --dry-run
python -m app import-review "<playlist-slug>" review-decisions-XXXX.json
```

- `export-review` 產生 `<out>/index.html`。歌單資料以 PBKDF2-HMAC-SHA256（600,000 次）導出的金鑰經 AES-256-GCM 加密後內嵌；未輸入密碼時頁面原始碼不含歌名、藝人、影片標題、歌單名稱或 slug。匯出只讀取歌單資料夾，不改動任何檔案。需要 `cryptography` 套件（`pip install -e .` 會安裝）。
- 頁面與密碼請分開交給審核者。審核者直接用瀏覽器開啟檔案、輸入密碼後，畫面與 `serve` 的審核模式相同：核准候選、改選已配對的曲目、貼 YouTube 網址提出清單外的影片（只檢查網址格式，由擁有者匯入時查證）。決定存在該瀏覽器的 localStorage（密碼不保存），可逐筆撤回；填寫審核者名稱後按「匯出決定檔」下載 JSON。頁面不發任何 API 請求，對外只載入縮圖與字體。
- `import-review` 以 schema 驗證決定檔；Spotify 快照（`source_hash`）不同就整份拒絕，逐筆核對 position 與曲目 ID。清單內的影片直接核准；網址提出的影片先以 `videos.list` 查詢加入候選（1 單位配額）再核准。核准紀錄多一個 `reviewer` 欄位（名稱、`via: import-review`、`export_id`），本機核准沒有此欄位。
- 該曲目已有影片不同的人工核准時預設略過，加 `--overwrite` 才覆寫（前次決定保留在 `previous`）；與既有核准相同的視為已套用。單筆失敗（影片不在候選池、配額 HTTP 429 等）不影響其他筆，結束時印出摘要；有失敗或略過時 exit code 為 1。重跑同一份檔案會從未完成的部分繼續。

### 寫入 YouTube 播放清單（第二階段）

API Key 只能讀取；寫入播放清單需要以 OAuth 登入你自己的 YouTube 帳號。只會操作本工具建立並記錄在 `youtube-playlist.json` 的那一個私人播放清單，不會列出、讀取、修改或刪除帳號中任何其他播放清單。

一次性設定（在 Google Cloud Console，使用與 API Key 相同的專案）：

1. 「OAuth 同意畫面」：使用者類型選「外部」，發布狀態維持「測試中」，把自己的 Google 帳號加入「測試使用者」。
2. 「憑證」→「建立憑證」→「OAuth 用戶端 ID」→ 應用程式類型選「電腦版應用程式」。
3. 下載 JSON 設定檔，存成 `tokens/youtube-client.json`（`tokens/` 已被 Git 忽略；不要貼到任何地方）。

```bash
# 開啟瀏覽器登入並同意「管理你的 YouTube 帳戶」；token 存於 tokens/youtube.json（權限 600）
python -m app youtube-login

# 預覽（預設）：不寫入、不需登入。列出將建立或沿用的清單、加入／更換／移除與略過的曲目、預估配額
python -m app publish "<playlist-slug>"

# 實際寫入；第一次建立私人清單，標題預設「<Spotify 歌單名稱>（YouTube 測試）」
python -m app publish "<playlist-slug>" --write
python -m app publish "<playlist-slug>" --write --title "我的測試清單"

# 連待審核的曲目也先寫入（暫定影片），審核後再跑一次即可替換；先預覽再加 --write
python -m app publish "<playlist-slug>" --provisional
python -m app publish "<playlist-slug>" --provisional --write
```

Windows PowerShell：

```powershell
.\.venv\Scripts\python.exe -m app youtube-login
.\.venv\Scripts\python.exe -m app publish "<playlist-slug>"
.\.venv\Scripts\python.exe -m app publish "<playlist-slug>" --write
```

- 預設只寫入 matched 的曲目，依歌單原始順序；review、not_found 與未搜尋的曲目跳過並列出。之後新配對的曲目以 `snippet.position` 插在原順序的位置。人工改選影片的曲目會在原位置更換；不再 matched 的曲目會從清單移除（預覽時先列出；暫定曲目例外，見下）。
- `--provisional`：review 的曲目也以「暫定影片」寫入，也就是進度頁縮圖那一支（未被排除、疑點最少的候選）。這只是程式的猜測，可能是翻唱、KTV 或錯的版本，仍須審核。同一支影片不會給兩首曲目，matched 優先；沒有可用候選的曲目略過並註明原因。暫定選擇只記在 `youtube-playlist.json`（`provisional: true`），不影響配對與核准。
  - 審核後重跑 `publish --write`：核准的就是暫定影片時只改記錄、不花配額；核准另一支時在原位置更換（100 單位）。
  - 旗標只決定「要不要加入新的暫定曲目」。已寫入的暫定曲目不論有沒有帶旗標都會留著，候選排序變動也不更換；只有暫定影片被排除、已不在候選中或被 matched 曲目用走時才改用下一支候選，沒有候選可用時才移除。
  - 配額用完隔天續跑時要帶同樣的 `--provisional`，否則不會繼續加入剩下的暫定曲目。
- 每完成一筆就把進度寫入 `data/playlists/<slug>/youtube-playlist.json`（清單 ID、各曲目的 position、Spotify ID、影片 ID、playlistItem ID、寫入時間），與來源、候選、配對、人工核准分開；`publish` 不會修改那些檔案。
- 每次 `--write` 開始時先核對 YouTube 上的清單：清單不存在或不再是私人時停下，不會重建或改隱私設定；清單中出現非本工具加入的項目時停下，不會刪除；上次已寫入但來不及記錄的項目會補記，不重複加入；YouTube 上順序被調整過時停下。
- 配額：建立清單、加入、刪除各 50 單位，核對每頁 1 單位，每日 10,000 單位（與以網址查影片共用），第一天約可加入 199 首。用完時保留進度、回報已完成與剩餘筆數並以非 0 結束，隔天（台灣時間約下午 4 點後）重跑同一指令會從剩下的繼續。每筆寫入前間隔 1 秒；遇到 HTTP 409 或 500／502／503／504 時等待 5、15、45 秒，每次先核對清單、確定沒有寫入才重試，仍失敗就保留進度停下。配額用完不重試。影片已刪除或設為私人而無法加入時，該筆標為失敗並繼續；人工改選影片後重跑才會再試。
- OAuth 同意畫面在「測試中」時，授權 7 天後到期；到期或被撤銷時程式會提示重新執行 `youtube-login`。

`--root /path/to/run` 可設定獨立資料目錄；`--rules /path/to/rules.yaml` 可指定規則。兩個全域選項放在子命令前。`.env` 讀取自 root；預設規則來自本專案。請以 editable install 使用此 MVP。

## 產出

每個歌單在 `data/playlists/<slug>/` 保存：

- `spotify.json`、`spotify.md`：原始曲目及排序。
- `youtube-candidates.json`：每首歌的 pending / completed / failed 搜尋狀態、候選及 refresh 歷史。
- `youtube-mapping.json`、`youtube-mapping.md`：matched / review / not_found 與信心等級、判斷理由。
- `review.md`：只列 review。not_found 可在 mapping 查看；它不是 API 失敗的代稱。
- `dashboard.html`：進度追蹤網頁（搜尋進度環、各步驟狀態、依歌單順序的總覽格、逐首搜尋與比對狀態、候選影片縮圖與判斷理由）。每次搜尋、重算或核准後自動更新，用瀏覽器開啟並重新整理即可。單一檔案，歌單資料內嵌於頁面；外部請求只有兩種：向 YouTube 圖片主機（`i.ytimg.com`）載入候選影片縮圖，以及向 Google Fonts 載入標題字體 Dela Gothic One（離線時改用系統黑體）。
- `approvals.json`：人工核准、說明及前次決定，與自動判斷分離。
- `mapping-history.json`：完成每次重算後保存的判斷快照。
- `youtube-playlist.json`：第二階段的寫入紀錄（只在 `publish --write` 後出現）。

`cache/youtube-search.json` 跨歌單重用相同查詢；每次 API 成功即保存。搜尋失敗不會當作空結果。所有持久化檔案採原子替換；程序鎖防止同一 root 同時寫入。多個報表間不是資料庫交易，中斷後執行 resume 或 review 即可重建一致報表。

預設忽略 data、cache、token 與 `.env`，避免上傳私人資料。如需 CI 驗證實際歌單，審查後可用 `git add -f data/playlists/<slug>/` 明確納入版本控管；CI 會驗證已追蹤資料。

## 比對規則與限制

編輯 `rules/youtube-matching.yaml`：影片類型優先序、排除模式、版本差異及 Topic 政策都集中於此。

官方身分**不依標題或頻道名稱推定**。在 `channels` 登錄已確認的頻道 ID、artist / label / topic 類型、藝人名稱及證據 URL，才能自動 matched。初始名單為空，因此第一輪合理候選通常進入 review。Topic 名稱僅代表 audio 候選，仍需來源證據。Topic 影片的標題通常只有曲名，因此頻道名稱為 `<藝人> - Topic` 時，頻道名稱中的藝人名也計入藝人比對；曲名仍須出現在標題，所有署名藝人仍須吻合。加入可信頻道後使用 `review` 重算，不耗搜尋配額。

曲名、所有 Spotify 藝人與 featuring 文字需在標題完整對應；不同拼法、翻譯、混音名稱、標點及語言差異可能保守進入 review。偵測到 Live、Remix、Acoustic、Edit、Remaster、Cover 等版本差異會拒絕自動匹配。同優先度有多個高信心候選時也會 review。規則是啟發式文字比對，不分析影片聲音或畫面。

### 藝人別名

Spotify API 可能回傳拼音或英文藝名（例如 `Zhang Yu Sheng`），與 YouTube 標題常用的名稱不同。若同時存在下列兩個檔案，搜尋與比對會套用已確認的別名；缺少任一個時維持 Spotify 原始名稱，CLI 會提示未套用。

- `data/artists/aliases.json`：以 Spotify Artist ID 為鍵的別名表（可用 `--aliases` 指定其他路徑）。
- `data/playlists/<slug>/artist-inventory.json`：此歌單每首曲目對應的 Artist ID，需與 `spotify.json` 的快照一致。

只使用 `status` 為 `confirmed` 的 `confirmed_aliases`；`candidate_aliases`、`needs_review` 與 `source_only` 一律不使用。別名依 Artist ID 套用，同名但不同 ID 的藝人不會合併。Spotify 原始資料不會被改寫。

- 搜尋：先以 `preferred_search_name` 查詢；只有當結果中沒有任何標題同時包含曲名與所有藝人時，才以 Spotify 原始名稱補搜一次並合併候選（多消耗一次配額）。兩次查詢記錄於 candidates 與 `review.md`。
- 比對：標題出現原始名稱或任一已確認別名即視為該藝人吻合；`channels` 的 `artists` 也可填寫已確認別名。別名確認不等於官方頻道確認，頻道證據、版本與人工核准規則不變。
- 修改別名表後執行 `review` 可離線重算比對；已完成的搜尋不會自動重搜，需要時使用 `--refresh`。清冊過期或未涵蓋曲目藝人時會明確報錯。`validate` / `validate-all` 也會檢查別名表與清冊。

每首歌預設使用一次基本查詢、最多 10 個候選；可能找不到實際存在的影片。YouTube 配額錯誤會停止並保存進度，之後 resume。尚未完成的搜尋標記 review / low，不會誤標 not_found。

Spotify 本機歌曲、不可用項目或 podcast 會明確中止匯入並標示位置，避免悄悄丟失曲目。匯入前後檢查 snapshot 與曲目總數。Spotify 匯入中斷會重新擷取；逐首 checkpoint 適用於 YouTube 搜尋。歌單更新後的差異同步不在 MVP：若來源已變動，使用不同 `--root` 保存新快照。

## 驗證狀態

已建立離線測試與 GitHub Actions（Python 3.9 / 3.12）。CI 不呼叫外部 API、不使用 secrets。包含 schema、排序、重複影片、版本差異、cache / resume、人工核准與 Spotify 分頁測試。

`examples/demo/` 為明確標示的合成示範資料，影片 ID 並非真實影片，不是「少年遊」驗收結果。實際「少年遊」驗收需配置憑證、完成 OAuth，再核對 Spotify 當時的完整曲目數與順序。尚未實際呼叫帳號 API，尚未在 GitHub 執行 CI。

## API 文件

- [Spotify PKCE](https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow)
- [Spotify Playlist Items](https://developer.spotify.com/documentation/web-api/reference/get-playlists-items)（使用 `/items`，讀取 `item` 並相容舊 `track` 欄位）
- [Spotify 開發模式遷移說明](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide)
- [YouTube search.list](https://developers.google.com/youtube/v3/docs/search/list)
- [Google OAuth：電腦版應用程式（loopback、PKCE）](https://developers.google.com/identity/protocols/oauth2/native-app)
- [YouTube playlists.insert](https://developers.google.com/youtube/v3/docs/playlists/insert)、[playlistItems.insert](https://developers.google.com/youtube/v3/docs/playlistItems/insert)、[playlistItems.list](https://developers.google.com/youtube/v3/docs/playlistItems/list)、[playlistItems.delete](https://developers.google.com/youtube/v3/docs/playlistItems/delete)
- [YouTube 配額成本](https://developers.google.com/youtube/v3/determine_quota_cost)、[錯誤代碼](https://developers.google.com/youtube/v3/docs/errors)
