"""結果の出力 (Excel で開ける CSV と、ブラウザで見る HTML レポート)。"""
import csv
import html
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import List

from .models import CATEGORIES, Result

URGENCY_ORDER = {"高": 0, "中": 1, "低": 2}
URGENCY_COLOR = {"高": "#d93025", "中": "#e37400", "低": "#5f6368"}


def sort_for_triage(results: List[Result]) -> List[Result]:
    """担当者が上から順に対応できるよう、要確認 → 緊急度 → 受信日時の順に並べる。"""
    return sorted(results, key=lambda r: (not r.analysis.needs_human,
                                          URGENCY_ORDER.get(r.analysis.urgency, 9),
                                          r.inquiry.received_at))


def write_csv(results: List[Result], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [r.to_row() for r in sort_for_triage(results)]
    with path.open("w", encoding="utf-8-sig", newline="") as f:  # BOM 付きで Excel でも文字化けしない
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["inquiry_id"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_html(results: List[Result], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    e = html.escape
    counts = Counter(r.analysis.category for r in results)
    urgent = sum(1 for r in results if r.analysis.urgency == "高")
    human = sum(1 for r in results if r.analysis.needs_human)

    summary_cells = "".join(f"<li>{e(c)}: <b>{counts.get(c, 0)}</b></li>" for c in CATEGORIES)
    cards = []
    for r in sort_for_triage(results):
        a, q = r.analysis, r.inquiry
        badge = '<span class="human">要確認</span>' if a.needs_human else ""
        reason = f'<p class="reason">理由: {e(a.needs_human_reason)}</p>' if a.needs_human_reason else ""
        reply = (f"<details><summary>返信の下書き</summary><pre>{e(a.reply_draft)}</pre></details>"
                 if a.reply_draft else '<p class="muted">返信不要</p>')
        cards.append(f"""
<article>
  <header>
    <span class="urgency" style="background:{URGENCY_COLOR.get(a.urgency, '#5f6368')}">緊急度 {e(a.urgency)}</span>
    <span class="cat">{e(a.category)}</span>{badge}
    <span class="muted">{e(q.received_at)} / {e(q.sender)}</span>
  </header>
  <h2>{e(q.subject)}</h2>
  <p>{e(a.summary)}</p>
  <p class="muted">顧客名: {e(a.customer_name or '不明')} / 注文番号: {e(a.order_number or '-')} / 感情: {e(a.sentiment)}</p>
  {reason}{reply}
</article>""")

    path.write_text(f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><title>問い合わせ仕分けレポート</title>
<style>
body{{font-family:-apple-system,"Hiragino Sans",sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#202124}}
.stats{{display:flex;gap:2rem;flex-wrap:wrap}} .stats ul{{margin:0;padding-left:1.2rem}}
article{{border:1px solid #dadce0;border-radius:8px;padding:1rem 1.2rem;margin:1rem 0}}
article h2{{font-size:1.05rem;margin:.5rem 0}}
.urgency{{color:#fff;border-radius:4px;padding:2px 8px;font-size:.8rem}}
.cat{{margin:0 .5rem;font-weight:600}} .human{{background:#fce8e6;color:#c5221f;border-radius:4px;padding:2px 8px;font-size:.8rem}}
.muted{{color:#5f6368;font-size:.85rem}} .reason{{color:#c5221f;font-size:.9rem}}
pre{{white-space:pre-wrap;background:#f8f9fa;padding:.8rem;border-radius:6px}}
</style></head><body>
<h1>問い合わせ仕分けレポート</h1>
<p class="muted">作成: {datetime.now():%Y-%m-%d %H:%M} / 全 {len(results)} 件</p>
<div class="stats">
  <div><b>緊急度「高」: {urgent} 件</b><br><b>要確認: {human} 件</b></div>
  <ul>{summary_cells}</ul>
</div>
{''.join(cards)}
</body></html>""", encoding="utf-8")
    return path
