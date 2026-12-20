"""問い合わせの分析 (分類・緊急度・要約・返信下書き)。

- ClaudeAnalyzer   : Claude API で分析する本番用
- RuleBasedAnalyzer: キーワードで分類するデモ・テスト用 (API キー不要)
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Optional

from .models import CATEGORIES, SENTIMENTS, URGENCIES, Analysis, Inquiry, Result

DEFAULT_MODEL = "claude-opus-5-5"
# 安全上の理由で断られた場合に、サーバー側で別モデルへ切り替える機能に対応したモデル
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-fable-5-2"}

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": CATEGORIES},
        "urgency": {"type": "string", "enum": URGENCIES},
        "sentiment": {"type": "string", "enum": SENTIMENTS},
        "summary": {"type": "string", "description": "問い合わせ内容の1〜2文の要約"},
        "customer_name": {"type": "string", "description": "本文や署名から分かる顧客名。不明なら空文字"},
        "order_number": {"type": "string", "description": "注文番号。不明なら空文字"},
        "needs_human": {"type": "boolean", "description": "担当者の判断が必要か"},
        "needs_human_reason": {"type": "string", "description": "needs_human が true の理由。false なら空文字"},
        "reply_draft": {"type": "string", "description": "顧客への返信メールの下書き"},
    },
    "required": ["category", "urgency", "sentiment", "summary", "customer_name", "order_number",
                 "needs_human", "needs_human_reason", "reply_draft"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """あなたは EC ショップのカスタマーサポート担当です。届いた問い合わせメールを分析し、返信の下書きを作ります。

分析の基準:
- urgency「高」: 不具合・誤配送・二重請求・強い不満など、放置すると損害や炎上につながるもの。「中」: 期限のある手続き。「低」: 一般的な質問や営業。
- needs_human: 返金・補償の判断、会社情報に書かれていない事項、法的な主張、強いクレームは true にする。

返信下書きのルール:
- 下の「会社情報」に書かれている事実だけを使う。書かれていないこと (在庫・日付・金額・可否) は約束せず、「確認のうえご連絡します」とする。
- 丁寧で簡潔なビジネスメール。宛名・お詫びやお礼・回答・次の行動・署名の順。
- 営業メールには返信せず、reply_draft は空文字にする。

# 会社情報
"""


class RuleBasedAnalyzer:
    """キーワードで分類するデモ用の分析器。精度は Claude 版より低い。"""

    RULES = [
        ("不具合・クレーム", ["壊れ", "破損", "不良", "動かな", "届いたが", "ひどい", "最悪", "クレーム"]),
        ("返品・交換", ["返品", "交換", "キャンセル"]),
        ("料金・請求", ["請求", "二重", "料金", "領収書", "支払"]),
        ("注文・配送", ["配送", "届かな", "発送", "到着", "注文"]),
        ("営業・その他", ["ご提案", "営業", "サービスのご案内", "広告"]),
    ]
    URGENT_WORDS = ["至急", "早急", "壊れ", "破損", "二重", "届かな", "最悪"]

    def analyze(self, inquiry: Inquiry) -> Analysis:
        text = inquiry.subject + "\n" + inquiry.body
        category = next((c for c, words in self.RULES if any(w in text for w in words)), "商品の質問")
        urgent = any(w in text for w in self.URGENT_WORDS)
        order = re.search(r"(?:注文番号|ご注文番号|注文No\.?)[：:\s]*([A-Za-z0-9\-]+)", text)
        needs_human = category in ("不具合・クレーム", "料金・請求")
        reply = "" if category == "営業・その他" else (
            "お問い合わせいただきありがとうございます。\n内容を確認のうえ、担当者よりあらためてご連絡いたします。"
        )
        return Analysis(
            category=category,
            urgency="高" if urgent else ("低" if category in ("商品の質問", "営業・その他") else "中"),
            sentiment="不満" if category == "不具合・クレーム" else "普通",
            summary=inquiry.subject,
            order_number=order.group(1) if order else "",
            needs_human=needs_human,
            needs_human_reason="キーワード判定で要確認" if needs_human else "",
            reply_draft=reply,
        )


class ClaudeAnalyzer:
    """Claude API で問い合わせを分析する。"""

    def __init__(self, company_profile: str, client=None, model: Optional[str] = None, effort: str = "medium"):
        if client is None:
            import anthropic
            client = anthropic.Anthropic()  # ANTHROPIC_API_KEY か `ant auth login` の認証を自動で使う
        self.client = client
        self.model = model or os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.effort = effort
        # 会社情報は全件で共通なので、キャッシュして2件目以降の入力料金を下げる
        self.system = [{"type": "text", "text": SYSTEM_PROMPT + company_profile,
                        "cache_control": {"type": "ephemeral"}}]

    def _request(self, inquiry: Inquiry):
        params = dict(
            model=self.model,
            max_tokens=16000,
            system=self.system,
            messages=[{"role": "user", "content":
                       f"受信日時: {inquiry.received_at}\n差出人: {inquiry.sender}\n件名: {inquiry.subject}\n\n{inquiry.body}"}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": ANALYSIS_SCHEMA}},
        )
        if self.model in _FALLBACK_MODELS:
            return self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
        return self.client.messages.create(**params)

    def analyze(self, inquiry: Inquiry) -> Analysis:
        import anthropic

        try:
            response = self._request(inquiry)
        except anthropic.RateLimitError:
            return _failed("API の利用上限に達しました。時間をおいて再実行してください。")
        except anthropic.APIStatusError as e:
            return _failed(f"API エラー ({e.status_code}): {e.message}")
        except anthropic.APIConnectionError:
            return _failed("API に接続できませんでした。ネットワークを確認してください。")

        if response.stop_reason == "refusal":
            return _failed("AI が回答を控えたため、担当者が確認してください。")
        if response.stop_reason == "max_tokens":
            return _failed("回答が長すぎて途中で切れました。")
        text = "".join(b.text for b in response.content if b.type == "text")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return _failed("AI の回答を読み取れませんでした。")
        return Analysis(**data)


def _failed(reason: str) -> Analysis:
    return Analysis(category="営業・その他", urgency="中", sentiment="普通", summary="(分析できませんでした)",
                    needs_human=True, needs_human_reason=reason, error=reason)


def analyze_all(inquiries: List[Inquiry], analyzer, workers: int = 4,
                on_progress: Optional[Callable[[int, int], None]] = None) -> List[Result]:
    """複数件を並列で分析する。結果は入力と同じ順番で返す。"""
    results: List[Optional[Result]] = [None] * len(inquiries)
    done = 0

    def work(i: int):
        return i, Result(inquiry=inquiries[i], analysis=analyzer.analyze(inquiries[i]))

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for i, result in pool.map(work, range(len(inquiries))):
            results[i] = result
            done += 1
            if on_progress:
                on_progress(done, len(inquiries))
    return results
