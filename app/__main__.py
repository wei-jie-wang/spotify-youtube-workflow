import argparse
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
                print(f"驗證通過：{len(paths)} 個歌單及 Matching Rules")
    except (ValueError, APIError, OSError, KeyError, TypeError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
