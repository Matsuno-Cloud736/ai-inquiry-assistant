"""データの型定義。"""
from dataclasses import asdict, dataclass, field
from typing import Optional

CATEGORIES = ["注文・配送", "返品・交換", "料金・請求", "商品の質問", "不具合・クレーム", "営業・その他"]
URGENCIES = ["高", "中", "低"]
SENTIMENTS = ["好意的", "普通", "不満", "強い不満"]


@dataclass
class Inquiry:
    id: str
    received_at: str
    sender: str
    subject: str
    body: str


@dataclass
class Analysis:
    category: str
    urgency: str
    sentiment: str
    summary: str
    customer_name: str = ""
    order_number: str = ""
    needs_human: bool = False
    needs_human_reason: str = ""
    reply_draft: str = ""
    error: Optional[str] = None


@dataclass
class Result:
    inquiry: Inquiry
    analysis: Analysis = field(default=None)

    def to_row(self) -> dict:
        row = {f"inquiry_{k}": v for k, v in asdict(self.inquiry).items()}
        row.update(asdict(self.analysis))
        return row
