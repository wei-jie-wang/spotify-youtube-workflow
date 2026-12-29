# CHANGELOG

記錄專案變更、實際執行結果與設計決策。已完成與尚未實作的事項分開列示；不記錄憑證、token 或 OAuth 授權網址。

## 2026-10-04

### 專案閱讀與環境準備（已完成）

- 閱讀 repository 指引、README、原始需求、操作流程、交接文件、主要程式、比對規則與測試。
- 確認目前 MVP 保留 Spotify 曲目順序，分開保存來源、YouTube 候選與人工核准，支援 cache／checkpoint／resume；不建立或修改 YouTube 播放清單。
- 確認目前程式已支援 Windows 程序鎖與 UTF-8 CLI 輸出；HANDOFF.md 中「Windows 尚未支援」等敘述已過時，該文件尚未更新。
- 提供 Spotify Developer Dashboard 與 Google Cloud 的官方申請入口。
- 從 `.env.example` 建立本機 `.env`，設定僅限目前使用者讀寫的權限（0600），並確認 Git 忽略此檔案。
- 使用者填寫 `SPOTIFY_CLIENT_ID` 與 `YOUTUBE_API_KEY`；僅檢查欄位是否非空，未顯示值。Redirect URI 與 `http://127.0.0.1:8888/callback` 一致。
- 初次驗證使用系統 Python 3.7，因低於專案要求的 Python 3.9+ 且缺少 `jsonschema`，無法完成測試與資料驗證。
- Homebrew 安裝因共用目錄權限不足失敗；未變更共用目錄擁有者。改用 uv 將 Python 3.12.15 安裝於已被 Git 忽略的 `cache/python/`，並建立 `.venv/`、安裝專案與依賴。

### 驗證與真實歌單匯入（已完成）

- `.venv/bin/python -m unittest discover -s tests -v`：22 項離線測試全部通過。
- `.venv/bin/python -m app validate-all`：匯入前通過規則驗證，當時無真實歌單資料。
- `.venv/bin/python -m app --root examples/demo validate-all`：1 個合成示範歌單與規則驗證通過。
- 使用者在瀏覽器完成 Spotify PKCE OAuth，程式成功將授權保存於本機忽略目錄。
- 匯入 Spotify 歌單「少年遊」（ID：`0gh4ZDRLKmIVfGJNnN5RtC`），取得 311 首曲目，position 為 1–311，保留 API 回傳順序。
- 產出 `data/playlists/少年遊-0gh4ZDRLKmIVfGJNnN5RtC/spotify.json` 與 `spotify.md`。
- 匯入後再次執行 `validate-all`：1 個真實歌單與規則驗證通過。此為程式完整性檢查，尚未逐首人工核對 Spotify 介面。
- 尚未執行 YouTube 候選搜尋，亦尚未驗證 YouTube API Key 的有效性或配額。

### 藝人名稱差異調查（已完成）

- 使用者發現 Spotify 介面顯示「張雨生」，匯入資料卻為 `Zhang Yu Sheng`。
- 核對資料與 `app/spotify.py`：目前直接保存 Spotify API 的 `artists[].name`，沒有執行中英文翻譯。
- Spotify metadata 規範允許分開提交名稱翻譯；公開歌單 API 沒有提供指定藝人名稱語言的 `locale` 參數。介面可能使用本地化名稱，但本次未確認 Spotify 介面的內部選名機制。
- 更正先前「API 只提供 name」的簡化說法：藝人物件也提供 ID、URI 等識別欄位；目前專案未保存 Artist ID。
- 確認現有文字比對不會自動將 `Zhang Yu Sheng` 與「張雨生」視為同一藝人，可能影響 YouTube 搜尋與候選判斷。

### 別名表流程（已討論，尚未實作）

- 使用者同意建立經確認的藝人別名表，並建議採用「現有名單 → 比對具公信力的網路來源 → 產出別名表」。
- 建議先整理歌單中不重複的藝人，查詢現有別名表；缺少資料時才搜尋可信來源，核對身分後更新別名表。每位藝人的結果可跨歌曲與歌單重用。
- Google 作為尋找來源的入口；搜尋排名與摘要不直接作為確認證據。
- 建議優先使用 Spotify 同一藝人頁面、藝人官網與唱片公司官網；具編輯制度的音樂平台或資料庫作為交叉核對來源。歌詞網站與社群資訊僅提供線索。
- 建議以 Spotify Artist ID 識別藝人，記錄原始名稱、優先搜尋名稱、別名、來源 URL、核對說明、狀態與查核日期；代表歌曲與專輯協助排除同名藝人。
- 建議將 `confirmed` 與 `needs_review` 分開；只有已確認別名可用於正式搜尋與比對，待確認資料另外保存。
- 建議已確認中文名稱者優先使用中文搜尋，必要時再以原始名稱補搜，保存每次查詢與快取。
- Spotify 原始來源資料保持原樣；別名資料獨立保存。別名確認不等於官方影片確認，既有頻道證據、版本差異與人工核准規則仍適用。
- 尚未新增別名表、Artist ID 保存、網路查核、自動補搜或別名比對功能；本次僅記錄設計方向，不表示功能已上線。

### 參考文件

- [Spotify 開立 App](https://developer.spotify.com/documentation/web-api/concepts/apps)
- [Spotify Playlist Items](https://developer.spotify.com/documentation/web-api/reference/get-playlists-items)
- [Spotify Artist](https://developer.spotify.com/documentation/web-api/reference/get-an-artist)
- [Spotify Music Metadata Style Guide v2.2.0](https://assets.ctfassets.net/jtdj514wr91r/2MCgL0vUEcl8MJijHPcLG1/17e8114c81872a85a34dca6b9f4e5f41/Spotify_Music_Metadata_Style_Guide_V2.2.0.pdf)
- [YouTube 憑證申請](https://developers.google.com/youtube/registering_an_application)
- [YouTube Search API](https://developers.google.com/youtube/v3/docs/search/list)

### 藝人別名對照表製作（第一輪完成）

- 使用者確認本次製作的是藝人中英文／別名對照表，並明確允許向 Wikidata、MusicBrainz、搜尋引擎及藝人／唱片公司／音樂平台網站查詢公開藝人名稱與 ID；未傳送歌單名稱、完整歌曲清單、帳號或憑證。
- 依既有歌單快照補取 Spotify Artist ID，核對 311 首曲目的 ID、名稱、藝人及順序，並於讀取前後確認 snapshot 未變動；原始 `spotify.json` 未修改。
- 整理出 160 個不重複名稱、161 個不同 Artist ID；`Ye Chui Qing` 對應兩個不同 ID，分開保存，未推定為同一人。
- 本機建立歌單目錄的 `artist-inventory.json`，以及 `data/artists/aliases.json`、`aliases.md`、`aliases-review.md`、`README.md`；沿用既有 `data/` 與 `cache/` 的 Git 忽略政策。
- 初次 Wikidata 查詢因尚未取得第三方傳送許可遭自動審查拒絕；取得使用者許可後續查。第一批取得 21 個 ID 的資料，後續遇到 HTTP 429 與長時間 Retry-After，停止該來源續查，保留部分結果與明確失敗狀態。
- MusicBrainz 查詢完整涵蓋 161 個 ID；101 筆取得唯一有效的藝人連結，另有一筆為群星彙整署名。依精確 ID 連結與藝名／本地化別名核對；未把拼音反推、法律姓名或搜尋提示當作藝名。
- 以唱片公司與音樂平台頁面補充核對杜德偉、陳昇、李翊君、趙傳、黃乙玲、周傳雄、范曉萱、王馨平；逐筆保存來源、日期及核對方法。
- 第一輪結果：70 筆有已確認別名、77 筆保留原名而未新增別名、14 筆待查。待查署名另列代表曲目及位置，避免混淆同名人物、複合署名與製作／工程角色。
- 原始來源 hash、161 個 ID 完整覆蓋、別名證據與優先搜尋名稱一致性檢查通過；單元測試與 `validate-all` 通過。
- 尚未將別名表接入 YouTube 搜尋與比對程式；未修改 matching 規則、YouTube 候選資料或人工核准。

## 2026-12-05

### 藝人別名接入搜尋與比對（已實作，尚未執行真實 YouTube 搜尋）

- 新增 `app/aliases.py`：讀取 `data/artists/aliases.json` 與歌單目錄的 `artist-inventory.json`，依 Spotify Artist ID 解析每首曲目各藝人的可用名稱；僅使用 `confirmed` 的 `confirmed_aliases`，不使用候選別名。
- 搜尋改為先用 `preferred_search_name`；結果中沒有任何標題同時包含曲名與所有藝人時，才以 Spotify 原始名稱補搜一次並合併候選。逐首 checkpoint、快取與 resume 行為不變。
- 比對時標題出現原始名稱或已確認別名皆視為藝人吻合；官方頻道關係同樣接受已確認別名。頻道證據、版本差異、同影片重複與人工核准規則未變更，`rules/youtube-matching.yaml` 未修改。
- `youtube-mapping.json` 新增 `aliases_hash`；`review.md` 列出實際查詢字串。新增全域選項 `--aliases`；`validate` / `validate-all` 會檢查別名表與清冊。
- 缺少別名表或清冊時沿用原始名稱並由 CLI 提示；清冊與快照不一致或未涵蓋曲目藝人時明確報錯。
- 驗證：29 項離線測試通過（新增 7 項）；`validate-all` 與示範資料驗證通過。以真實歌單離線解析，311 首中 186 首的查詢會改用已確認別名；未呼叫 YouTube API，未產生候選或 mapping。
- 本機 `.venv` 原指向另一台電腦的路徑而無法執行，`cache/python/` 內的 x86_64 Python 3.12 在此機器（arm64）也無法啟動；已用系統 Python 3.9.6 重建 `.venv` 並以 editable 模式安裝專案，測試與驗證在新環境通過。
- 已知限制：署名含製作／工程人員的曲目（最多 19 位）仍要求標題包含所有署名，預期會進入 review；`artist-inventory.json` 目前由人工流程產生，匯入指令尚未自動保存 Artist ID。

### 重建環境與第一次真實 YouTube 搜尋（部分完成）

- 以系統 Python 3.9.6 重建 `.venv`。
- 執行 `map-youtube`：完成 107 首、保存 1,072 個候選、實際查詢 113 次（6 首觸發原始名稱補搜）；第 108 首遇到 HTTP 429 後停止，其餘 203 首尚未搜尋。稍後 `resume` 一次仍為 429，推測為每日配額用盡，未從回應內容確認原因。中斷後 `validate` 通過。
- 比對結果：review 309（含尚未搜尋者）、not_found 2、matched 0；`channels` 仍為空，符合預期。
- 依已保存候選整理頻道線索於歌單目錄的 `channel-survey.md`（本機、未納入 Git）：528 個頻道，其中 59 個 Topic 頻道。分類僅依名稱關鍵字，不代表官方認定。

### Topic 頻道的藝人比對（已實作）

- Topic 影片標題通常只有曲名，原規則要求標題含藝人名，導致 59 個 Topic 頻道的候選全部無法通過文字比對。
- 頻道名稱為 `<藝人> - Topic` 時，頻道名稱中的藝人名計入藝人比對；曲名仍須在標題，所有署名藝人仍須吻合，原始名稱補搜的判斷同步採用此邏輯。
- Topic 仍需在 `channels` 登錄並附證據才會自動 matched，優先序仍低於官方影片；`rules/youtube-matching.yaml` 未修改。
- 驗證：30 項離線測試通過（新增 1 項）。以既有候選離線重算，33 首曲目出現文字吻合的 Topic 候選（27 個頻道），皆因頻道未登錄而維持 review。

### 進度追蹤網頁（已實作）

- 新增 `app/dashboard.py`：每次搜尋、重算或核准後，在歌單目錄產生 `dashboard.html`，顯示六個步驟的進度、逐首搜尋與比對狀態，可依狀態篩選、搜尋，並展開查看查詢字串、候選影片與判斷理由。
- 網頁為衍生輸出，程式不會讀回；單一檔案、不載入外部資源，資料不離開本機。YouTube 標題等外部文字僅以 JSON 內嵌並以純文字呈現。
- 驗證：31 項離線測試通過（新增 1 項，含標題跳脫）；已用真實歌單資料產生頁面。
- 依使用者回饋重新設計版面：搜尋進度環與結果分布、六步驟清單、依歌單順序的總覽格（可點擊跳至該曲）、含影片縮圖的曲目清單與候選卡片。縮圖由瀏覽器向 `i.ytimg.com` 載入（不帶 referrer），因此頁面不再是完全離線；歌單資料本身仍只內嵌於本機檔案。以無頭瀏覽器截圖檢視過一次版面。
- 配色依使用者回饋調整兩次，最後定為黑白精品時尚的編輯式風格：黑色刊頭與大型襯線標題、跑馬燈、雙線分隔、彩色影片縮圖（初版為黑白，依使用者回饋改回彩色），狀態以黑／克萊因藍／朱紅標示（初版的金色與暗紅依使用者回饋更換）。單一主題，不隨系統深淺色切換。
- 字體依使用者指定：標題、段落標題與數字使用 Dela Gothic One（由 Google Fonts 載入，離線時退回系統黑體），其餘內文使用黑體；此字體只有單一字重且無斜體，原本的襯線體與斜體樣式已移除。

### 官方頻道查核與登錄（第一批）

- 以 sub agent 查核 `channel-survey.md` A 類 43 個頻道，實際開啟頻道頁、唱片公司官網，並查詢 Wikidata（P2397）與 MusicBrainz；僅傳送頻道名稱、頻道 ID 與藝人名稱。主對話未逐筆複查。
- 結果：強證據 3 個（官網直接連到該頻道）、資料庫線索 9 個、其餘為弱線索或未能確認；「齊秦經典 Classic Chyi Chin」簡介自述為 unofficial；電視台、綜藝、KTV 與歌迷頻道不查核。
- 使用者決定：
  - 登錄強證據的 3 個唱片公司頻道：滾石唱片、福茂唱片、相信音樂。
  - 唱片公司頻道的 `artists` 採寬鬆認定：列出在該頻道有文字吻合影片的歌單藝人，以官方頻道自行上傳視為關係依據；影片仍須通過曲名、藝人與版本比對。
  - 僅有資料庫線索的 9 個頻道暫不登錄；VEVO 頻道因無可引用網址，維持不登錄。
- `rules/youtube-matching.yaml` 新增上述 3 個頻道及證據網址。離線重算後：已搜尋的 107 首中 matched 21（滾石 20、福茂 1）、review 84、not_found 2；另有 4 首因同頻道有多支同類型影片而留待人工確認。

### 網頁審核（已實作）

- 新增 `serve` 指令與 `app/server.py`：本機審核服務，提供進度網頁並接受核准與新增候選。僅綁定 127.0.0.1，檢查 Host，寫入需帶每次啟動產生的權杖；每個請求各自取得程序鎖，不會長時間占用。
- 網頁審核模式：展開曲目後可核准候選、把已配對曲目改用另一支，或貼上 YouTube 網址加入候選。核准沿用既有 `approve` 邏輯與 `approvals.json`，不同歌曲不得共用同一影片的檢查不變。
- 使用者以網址提供的影片透過 `videos.list` 取得標題與頻道，保存於 candidates 各曲目的 `manual`，與搜尋結果分開，refresh 後保留；仍須人工核准才會成為配對。
- 影片類型由審核者選擇，頁面依標題與頻道預填建議值。所有類型皆為「官方」類別；使用者決定不新增「非官方影片」類型，審核時從現有類型中選擇。
- 驗證：34 項離線測試通過（新增 3 項，含權杖、Host 檢查與重複影片阻擋）；已用真實資料啟動服務並截圖確認審核介面顯示。尚未在瀏覽器中實際送出核准。
- 依使用者回饋調整審核介面：目前選用的影片以與操作按鈕同尺寸的「已選用」方塊標示，同列按鈕對齊卡片底部；貼上網址的欄位移到查詢字串那一列的右側並精簡文字。
- 系統排程：已用 launchd 排定 2026-12-06 16:12 透過終端機執行一次 `resume`（純背景執行會被 macOS 隱私保護擋住桌面資料夾）；腳本位於 `~/.local/share/spotify-youtube-workflow/`，執行後自動移除排程。

## 2026-12-06

### 推送與 CI 修正

- 本機 5 筆 commit 已推送至 `wei-jie-wang/spotify-youtube-workflow` 的 `main`（最新 `fc9b488`）。推送發生在切換 GitHub CLI 啟用帳號為 `wei-jie-wang` 的同時，並非由助理執行 `git push`；推測為編輯器的自動同步，未確認。推送後啟用帳號已切回 `vic-wj-wang`。
- 推送後 GitHub Actions 失敗：`ubuntu-latest` 已是 Ubuntu 26.04，不再提供 Python 3.9，`setup-python` 步驟失敗，其餘組合被 fail-fast 取消；測試本身未執行。
- 依使用者決定，CI 的 Ubuntu 固定為 `ubuntu-24.04` 以繼續驗證 Python 3.9，並關閉 fail-fast 讓每個組合各自回報。
- 修正後的 CI 四個組合（Ubuntu 24.04／Windows × Python 3.9／3.12）全部通過。
- 依使用者要求將 `actions/checkout` 由 v4 升至 v7、`actions/setup-python` 由 v5 升至 v7（皆為 2026-12-06 查得的最新主要版本，執行環境為 Node.js 24），消除 Node.js 20 淘汰警告。

### 讓其他人審核：加密靜態頁與決定檔匯入（已實作）

- 新增 `export-review`：產生單一 `index.html`，歌單資料以 PBKDF2-HMAC-SHA256（600,000 次、16 bytes 隨機 salt）導出 256-bit 金鑰、AES-256-GCM（12 bytes 隨機 nonce）加密後內嵌，瀏覽器以 WebCrypto 解密。密碼只能互動輸入兩次或由環境變數 `REVIEW_PASSWORD` 提供，至少 12 個字元，不寫入任何檔案或輸出。匯出內容帶 `export_id`、`source_hash` 與匯出時間；匯出為唯讀操作。新增相依套件 `cryptography`（僅匯出時載入）。
- 審核頁沿用 `dashboard.py` 的同一份頁面：頁面腳本改為 `boot(D)`，「送出決定」抽成本機 API 與離線兩種實作；一般 `dashboard.html` 與 `serve` 的審核模式行為不變。離線模式的決定存於 localStorage（以 `export_id` 為鍵），列表標示「待匯出的決定」並可撤回；貼網址時在瀏覽器端依 `youtube.video_id` 的規則檢查格式。審核者名稱必填才能匯出決定檔。密碼畫面與匯出列沿用黑白編輯式風格。
- 新增 `import-review`：以 jsonschema 驗證決定檔，快照不同整份拒絕，逐筆核對曲目 ID；網址提出的影片先 `add_candidate` 再核准。衝突預設略過（`--overwrite` 覆寫），相同者視為已套用，單筆失敗不中斷，`--dry-run` 不寫入、不用配額。`approvals.json` 的匯入紀錄新增 `reviewer`（名稱、`via`、`export_id`），並新增 approvals 的 schema 驗證。
- 驗證：43 項離線測試通過（新增 9 項，`tests/test_remote_review.py`）。以 Node.js 的 WebCrypto 用頁面相同參數解密真實歌單的匯出檔；以無頭 Chrome 實際操作匯出頁（錯誤密碼、解密、核准、貼網址、撤回、重新整理後決定仍在、下載決定檔），對外請求只有 Google Fonts 與 `i.ytimg.com`；對下載的決定檔執行 `import-review --dry-run` 正常。一般進度頁與 `serve` 審核模式也以無頭 Chrome（示範資料副本）確認可用。尚未對真實資料做實際匯入，也尚未由其他人實際使用。

## 2026-12-07

### 審核頁調整（已完成）

- 尚未搜尋的曲目固定列在清單最後並加上「請手動更新」說明；未搜尋但已由人工核准的曲目顯示為「已配對」。
- 拿掉審核頁的影片類型下拉選單（使用者表示會造成困擾）。核准時記錄系統依標題與頻道判定的類型；審核者以網址提出的影片在決定檔中不帶類型，`import-review` 查到影片後才判定。決定檔的 `source_type` 改為可省略，舊的決定檔仍可匯入。

## 2026-12-12

### 第二階段：寫入 YouTube 私人播放清單（已實作，尚未實際執行）

- 使用者於 2026-12-12 明確同意開始第二階段，先以目前 matched 的曲目測試。`AGENTS.md` 的「No YouTube playlist writes in the MVP」改為只允許寫入本工具建立並記錄在 `youtube-playlist.json` 的私人播放清單，且需明確加上 `--write`。
- 新增 `youtube-login`：讀取 `tokens/youtube-client.json`（「電腦版應用程式」OAuth 用戶端），走 loopback 流程（只綁 `127.0.0.1`、由系統挑選的隨機 port、PKCE S256、`state` 檢查、`access_type=offline`、`prompt=consent`），scope 只要求 `https://www.googleapis.com/auth/youtube`。token 存於 `tokens/youtube.json`（權限 600、原子寫入）；access token 過期自動以 refresh token 更新，refresh 失敗（如 `invalid_grant`）時提示重新登入。輸出與錯誤訊息不含 token、client secret、授權碼。
- 新增 `publish <slug> [--write] [--title]`：預設只預覽（不寫檔、不呼叫寫入 API、未登入也能跑），列出將建立／沿用的清單、加入、更換、移除、略過的曲目與預估配額。`--write` 第一次建立 `privacyStatus=private` 的清單，之後只操作記錄的清單 ID；依歌單原始順序以 `snippet.position` 插入；改選影片會在原位置更換；不再 matched 會移除；每筆寫入前後 checkpoint。每次開始先以 `playlists.list`（只查記錄的 ID）與 `playlistItems.list` 核對：清單不存在或不是私人就停下；出現非本工具記錄的項目就停下且不刪除；上次已寫入但未記錄的項目會補記，不重複加入。配額用盡保留進度並回報已完成／剩餘筆數；影片已刪除或私人時該筆標為失敗並繼續。
- `api.request` 支援 HTTP method、JSON body、空回應（204），錯誤訊息附上 Google 的錯誤 reason（如 `quotaExceeded`），仍不含網址與回應內容；寫入請求不自動重試，避免重複加入。
- `youtube-playlist.json` 新增 jsonschema，納入 `validate`／`validate-all`（檔案不存在時不檢查）。
- 依官方文件確認：`playlists.insert`、`playlistItems.insert`、`playlistItems.delete` 各 50 單位，`playlists.list`、`playlistItems.list` 各 1 單位；每日 10,000 單位，太平洋時間午夜重置。配額用盡時官方文件列為 HTTP 403、reason `quotaExceeded`（第一階段實際觀察到的是 429，兩者都視為配額用盡）。另外官方配額頁目前寫明 `search.list` 每次 1 單位、另有每日 100 次的獨立上限，與第一階段記錄的「每次 100 單位」不同，尚未實測。同意畫面在「測試中」時，refresh token 7 天到期。
- 驗證：59 項離線測試通過（新增 15 項，`tests/test_publish.py`，以假的 API 函式模擬，不連網）；`validate-all` 通過。以真實資料執行預覽：將建立「少年遊（YouTube 測試）」，加入 50 首，略過 review 251、not_found 8、未搜尋 2，預估 2,550 單位（1 天）。尚未執行 `youtube-login` 與任何 `--write`，實際 OAuth 流程與 YouTube 寫入都還沒有實測。

## 2026-12-15

### 第一批審核結果與審核頁標題修正（已完成）

- 匯入審核者 LU 的第一批決定檔：24 筆全部套用，其中 7 筆為網址提出。匯入前逐筆對照影片標題與曲名、藝人，皆相符。
- 修正線上審核頁：審核者貼上網址後，原本只顯示「YouTube 影片 ＋ 影片 ID」，看起來像亂碼。現在會向 YouTube 的公開 oEmbed 查詢並顯示真正的標題與頻道；找不到影片時直接拒絕；禁止嵌入的影片顯示「無法取得影片標題，請點開確認」。已用無頭 Chrome 實際操作驗證。

## 2026-12-28

### 先寫入全部曲目、審核後再替換（已實作，尚未實際寫入）

- 背景：2026-12-21 曾在使用者自己的帳號建立過測試清單，寫入 3 首後在第 4 筆遇到 `HTTP 409（SERVICE_UNAVAILABLE）` 停下；該記錄已封存為 `youtube-playlist.<帳號>-test-20261221.json`，程式不會讀取它。2026-12-28 改以另一個帳號（頻道名稱 Lowei）授權。使用者決定先把所有曲目寫入，審核後再替換。當天實際寫入：建立新的私人清單並加入 195 首後配額用完停下，核對結果與記錄一致，剩 106 首待隔天續寫。
- `publish` 新增 `--provisional`：review 曲目以進度頁縮圖那一支候選（未被排除、理由最少）暫定寫入，並在記錄標 `provisional`。同一支影片不重複使用，matched 優先。排序邏輯抽到 `matching.ranked`／`plausible`，與進度頁共用。不修改來源、候選、配對與核准檔。
- 暫定曲目核准後：影片相同只改記錄，不同則原位置更換。已寫入的暫定曲目不因漏帶旗標或候選排序變動而移除或更換；影片失效時改用下一支候選，沒有可用候選才移除。帶旗標時，原本 matched 但退回 review 的曲目若影片仍是可用候選，保留並改標暫定。
- `youtube-playlist.json` 的 schema 新增選填的 `provisional`，舊記錄視為 false。
- 寫入前間隔 1 秒；遇到 409、500、502、503、504 時等待 5、15、45 秒，每次先用 `playlistItems.list` 核對再決定補記或重試。核對失敗、清單有不明項目或缺少已寫入的曲目（可能是 YouTube 回傳舊資料）時不重試寫入。配額錯誤不重試，訊息說明何時以什麼指令接續。
- 預覽分開列出已配對、暫定、更換、移除、轉為正式、維持不動與略過原因。
- 驗證：76 項離線測試與 `validate-all` 通過。真實資料預覽：已配對 74 首、暫定 227 首、略過 10 首（沒有候選 4、候選全部被排除 4、未搜尋 2），預估 15,100 單位、2 天。尚未執行 `--write`，暫定寫入與重試都還沒有對真實 YouTube 實測。

## 2026-12-29

### 首次寫入完成

- 配額重置後執行 `publish --provisional --write`，剩下的 106 首全部加入，沒有失敗，也沒有遇到 409／5xx。私人清單「少年遊（YouTube 測試）」共 301 首：正式 74、暫定 227。之後的唯讀預覽顯示「與記錄一致」，沒有待處理項目。
- 未寫入 10 首：沒有候選 #56、#132、#278、#308；候選全部被排除 #101、#215、#299、#300；未搜尋 #310、#311。
- Repository 被改成私人（原因不明），GitHub Pages 因此關閉、線上審核頁 404。經使用者同意改回公開並重新啟用 Pages（來源 `gh-pages`），線上頁面的 sha256 與 2026-12-15 的匯出檔相同。
