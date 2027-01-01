# Grok Builders Kit

[English](README.md) · [한국어](README.ko.md) · [中文](README.zh.md) · **日本語** · [Architecture](docs/architecture.md) · [Examples](examples)

[![GitHub stars](https://img.shields.io/github/stars/lsszz2100/grok-builders-kit?style=social)](https://github.com/lsszz2100/grok-builders-kit/stargazers)
[![Listed in Awesome-MCP-Servers](https://img.shields.io/badge/awesome--mcp--servers-AIAnytime-6b4fbb.svg)](https://github.com/AIAnytime/Awesome-MCP-Servers)

Grok API を端末、Python、MCP から利用するツール集です。Python 3.9 以上で動作し、実行時は標準ライブラリのみを使います。

## インストールと30秒での使い方

```sh
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e .
printf 'Hello\n' | grok-kit chat --dry-run
```

プレビューにキーは不要です。環境変数 `XAI_API_KEY`（または `GROK_API_KEY`）を設定し、`grok-kit chat --stream` で会話を始めます。既定の API ホストは `https://api.grok.com/v1`（2026-12-17 からの Grok API の新しいホーム）です。旧ホスト `https://api.x.ai/v1` も引き続き使え、`--base-url` または `XAI_BASE_URL` で指定できます。

## CLI

| コマンド | 主な機能 |
|---|---|
| `ask` | 単発の質問（`--image PATH|URL`、`--image-detail low|high|auto` で画像添付） |
| `chat` | 対話モード（/help、/reset、/save） |
| `batch` | JSONL の逐次処理 |
| `review` | コードや差分のレビュー |
| `research` | ウェブ検索と引用 |
| `content` | 韓国語や英語の記事作成 |
| `extract` | JSON Schema に沿ったデータ抽出 |
| `presets` | プリセット一覧 |
| `models` | 利用可能なモデル一覧 |
| `doctor` | 設定の確認 |
| `serve` | MCP サーバーの起動 |

## Python

```python
from grok_builders_kit import Grok

print(Grok().ask("Hello").text)
```

## ビジョン（画像理解）

`grok-4.7` はテキストと一緒に画像を受け取れます。`--image` または `images=` にローカルファイル（自動で base64 データ URL になります）か `https://` URL を渡します。JPEG・PNG・WebP・ICO、1 枚 25 MiB まで。

```sh
grok-kit ask "このスクリーンショットには何が書いてある？" --image shot.png --image-detail high
```

```python
from grok_builders_kit import Grok

print(Grok().ask("この画像を説明して", images=["shot.png"]).text)
```

画像はユーザーメッセージ内の `input_text` の前に `input_image` パートとして入ります。`detail` は `low`・`high`・`auto` のいずれか（省略可）。`store` は既定で `false` で、画像リクエストに対して xAI が推奨する設定です。MCP ツール `grok_ask` も `images` と `image_detail` を受け付けます。

## MCP

MCP クライアントの起動コマンドに `grok-kit serve` を指定すると、stdio 経由で質問、検索、コードレビューのツールを利用できます。

## ⭐ 役に立ったら

grok-builders-kit が役に立ったら **[リポジトリにスターを付けてください](https://github.com/lsszz2100/grok-builders-kit/stargazers)**。他のビルダーが見つける助けになります。バグやアイデアは [Issues](https://github.com/lsszz2100/grok-builders-kit/issues) へ。

## テスト

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -t tests
```

[MIT](LICENSE) · [GitHub](https://github.com/lsszz2100/grok-builders-kit)
