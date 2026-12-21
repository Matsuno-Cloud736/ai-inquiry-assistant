# AI 問い合わせ自動仕分け＆返信下書きツール

EC ショップなどに届く問い合わせメールを Claude API で分析し、**カテゴリ・緊急度・要約・返信の下書き**をまとめて作るツールです。
担当者は、緊急度順に並んだレポートを上から確認して、下書きを直して送るだけになります。

## できること

| 機能 | 内容 |
|---|---|
| 自動分類 | 注文・配送 / 返品・交換 / 料金・請求 / 商品の質問 / 不具合・クレーム / 営業・その他 |
| 緊急度・感情の判定 | 誤配送・二重請求・強い不満などを「緊急度 高」として先頭に表示 |
| 情報の抽出 | 顧客名・注文番号を本文や署名から抜き出す |
| 返信の下書き | 会社情報 (FAQ・規定) に書かれた事実だけを使って作成。書かれていないことは約束しない |
| 要確認の判定 | 返金判断・法的な主張・強いクレームは「要確認」にして担当者へ回す |
| 出力 | Excel で開ける CSV (文字化けしない BOM 付き) と、ブラウザで見る HTML レポート |

## 工夫した点

- **出力の形式を保証**: Claude の Structured Outputs (JSON スキーマ指定) で、分類名などが必ず決めた値になるようにしています。
- **事実にないことを書かせない**: 返信は会社情報に書かれた内容だけを根拠にし、在庫や日付などの不明点は「確認のうえご連絡します」とします。
- **コストを抑える**: 全件で共通の会社情報をプロンプトキャッシュに乗せ、2件目以降の入力料金を下げています。
- **止まらない**: API エラー・回答の拒否・JSON の崩れが起きても処理を続け、その件だけ「要確認」として残します。
- **並列処理**: 複数件を同時に処理し、結果は入力順を保ちます。
- **テスト**: API を呼ばずに動くテストを用意しています (Claude の応答をモックで再現)。

## 使い方

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. API キーなしで動作確認 (キーワード分類のデモモード)
python -m inquiry_assistant samples/inquiries.csv --demo

# 2. Claude で分析 (認証は `ant auth login` か .env の ANTHROPIC_API_KEY)
python -m inquiry_assistant samples/inquiries.csv --profile samples/company_profile.md

# .eml ファイルのフォルダも読めます (メールソフトから書き出したもの)
python -m inquiry_assistant samples/eml --profile samples/company_profile.md
```

結果は `output/results.csv` と `output/report.html` に出力されます。

### 入力 CSV の形式

| 列 | 内容 |
|---|---|
| id | 問い合わせの番号 |
| received_at | 受信日時 |
| sender | 差出人 |
| subject | 件名 |
| body | 本文 |

### 会社情報ファイル

`samples/company_profile.md` のように、配送・返品・支払いなどの規定を Markdown で書きます。返信の下書きはこの内容だけを根拠に作られます。

## 構成

```
inquiry_assistant/
  loader.py    CSV / .eml の読み込み
  analyzer.py  Claude による分析 (+ デモ用のキーワード分類)
  report.py    CSV・HTML レポートの出力
  cli.py       コマンドライン
samples/       架空のショップの問い合わせと会社情報
tests/         テスト (python -m unittest discover tests)
```

## 導入先に合わせた拡張例

- Gmail / Outlook から直接読み込む (IMAP・Gmail API)
- 結果を Google スプレッドシートや Slack に送る
- 問い合わせ管理ツール (Zendesk など) と連携する
- 分類カテゴリや返信のトーンを業種に合わせて変える

## 動作環境

Python 3.9 以上 / anthropic SDK

## ライセンス

MIT License です。詳しくは [LICENSE](LICENSE) を参照してください。
