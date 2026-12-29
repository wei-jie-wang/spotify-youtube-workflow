import argparse
import os
from pathlib import Path
import sys
from . import aliases, validation
from .api import APIError
from .matching import TYPES, load_rules
from .spotify import Spotify, login, playlist_id
from .storage import load_env, read
from .workflow import approve, folder, import_source, lock, run


def main():
    # Redirected Windows output can default to an encoding without Chinese.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Spotify → YouTube 可審核的 MVP workflow")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="設定、token、資料及快取根目錄")
    parser.add_argument("--rules", type=Path, default=Path(__file__).resolve().parent.parent / "rules/youtube-matching.yaml")
    parser.add_argument("--aliases", type=Path, help="藝人別名表；預設為 <root>/data/artists/aliases.json")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("login")
    imp = sub.add_parser("import-spotify")
    imp.add_argument("url")
    for name in ("map-youtube", "resume", "review", "validate"):
        command = sub.add_parser(name)
        command.add_argument("slug")
        if name in ("map-youtube", "resume"):
            command.add_argument("--refresh", action="store_true")
    serving = sub.add_parser("serve", help="啟動本機審核網頁")
    serving.add_argument("slug")
    serving.add_argument("--port", type=int, default=8765)
    serving.add_argument("--no-open", action="store_true", help="不自動開啟瀏覽器")
    sub.add_parser("validate-all")
    exporting = sub.add_parser("export-review", help="匯出以密碼保護的靜態審核頁給其他人")
    exporting.add_argument("slug")
    exporting.add_argument("--out", type=Path, required=True, help="輸出目錄；寫入其中的 index.html")
    importing = sub.add_parser("import-review", help="匯入審核者的決定檔")
    importing.add_argument("slug")
    importing.add_argument("file", type=Path)
    importing.add_argument("--overwrite", action="store_true", help="覆寫影片不同的既有人工核准")
    importing.add_argument("--dry-run", action="store_true", help="只檢查並印出摘要，不寫入、不使用配額")
    sub.add_parser("youtube-login", help="以 OAuth 登入要寫入播放清單的 YouTube 帳號")
    publishing = sub.add_parser("publish", help="把曲目寫入本工具建立的私人播放清單；預設只預覽、只含 matched")
    publishing.add_argument("slug")
    publishing.add_argument("--write", action="store_true", help="實際寫入 YouTube（會消耗配額）")
    publishing.add_argument("--provisional", action="store_true", help="待審核的曲目也先以最可能的候選影片寫入，標為暫定")
    publishing.add_argument("--title", help="第一次建立時的播放清單名稱；預設為「<歌單名稱>（YouTube 測試）」")
    approval = sub.add_parser("approve")
    approval.add_argument("slug")
    approval.add_argument("position", type=int)
    approval.add_argument("video_id")
    approval.add_argument("--source-type", required=True, choices=[t for t in TYPES if t != "unknown"])
    approval.add_argument("--note", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    load_env(root / ".env")
    alias_table = args.aliases or root / "data/artists/aliases.json"
    try:
        if args.command == "serve":
            from .server import create
            server, _ = create(root, args.slug, args.rules, alias_table, args.port)
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"審核網頁：{url}（只接受本機連線；按 Ctrl-C 結束）", flush=True)
            if not args.no_open:
                import webbrowser
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("已結束。")
            return 0
        with lock(root):
            if args.command == "login":
                login(root)
                print("Spotify 授權已儲存。")
            elif args.command == "import-spotify":
                print(import_source(root, Spotify(root).playlist(playlist_id(args.url))))
            elif args.command in ("map-youtube", "resume", "review"):
                mapped = run(root, args.slug, args.rules, refresh=getattr(args, "refresh", False), offline=args.command == "review", aliases_path=alias_table)
                print(" / ".join(f"{s}: {sum(r['status'] == s for r in mapped['tracks'])}" for s in ("matched", "review", "not_found")))
                if mapped["aliases_hash"] is None:
                    print("未套用藝人別名：缺少別名表或此歌單的 artist-inventory.json，以 Spotify 原始名稱搜尋與比對。")
                print(folder(root, args.slug) / "review.md")
                print(folder(root, args.slug) / "dashboard.html")
            elif args.command == "export-review":
                from . import remote
                password = os.environ.get("REVIEW_PASSWORD")
                if password is None:
                    import getpass
                    password = getpass.getpass("審核頁密碼（至少 12 個字元）：")
                    remote.check_password(password)
                    if getpass.getpass("再輸入一次：") != password:
                        raise ValueError("兩次輸入的密碼不同")
                target, export_id = remote.export(root, args.slug, args.rules, args.out.resolve(), password, alias_table)
                print(f"審核頁已匯出：{target}")
                print(f"export_id：{export_id}。請把頁面與密碼分開交給審核者；審核者匯出的決定檔用 import-review 匯入。")
            elif args.command == "import-review":
                from . import remote
                results = remote.import_review(root, args.slug, args.file, args.rules, alias_table, args.overwrite, args.dry_run)
                names = {"applied": "將套用" if args.dry_run else "套用", "same": "已相同", "skipped": "略過衝突", "failed": "失敗"}
                if args.dry_run:
                    print("dry-run：只檢查，未寫入任何檔案、未使用配額。")
                print(" / ".join(f"{names[k]} {sum(r[0] == k for r in results)} 筆" for k in names))
                for outcome, position, message in results:
                    if outcome in ("skipped", "failed") or (args.dry_run and outcome == "applied"):
                        print(f"{names[outcome]} #{position}：{message}")
                return 1 if any(r[0] in ("skipped", "failed") for r in results) else 0
            elif args.command == "youtube-login":
                from .youtube_account import login as youtube_login
                youtube_login(root)
                print("YouTube 授權已儲存。接著可先執行 publish 預覽。")
            elif args.command == "publish":
                from . import publish
                from .youtube_account import Account
                account = Account(root)
                if not args.write:
                    print("\n".join(publish.preview(root, args.slug, args.title, account.call if account.logged_in() else None, args.provisional)))
                    return 0
                lines, failures, problem = publish.run(root, args.slug, account.call, args.title, args.provisional)
                print("\n".join(lines))
                if failures:
                    print(f"無法加入 {len(failures)} 首（影片可能已刪除或設為私人），已標為失敗；改選影片後重跑會再試：")
                    print("\n".join(f"  {publish.label(row)}：{why}" for row, why in failures))
                if problem:
                    print(f"錯誤：{problem}", file=sys.stderr)
                    return 1
                print(f"完成。記錄於 {folder(root, args.slug) / 'youtube-playlist.json'}")
                return 1 if failures else 0
            elif args.command == "approve":
                if not args.note.strip():
                    raise ValueError("核准需提供審核說明")
                approve(root, args.slug, args.position, args.video_id, args.source_type, args.note, args.rules, alias_table)
                print("人工核准已保存。")
            else:
                load_rules(args.rules)
                if read(alias_table) is not None:
                    aliases.validate(read(alias_table))
                paths = [folder(root, args.slug)] if args.command == "validate" else sorted((root / "data/playlists").glob("*"))
                for path in paths:
                    data = read(path / "spotify.json")
                    validation.source(data)
                    aliases.resolve(alias_table, path / "artist-inventory.json", data)
                    if (path / "youtube-candidates.json").exists():
                        validation.candidates(data, read(path / "youtube-candidates.json"))
                    if (path / "youtube-mapping.json").exists():
                        validation.mapping(data, read(path / "youtube-mapping.json"))
                    if (path / "youtube-playlist.json").exists():
                        validation.playlist(data, read(path / "youtube-playlist.json"))
                print(f"驗證通過：{len(paths)} 個歌單及 Matching Rules")
    except (ValueError, APIError, OSError, KeyError, TypeError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
