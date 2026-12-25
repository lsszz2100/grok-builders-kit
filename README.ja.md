# Grok Builders Kit

[English](README.md) · [한국어](README.ko.md) · [中文](README.zh.md) · **日本語** · [Architecture](docs/architecture.md) · [Examples](examples)

Grok API を端末、Python、MCP から利用するツール集です。Python 3.9 以上で動作し、実行時は標準ライブラリのみを使います。

## インストールと30秒での使い方

```sh
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e .
printf 'Hello\n' | grok-kit chat --dry-run
```

プレビューにキーは不要です。環境変数 `XAI_API_KEY` を設定し、`grok-kit chat --stream` で会話を始めます。

## CLI

| コマンド | 主な機能 |
|---|---|
| `ask` | 単発の質問 |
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

## MCP

MCP クライアントの起動コマンドに `grok-kit serve` を指定すると、stdio 経由で質問、検索、コードレビューのツールを利用できます。

## テスト

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -t tests
```

[MIT](LICENSE) · [GitHub](https://github.com/lsszz2100/grok-builders-kit)
