"""コマンドラインの入口。

例:
  python -m inquiry_assistant samples/inquiries.csv --profile samples/company_profile.md
  python -m inquiry_assistant samples/inquiries.csv --demo        # API キーなしで動作確認
"""
import argparse
import sys
from pathlib import Path

from .analyzer import ClaudeAnalyzer, RuleBasedAnalyzer, analyze_all
from .loader import load
from .report import write_csv, write_html


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="問い合わせメールを AI で仕分けし、返信の下書きを作ります。")
    parser.add_argument("input", help="問い合わせの CSV ファイル、または .eml の入ったフォルダ")
    parser.add_argument("--profile", default="samples/company_profile.md", help="会社情報・FAQ (返信の根拠)")
    parser.add_argument("--out", default="output", help="出力フォルダ (既定: output)")
    parser.add_argument("--workers", type=int, default=4, help="同時に処理する件数")
    parser.add_argument("--demo", action="store_true", help="AI を使わずキーワードで分類する (動作確認用)")
    args = parser.parse_args(argv)

    try:
        inquiries = load(Path(args.input))
    except (OSError, ValueError) as e:
        print(f"入力を読み込めませんでした: {e}", file=sys.stderr)
        return 1
    if not inquiries:
        print("問い合わせが0件でした。", file=sys.stderr)
        return 1

    if args.demo:
        analyzer = RuleBasedAnalyzer()
    else:
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        profile = Path(args.profile).read_text(encoding="utf-8")
        analyzer = ClaudeAnalyzer(company_profile=profile)

    print(f"{len(inquiries)} 件を分析します ({'デモ' if args.demo else 'Claude'})")
    results = analyze_all(inquiries, analyzer, workers=args.workers,
                          on_progress=lambda d, t: print(f"\r  {d}/{t}", end="", flush=True))
    print()

    out = Path(args.out)
    csv_path = write_csv(results, out / "results.csv")
    html_path = write_html(results, out / "report.html")
    failed = sum(1 for r in results if r.analysis.error)
    print(f"CSV : {csv_path}\nHTML: {html_path}")
    if failed:
        print(f"※ {failed} 件は分析に失敗しました (レポートで「要確認」になっています)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
