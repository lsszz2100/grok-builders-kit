# Grok Builders Kit

[English](README.md) · [한국어](README.ko.md) · **中文** · [日本語](README.ja.md) · [Architecture](docs/architecture.md) · [Examples](examples)

通过命令行、Python 或 MCP 使用 Grok API。需要 Python 3.9+，运行时仅使用标准库。

## 安装与 30 秒上手

```sh
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e .
printf 'Hello\n' | grok-kit chat --dry-run
```

预览无需密钥。设置环境变量 `XAI_API_KEY` 后，运行 `grok-kit chat --stream` 开始对话。

## CLI

| 命令 | 主要功能 |
|---|---|
| `ask` | 单次提问 |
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

## MCP

在 MCP 客户端中配置启动命令 `grok-kit serve`，通过 stdio 提供问答、搜索和代码审查工具。

## 测试

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -t tests
```

[MIT](LICENSE) · [GitHub](https://github.com/lsszz2100/grok-builders-kit)
