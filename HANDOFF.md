# Spotify → YouTube Workflow 交接文件

更新日期：2026-09-26。這是本次對話的工作交接摘要，不是完整逐字稿；另一台電腦或新的助理可由此接手。

## 目前進度

MVP 程式已建立，先前已通過 18 項本機離線測試，並成功推送到個人 GitHub 的 `main`。尚未完成真實 Spotify / YouTube API 驗收；不要將程式完成解讀為「少年遊」已轉換完成。

- Repository：https://github.com/wei-jie-wang/spotify-youtube-workflow
- Remote：`https://github.com/wei-jie-wang/spotify-youtube-workflow.git`
- 分支：`main`
- 交接前最新程式 commit：`e008886` — `feat: add resumable Spotify to YouTube MVP workflow`
- 規則 commit：`ba088ac` — `feat: add conservative YouTube matching rules`
- 原電腦路徑：`/Users/vic.wj.wang/Desktop/WJW_Github/spotify-youtube-workflow`
- 本次建立文件前，工作目錄乾淨。此文件本身是否已推送，請以接手時的 Git 狀態為準。

## 使用者已確認的需求與決定

1. 依 `PROJECT_BRIEF.md` 先完成 MVP，不做 Phase 2 的 YouTube 播放清單建立或寫入。
2. 將 Spotify Playlist URL 轉為完整、有原始排序的曲目資料，再搜尋 YouTube 候選並依規則比對。
3. 原始來源、搜尋候選、Matching Rules、人工核准必須分離；重算不可覆蓋人工核准。
4. 支援 cache、checkpoint、resume，以及 Markdown / JSON、資料驗證與 CI。
5. GitHub 必須使用個人 owner `wei-jie-wang`，不是原先登入的 `vic-wj-wang`。
6. 此專案的 Git 提交者已設為 `wei-jie-wang <vicwong00@gmail.com>`，使用 repository-local 設定。
7. 使用者所說的「handoff」是本 Markdown 交接文件，不是遠端控制或移動 Codex 對話。

第一個真實驗收歌單：**少年遊**

https://open.spotify.com/playlist/0gh4ZDRLKmIVfGJNnN5RtC

需求文件中的 198 首是範例／預期值，實際數量必須從 API 讀取並核對。

## 已實作內容

| 檔案 | 職責 |
|---|---|
| `app/__main__.py` | CLI：login、import-spotify、map-youtube、resume、review、approve、validate、validate-all |
| `app/spotify.py` | PKCE OAuth、本機 callback、token 刷新、完整分頁、快照檢查、Spotify URL 解析 |
| `app/youtube.py` | YouTube Data API 搜尋，每次最多 10 個候選 |
| `app/matching.py` | 曲名／藝人／版本比對、來源類型及信心判斷 |
| `rules/youtube-matching.yaml` | 類型優先序、排除與版本模式、Topic 政策、可信頻道關係 |
| `app/workflow.py` | 原始匯入、逐首 checkpoint、搜尋快取、人工核准、報表與歷史 |
| `app/storage.py` | 原子寫入、JSON、環境變數載入、資料 hash |
| `app/validation.py` | JSON Schema 與順序、數量、ID / URL、重複影片等完整性檢查 |
| `app/api.py` | HTTP 請求、有限重試、避免在錯誤中暴露 API Key |
| `tests/` | 18 項離線測試，包含 API mock、分頁、版本、快取、中斷續跑、人工核准 |
| `.github/workflows/validate.yml` | Python 3.9 / 3.12 測試及資料驗證 |
| `examples/demo/` | 合成示範，絕不是「少年遊」真實資料 |

另有 `README.md`（使用說明）、`WORKFLOW.md`（操作與驗收）、`AGENTS.md`（協作規範）、`PROJECT_BRIEF.md`（原始需求）。

每個歌單的輸出在 `data/playlists/<slug>/`：

- `spotify.json`、`spotify.md`
- `youtube-candidates.json`
- `youtube-mapping.json`、`youtube-mapping.md`
- `review.md`
- `approvals.json`（人工核准後）
- `mapping-history.json`

共用搜尋快取為 `cache/youtube-search.json`。

## 驗證與尚未確認事項

已確認：

- 18 項離線測試通過；最近一次是在提交 MVP 時。
- 規則及合成示範資料驗證通過。
- `.env` 被 Git 忽略，未上傳憑證。
- 使用者完成 GitHub 帳號登入後，CLI 身分為 `wei-jie-wang`，目標 repository 具有 push 權限，`git push -u origin main` 成功。

尚未確認：

- 使用者是否已填完 `.env`；曾建立空白範本，但本次交接沒有讀取其內容。
- Spotify OAuth 是否完成，以及真實歌單能否完整讀取。
- YouTube API Key 與配額是否可用。
- 「少年遊」的真實候選、mapping、人工審核與最終完整性。
- 遠端 GitHub Actions 的執行結果；只確認已提供 CI 設定，未查核執行紀錄。

README 的「尚未在 GitHub 執行 CI」是推送前文字，不能當作目前遠端的確定狀態；接手時應查核 Actions。

## 換電腦接手

程式目前使用 `fcntl` 程序鎖，適用 macOS / Linux；Windows 原生 Python 尚未支援，應使用 WSL 或先處理跨平台鎖。

在新電腦取得程式並建立環境：

```bash
git clone https://github.com/wei-jie-wang/spotify-youtube-workflow.git
cd spotify-youtube-workflow
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Git 提交者設定不會隨 clone 移轉，需在新 checkout 設定：

```bash
git config --local user.name wei-jie-wang
git config --local user.email vicwong00@gmail.com
```

若要推送，先確認該電腦的 GitHub CLI 身分與 Git credential 設定。VS Code 的帳號、`gh` 的登入和 Git 提交者資訊不等同：

```bash
gh api user --jq .login
gh auth status
```

若個人帳號尚未加入，執行 `gh auth login --hostname github.com --web` 並在瀏覽器選 `wei-jie-wang`。若已加入多個帳號，可使用：

```bash
gh auth switch --hostname github.com --user wei-jie-wang
```

之前使用 `vic-wj-wang` 時目標 repository 回傳 404；改以 `wei-jie-wang` 驗證後成功。不要因為 404 就任意改 remote owner 或建立另一個 repository。

### 環境變數與授權

在新 checkout 沒有 `.env` 時才複製範本，不覆蓋已有設定：

```bash
cp .env.example .env
chmod 600 .env
```

需要填入的欄位是 `SPOTIFY_CLIENT_ID` 與 `YOUTUBE_API_KEY`，callback 保持如下；其他 secret 欄位目前可留空：

```dotenv
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
YOUTUBE_API_KEY=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
```

Spotify Developer App 的 Redirect URI 必須與此完全一致。此 MVP 使用 PKCE，不需要 Spotify Client Secret。Google Cloud 專案需啟用 YouTube Data API v3。帳號／開發模式資格與 API 存取限制如遇問題，再查當時官方文件。

`.env`、`tokens/`、一般 `data/`、`cache/`、`.venv/` 均不隨 Git 移轉。新電腦重新設定憑證並執行 OAuth；若原電腦後續有真實 cache、核准紀錄及候選，需另外安全搬移對應 data / cache，才能沿用搜尋進度。不要把私密資料加入 Git 當作搬移手段。

## 建議下一步：完成真實 MVP 驗收

先閱讀 `AGENTS.md` 和 `README.md`，確認 working tree、設定與 API 憑證是否就緒，但不要將 secret 值輸出到對話或 log。

```bash
python -m unittest discover -s tests -v
python -m app validate-all
python -m app --root examples/demo validate-all

python -m app login
python -m app import-spotify "https://open.spotify.com/playlist/0gh4ZDRLKmIVfGJNnN5RtC"
```

OAuth 需要使用者在瀏覽器完成授權。匯入後，以指令實際列印的 slug 執行下列步驟；歌單名稱可能已變更：

```bash
python -m app map-youtube "<實際 playlist-slug>"
python -m app validate "<實際 playlist-slug>"
```

驗收時核對原始曲目總數、順序、多位藝人、每首搜尋狀態、mapping 狀態及 review 清單。中斷／配額耗盡後：

```bash
python -m app resume "<實際 playlist-slug>"
```

人工確認官方頻道關係後，更新 YAML 的 `channels` 並離線重算：

```bash
python -m app review "<實際 playlist-slug>"
```

人工查看影片並核對版本後，才用 `approve` 保存決定；範例請見 README。不要為了提高 matched 數量而降低證據要求。

## 已知限制與接手注意事項

- 可信頻道名單初始為空，合理候選通常先進 review；這是保守設計，並非已驗證的官方來源資料庫。
- 標題寫 Official、搜尋排名第一、或頻道名像藝人，都不足以自動證明官方身分。
- Topic 僅作 audio 候選，仍需證據；不得優先於已確認的官方 MV 等來源。
- 曲名與所有藝人採文字比對；翻譯、別名、混音命名等可能增加人工 review。未做聲音或畫面辨識。
- Live / Remix / Acoustic / Edit 等版本差異必須保守處理；同優先度多個高信心候選需 review。
- 每首歌只有一個基本搜尋查詢、最多 10 候選；不是完整搜尋引擎。
- 搜尋進度逐首保存；Spotify 匯入中斷則重新讀取，不是 Spotify 分頁級 resume。
- Spotify 本機、不可用或非歌曲項目會中止匯入，不會悄悄略過。
- 來源快照變動會停止覆蓋，需另用 `--root` 匯入；差異同步未實作。
- 人工核准獨立保存，refresh / 規則重算不得覆蓋它。
- 檔案各自原子寫入，但多份報表不是單一交易；中斷後由 resume / review 重建。
- 規則變更盡量與程式變更分開 commit；推送前核對個人帳號與 remote。
- Phase 2（建立／修改 YouTube playlist）未實作，也不在目前授權範圍。

## 可貼給下一個助理的接手提示

> 請先閱讀本 repository 的 AGENTS.md、HANDOFF.md、README.md 及 PROJECT_BRIEF.md。MVP 已完成程式與離線測試，最新程式 commit 為 e008886，已推送 wei-jie-wang/spotify-youtube-workflow 的 main。接下來先確認現有憑證與授權狀態，不顯示 secret，並協助完成「少年遊」真實 API 驗收。保留來源排序、cache、候選與人工核准，不做 Phase 2 YouTube playlist 寫入。先檢查現有狀態，不必重建整個專案。
