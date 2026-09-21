# PROJECT_BRIEF.md

# Spotify → YouTube Playlist Workflow

## 1. 專案目標

建立一套可重複執行的 Workflow，將 Spotify 播放清單轉換為結構化資料，並自動搜尋、比對對應的 YouTube 官方影片。

核心流程：

```text
Spotify Playlist URL
→ 取得 Spotify Playlist 完整曲目
→ 輸出 Markdown / JSON
→ 搜尋 YouTube 候選影片
→ 套用 Matching Rules
→ 產生 Mapping 結果
→ 人工 Review 不確定項目
→ Phase 2：建立 YouTube Playlist
```

此專案必須支援未來更換不同 Spotify Playlist URL 後，直接重複執行，不需要重新開發流程。

第一個真實測試案例：

- Playlist：少年遊
- Spotify URL：
  https://open.spotify.com/playlist/0gh4ZDRLKmIVfGJNnN5RtC?si=nR72Ui62RoaOp19FwkUrew&utm_source=copy-link&pi=QQvCNR1ZTaGlM

---

## 2. MVP 範圍

第一版 MVP 只做到：

1. 接收 Spotify Playlist URL
2. 透過 Spotify Web API + OAuth 取得完整 Playlist 資料
3. 保留 Spotify 原始曲目排序
4. 輸出 `spotify.json`
5. 輸出 `spotify.md`
6. 逐首搜尋 YouTube 候選影片
7. 套用 Matching Rules
8. 輸出 `youtube-candidates.json`
9. 輸出 `youtube-mapping.json`
10. 輸出 `youtube-mapping.md`
11. 輸出 `review.md`
12. 支援 checkpoint / cache / resume
13. 加入基本資料驗證與 CI

---

## 3. 非目標

MVP 暫時不處理：

- 自動建立 YouTube Playlist
- 自動修改既有 YouTube Playlist
- 自動刪除影片
- 自動接受低信心結果
- 使用 AI 自由判斷影片內容
- 以搜尋排名第一名直接視為正確結果
- 嘗試處理 Spotify 以外的音樂服務

Phase 2 再加入 YouTube Playlist 寫入能力。

---

## 4. 輸入

主要輸入：

```text
Spotify Playlist URL
```

例如：

```text
https://open.spotify.com/playlist/0gh4ZDRLKmIVfGJNnN5RtC
```

系統應自動解析 Playlist ID。

---

## 5. Spotify 輸出資料

每首 Track 至少保留：

```json
{
  "position": 1,
  "track_name": "Song A",
  "artists": ["Artist A"],
  "album": "Album A",
  "spotify_track_id": "xxx",
  "spotify_url": "https://open.spotify.com/track/xxx"
}
```

Playlist 層級至少包含：

```json
{
  "playlist_name": "少年遊",
  "spotify_playlist_id": "0gh4ZDRLKmIVfGJNnN5RtC",
  "spotify_url": "...",
  "track_count": 198,
  "tracks": []
}
```

---

## 6. Spotify Markdown

輸出位置建議：

```text
data/playlists/<playlist-slug>/spotify.md
```

格式：

```markdown
# 少年遊

| # | Artist | Track | Album |
|---|---|---|---|
| 1 | Artist A | Song A | Album A |
| 2 | Artist B | Song B | Album B |
```

注意：

- 原始 Spotify 排序不能改變
- 多位藝人應完整保留
- 不要省略 featuring artist

---

## 7. YouTube Mapping Workflow

每首 Spotify Track 進入 YouTube 搜尋。

基本搜尋字串：

```text
{Artist} {Track}
```

必要時可追加：

```text
official
official video
official audio
```

但「影片標題包含 Official」不能單獨作為官方判定依據。

---

## 8. YouTube 優先順序

預設優先順序：

```text
1. Official Music Video
2. Official Performance / Live Video
3. Official Visualizer
4. Official Lyric Video
5. Official Audio
6. Artist / Label 官方頻道中的其他正式版本
7. 找不到可靠來源 → Review
```

MVP 不自動接受：

```text
Fan upload
Lyrics channel
Re-upload
Unofficial MV
Reaction
Cover
Nightcore
Speed up
Slowed
Unofficial Remix
Compilation upload
```

例外：

如果 Spotify Track 本身就是 Remix / Live / Acoustic / Edit 等版本，則 YouTube 目標版本也應對應同版本。

---

## 9. Topic Channel 規則

YouTube 自動產生的：

```text
Artist - Topic
```

暫時視為：

```text
Official Audio 候選
```

但不應高於明確的官方 MV、Visualizer、Lyric Video。

此規則須寫在設定檔中，方便後續調整。

---

## 10. Matching 判斷條件

不能只看搜尋排名。

至少需比對：

```text
Track name
Artist
Featured artist
Version information
Video title
Channel name
Channel type
Artist / Label official relationship
Video type
```

必須特別處理：

```text
Remix
Live
Acoustic
Radio Edit
Extended Mix
Remaster
Cover
Featuring
Deluxe Version
Instrumental
Karaoke
```

例如 Spotify 為：

```text
Song A
```

YouTube 第一筆為：

```text
Song A (Live)
```

不得直接視為正確 Mapping。

---

## 11. Candidate 與 Approved Mapping 分離

資料要分三層：

```text
Spotify Source
↓
YouTube Candidates
↓
Approved Mapping
```

建議檔案：

```text
spotify.json
youtube-candidates.json
youtube-mapping.json
```

目的：

- Matching Rules 改變時，可重新計算 Mapping
- 不必重新消耗 YouTube Search API 配額
- 保留搜尋歷史與判斷脈絡

---

## 12. Mapping 狀態

每首 Track 必須有狀態：

```text
matched
review
not_found
```

定義：

### matched

可高度確認為正確影片。

### review

存在合理候選，但資訊不足或有版本疑義，需要人工確認。

### not_found

沒有找到可接受的候選。

---

## 13. Confidence

使用簡單三級：

```text
high
medium
low
```

不要在 MVP 建立複雜百分比評分。

範例：

```json
{
  "position": 1,
  "track": "Song A",
  "artist": "Artist A",
  "youtube_video_id": "abc123",
  "youtube_url": "https://www.youtube.com/watch?v=abc123",
  "source_type": "official_music_video",
  "status": "matched",
  "confidence": "high"
}
```

---

## 14. source_type

建議固定 enum：

```text
official_music_video
official_performance
official_live
official_visualizer
official_lyric_video
official_audio
artist_official_other
label_official_other
topic_audio
unknown
```

---

## 15. YouTube Mapping Markdown

輸出：

```text
youtube-mapping.md
```

格式：

```markdown
# 少年遊 — YouTube Mapping

| # | Artist | Track | YouTube | Type | Status | Confidence |
|---|---|---|---|---|---|---|
| 1 | Artist A | Song A | Official MV | MV | matched | high |
| 2 | Artist B | Song B | Official Audio | Audio | matched | high |
| 3 | Artist C | Song C | — | — | review | medium |
```

---

## 16. Review 輸出

另外產生：

```text
review.md
```

只列需要人工確認的項目。

格式建議：

```markdown
## #34 Artist C — Song C

Spotify:
- Track: Song C
- Artist: Artist C

Candidates:

1. Video title A
   Channel: Artist C
   Type: Official Live
   URL: ...

2. Video title B
   Channel: Artist C - Topic
   Type: Topic Audio
   URL: ...

Current status: review
```

目標是讓人工只需要檢查有疑問的少數曲目，而不是重新檢查全部 Playlist。

---

## 17. Checkpoint / Cache / Resume

Workflow 不可假設所有歌曲都會一次執行完成。

必須支援：

```text
checkpoint
cache
resume
```

例如：

```text
cache/youtube-search.json
```

已搜尋過的：

```text
Artist A + Song A
```

不得重複呼叫 YouTube Search API，除非使用者明確指定 refresh。

---

## 18. Resume 行為

重新執行 Workflow 時：

1. 讀取既有 cache
2. 檢查已完成 Track
3. 只搜尋尚未處理的 Track
4. 保持 Spotify 原始排序
5. 不覆蓋人工已核准結果
6. 新增或更新必要的 Candidate 資料
7. 產生最新 Mapping / Review

---

## 19. 建議 CLI

第一版可考慮：

```bash
python -m app import-spotify "<spotify-url>"
```

```bash
python -m app map-youtube "<playlist-slug>"
```

```bash
python -m app resume "<playlist-slug>"
```

```bash
python -m app review "<playlist-slug>"
```

若 CLI 會拖慢 MVP，可先用單一執行入口，再逐步拆分。

---

## 20. Matching Rules 設定檔

不要把規則全部硬編碼在程式裡。

建議：

```text
rules/youtube-matching.yaml
```

範例：

```yaml
priority:
  - official_music_video
  - official_performance
  - official_live
  - official_visualizer
  - official_lyric_video
  - official_audio
  - artist_official_other
  - label_official_other
  - topic_audio

reject:
  - fan_upload
  - cover
  - reaction
  - unofficial_remix
  - nightcore
  - sped_up
  - slowed

allow_topic_channel: true
allow_live_when_original_not_live: false
allow_remix_when_original_not_remix: false
```

這份 YAML 應成為日後主要的 Workflow 規則調整入口。

---

## 21. OAuth 與 Secret

需要：

### Spotify

- Spotify Client ID
- Spotify Client Secret
- OAuth token

### YouTube / Google

MVP 搜尋階段若使用 YouTube Data API，需要：

- Google API credentials
- YouTube Data API access

Phase 2 建立 Playlist 時需要 OAuth。

---

## 22. Secret 管理

任何 credential 都不得 commit 到 GitHub。

使用：

```text
.env
```

`.gitignore` 至少包含：

```gitignore
.env
tokens/
credentials/
*.token
```

提供：

```text
.env.example
```

只列變數名稱：

```env
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
YOUTUBE_API_KEY=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
```

不得包含真實值。

---

## 23. Repo 結構

建議：

```text
spotify-youtube-workflow/

├── AGENTS.md
├── README.md
├── PROJECT_BRIEF.md
├── WORKFLOW.md
├── .env.example
├── .gitignore
│
├── src/
│   ├── spotify/
│   │   ├── client.*
│   │   └── playlist.*
│   │
│   ├── youtube/
│   │   ├── client.*
│   │   └── search.*
│   │
│   ├── matching/
│   │   ├── matcher.*
│   │   └── scoring.*
│   │
│   ├── validation/
│   │   └── schema.*
│   │
│   └── cli.*
│
├── rules/
│   └── youtube-matching.yaml
│
├── data/
│   └── playlists/
│       └── <playlist-slug>/
│           ├── spotify.json
│           ├── spotify.md
│           ├── youtube-candidates.json
│           ├── youtube-mapping.json
│           ├── youtube-mapping.md
│           └── review.md
│
├── cache/
│   └── youtube-search.json
│
├── tests/
│
└── .github/
    └── workflows/
        └── validate.yml
```

---

## 24. Git / GitHub 版本控管

此專案應使用 Git。

每次規則修改應有獨立 commit。

例如：

```text
feat: add spotify playlist import
feat: add youtube search cache
feat: add initial matching rules
fix: reject live version for studio track
chore: update topic channel policy
```

Matching Rules 修改應盡量與程式碼修改分開 commit，方便追蹤差異。

---

## 25. GitHub Actions / CI

CI 不負責決定「哪支影片比較官方」。

CI 的工作是驗證資料與 Workflow 是否正常。

至少檢查：

```text
Spotify Track 是否都有 Track ID
Spotify Track position 是否連續
Track order 是否被改變
Artist / Track 是否空白
JSON 是否合法
YAML 是否合法
status 是否符合 enum
confidence 是否符合 enum
matched 是否都有 YouTube Video ID
matched 是否都有 YouTube URL
是否有異常重複 YouTube Video ID
資料 schema 是否正確
```

---

## 26. 不允許 CI 做的事情

不要讓 CI：

- 自由搜尋 YouTube 並接受第一筆結果
- 自動批准低信心 Mapping
- 自動修改人工核准結果
- 直接建立 YouTube Playlist
- 將 credential 寫進 log

---

## 27. MVP 驗收條件

以「少年遊」為第一個驗收案例。

完成條件：

### Spotify

- 可以成功讀取完整 Playlist
- Track 數量與 Spotify 一致
- 原始排序一致
- 所有 Track 都有 artist / track name
- 成功輸出 `spotify.json`
- 成功輸出 `spotify.md`

### YouTube

- 每首歌都有搜尋狀態
- 搜尋結果可 cache
- 中斷後可 resume
- 已搜尋曲目不重複耗用 API
- 每首歌都有 `matched` / `review` / `not_found`
- `matched` 有 Video ID / URL / source_type / confidence
- `review.md` 只列需要人工確認項目

### CI

- GitHub Actions 可自動跑 schema / 資料完整性驗證
- CI failure 能清楚指出錯誤原因

---

## 28. Phase 2：建立 YouTube Playlist

MVP 穩定後再加入。

流程：

```text
youtube-mapping.json
↓
只讀取 matched + 人工 approved
↓
Google OAuth
↓
建立 YouTube Playlist
↓
依 Spotify 原始順序加入影片
↓
輸出 Import Summary
```

---

## 29. Phase 2 規則

建立 Playlist 時：

- Playlist 名稱預設沿用 Spotify
- 保持 Spotify 原始排序
- `review` 不得自動加入
- `not_found` 不得自動加入
- 不可偷偷忽略失敗項目
- API 錯誤需保留 checkpoint
- 支援重新執行，但不可重複加入已成功的影片

---

## 30. Import Summary

Phase 2 完成後輸出：

```markdown
# Import Summary

Spotify tracks: 198
YouTube matched: 194
Imported: 194
Review: 3
Not found: 1
Failed during import: 0
```

---

## 31. 後續可能擴充

未來可以考慮：

- 多 Playlist 批次處理
- 差異同步
- Playlist 更新偵測
- YouTube Playlist 反向比對
- AI-assisted Review
- 依官方頻道白名單提高 confidence
- 根據 ISRC 提高 matching 準確率
- 支援 Apple Music / Tidal
- 匯出 CSV
- 產生音樂資料庫

---

## 32. Codex 開工優先順序

請依以下順序實作：

```text
1. 建立 repo 基本架構
2. 建立 .env.example / .gitignore
3. Spotify OAuth / Playlist import
4. spotify.json / spotify.md
5. YouTube search client
6. cache / resume
7. youtube-candidates.json
8. Matching Rules YAML
9. matcher
10. youtube-mapping.json / md
11. review.md
12. schema validation
13. tests
14. GitHub Actions CI
```

暫時不要做 Phase 2 YouTube Playlist 寫入。

---

## 33. 核心設計原則

此 Workflow 應符合：

```text
Repeatable
Resumable
Reviewable
Version-controlled
Rule-driven
Human-verifiable
```

最重要的是：

> 搜尋結果、判斷規則與人工核准必須分離。

這樣才能在未來修改 Matching Rules 時，不必重跑所有 API，也能保留每一次判斷與人工 Review 的歷史。
