"""問い合わせの読み込み (CSV / .eml フォルダ)。"""
import csv
import email
import html
import re
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import List

from .models import Inquiry

REQUIRED_COLUMNS = {"id", "received_at", "sender", "subject", "body"}


def load_csv(path: Path) -> List[Inquiry]:
    """列 id, received_at, sender, subject, body を持つ CSV を読む (Excel の UTF-8 BOM にも対応)。"""
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV に必要な列がありません: {', '.join(sorted(missing))}")
        return [Inquiry(**{k: (row.get(k) or "").strip() for k in REQUIRED_COLUMNS}) for row in reader]


def _eml_body(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_type() == "text/html":
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return text.strip()


def load_eml_dir(path: Path) -> List[Inquiry]:
    """フォルダ内の .eml ファイル (メールソフトから書き出したもの) を読む。"""
    inquiries = []
    for i, file in enumerate(sorted(Path(path).glob("*.eml")), start=1):
        msg = email.message_from_bytes(file.read_bytes(), policy=policy.default)
        try:
            received = parsedate_to_datetime(msg["Date"]).strftime("%Y-%m-%d %H:%M")
        except Exception:
            received = ""
        inquiries.append(Inquiry(
            id=file.stem or str(i),
            received_at=received,
            sender=str(msg.get("From", "")),
            subject=str(msg.get("Subject", "")),
            body=_eml_body(msg),
        ))
    return inquiries


def load(path: Path) -> List[Inquiry]:
    path = Path(path)
    if path.is_dir():
        return load_eml_dir(path)
    if path.suffix.lower() == ".csv":
        return load_csv(path)
    raise ValueError("入力は .csv ファイルか、.eml の入ったフォルダを指定してください")
