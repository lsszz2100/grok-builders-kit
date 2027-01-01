# Grok Builders Kit

[English](README.md) · [한국어](README.ko.md) · **中文** · [日本語](README.ja.md) · [Architecture](docs/architecture.md) · [Examples](examples)

[![GitHub stars](https://img.shields.io/github/stars/lsszz2100/grok-builders-kit?style=social)](https://github.com/lsszz2100/grok-builders-kit/stargazers)
[![Listed in Awesome-MCP-Servers](https://img.shields.io/badge/awesome--mcp--servers-AIAnytime-6b4fbb.svg)](https://github.com/AIAnytime/Awesome-MCP-Servers)

通过命令行、Python 或 MCP 使用 Grok API。需要 Python 3.9+，运行时仅使用标准库。

## 安装与 30 秒上手

```sh
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e .
printf 'Hello\n' | grok-kit chat --dry-run
```

预览无需密钥。设置环境变量 `XAI_API_KEY`（或 `GROK_API_KEY`）后，运行 `grok-kit chat --stream` 开始对话。默认 API 地址是 `https://api.grok.com/v1`（2026-12-17 起 Grok API 的新地址）；旧地址 `https://api.x.ai/v1` 仍可用，通过 `--base-url` 或 `XAI_BASE_URL` 指定即可。

## CLI

| 命令 | 主要功能 |
|---|---|
| `ask` | 单次提问（`--image PATH|URL`、`--image-detail low|high|auto` 可附图片） |
| `chat` | 多轮对话（/help、/reset、/save） |
| `batch` | 按行处理 JSONL |
| `review` | 审查代码或差异 |
| `research` | 网络搜索与引用 |
| `content` | 撰写韩文或英文文章 |
| `extract` | 按 JSON Schema 提取数据 |
| `presets` | 列出预设 |
| `models` | 列出可用模型 |
| `doctor` | 检查配置 |
| `serve` | 启动 MCP 服务 |

## Python

```python
from grok_builders_kit import Grok

print(Grok().ask("Hello").text)
```

## 视觉（图像理解）

`grok-4.7` 支持图片输入。用 `--image` 或 `images=` 传入本地文件（自动转 base64 数据 URL）或 `https://` 链接；支持 JPEG、PNG、WebP、ICO，单张最大 25 MiB。

```sh
grok-kit ask "这张截图里写了什么？" --image shot.png --image-detail high
```

```python
from grok_builders_kit import Grok

print(Grok().ask("描述这张图", images=["shot.png"]).text)
```

图片以 `input_image` 部件位于用户消息的 `input_text` 之前，`detail` 可为 `low`、`high` 或 `auto`。默认 `store: false`，也是 xAI 对图片请求的建议设置。MCP 工具 `grok_ask` 同样接受 `images` 和 `image_detail`。

## MCP

在 MCP 客户端中配置启动命令 `grok-kit serve`，通过 stdio 提供问答、搜索和代码审查工具。

## ⭐ 如果对你有帮助

如果 grok-builders-kit 对你有用，请 **[给仓库点个 Star](https://github.com/lsszz2100/grok-builders-kit/stargazers)**，帮助更多开发者发现它。问题和建议欢迎提到 [Issues](https://github.com/lsszz2100/grok-builders-kit/issues)。

## 测试

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -t tests
```

[MIT](LICENSE) · [GitHub](https://github.com/lsszz2100/grok-builders-kit)
