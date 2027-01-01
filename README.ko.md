# grok-builders-kit (한국어 요약)

[English](README.md) · **한국어** · [中文](README.zh.md) · [日本語](README.ja.md) · [Architecture](docs/architecture.md) · [Examples](examples)

[TensorBlock awesome-mcp-servers](https://github.com/TensorBlock/awesome-mcp-servers/blob/main/docs/ai--llm-integration.md) AI·LLM 통합 목록과 [Sagargupta16 awesome-mcp-servers](https://github.com/Sagargupta16/awesome-mcp-servers) AI & ML 목록, [AIAnytime Awesome-MCP-Servers](https://github.com/AIAnytime/Awesome-MCP-Servers) 개발자 도구 목록에 등재되어 있습니다.

[![GitHub stars](https://img.shields.io/github/stars/lsszz2100/grok-builders-kit?style=social)](https://github.com/lsszz2100/grok-builders-kit/stargazers)

Grok API를 터미널·파이썬 코드·MCP 클라이언트에서 바로 쓰는 도구 모음입니다. 런타임 의존성은 0개이고, 파이썬 3.9 이상이면 설치 즉시 동작합니다.

## 무엇을 해결하나

첫 호출은 어디서나 두 줄이면 됩니다. 문제는 그다음입니다. 재시도, `Retry-After` 존중, 스트리밍, 멀티턴 대화(`chat`), CI가 파싱할 수 있는 JSON, 에이전트가 모델을 부르는 통로. 이 저장소는 그 "그다음"만 모아 작게 만들었습니다.

공식 SDK를 이미 잘 쓰고 있다면 그대로 쓰셔도 됩니다. 이 도구는 의존성을 넣기 어려운 곳을 위해 있습니다. CI 러너, 폐쇄된 빌드 서버, `pipx` 환경, 파이썬 파일 하나만 허용하는 에이전트 샌드박스.

## 설치

```bash
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e .
```

설치 없이 바로 쓰려면:

```bash
PYTHONPATH=src python -m grok_builders_kit --help
```

## 30초 시작

```bash
export XAI_API_KEY="xai-..."        # https://console.x.ai → API Keys (GROK_API_KEY도 동작)

grok-kit ask "이 에러 로그 원인만 짚어줘" --stream
grok-kit review src/app.py --focus 동시성
grok-kit research "최근 Grok API 변경 사항"
grok-kit ask "이 스크린샷에 뭐가 있지?" --image shot.png --image-detail high
```

키가 없어도 됩니다. 모든 명령에 `--dry-run`이 있어서, 실제로 전송될 요청 본문을 그대로 출력하고 끝납니다. 네트워크도 키도 필요 없습니다.

## 명령

| 명령 | 하는 일 |
| --- | --- |
| `ask` | 질문 하나, 답 하나 (`--stream`, `--web`, `--image PATH|URL`, `--image-detail low|high|auto`, `--json`) |
| `chat` | 대화형 멀티턴 REPL (`/help`, `/reset`, `/save`) |
| `batch <path>` | JSONL 순차 처리 (표준 입력은 `-`). `grok-kit batch prompts.jsonl --out results.jsonl --fail-fast` |
| `review` | 파일이나 diff를 구조화된 코드 리뷰로 (`--focus`, `--language`) |
| `research` | 실시간 웹 검색 + 출처 URL |
| `content` | 한국어·영어 장문 작성, `--plan`은 개요만 JSON으로 |
| `extract` | JSON 스키마에 맞춘 데이터 추출 |
| `presets` | 내장 시스템 프롬프트 목록 |
| `models` | 키로 접근 가능한 모델 목록 |
| `doctor` | 설정 점검, `--check`는 `/models` 호출 |
| `serve` | MCP 서버 실행(stdio) |

배치 입력은 한 줄에 `{"id":"a","prompt":"Hello","web":true}` 같은 JSON 객체 하나씩 작성합니다.
`prompt`만 필수이고 생략한 ID는 `null`로 표시됩니다. 빈 줄과 `#` 주석은 건너뜁니다.
1,048,576자를 초과한 줄은 개별 오류로 처리합니다. `--dry-run`으로 API 키 없이
요청 본문을 미리 볼 수 있습니다.

[templates](templates)에서 코드 리뷰·조사·콘텐츠 기획용 배치 예제를 받을 수 있습니다.

## 대화형 chat

```sh
grok-kit chat --stream --save session.md
printf 'Hello\nSummarize our chat\n' | grok-kit chat --dry-run
```

`/help`, `/history`, `/reset` (`/new`), `/model [name]`, `/preset [name]`,
`/system [text]`, `/save [FILE]`, `/exit` (`/quit`).

`/system ""`로 시스템 지정을 해제합니다. 요청에는 최근 20턴이 포함되며, 저장하면 마지막 초기화 이후 모든 대화가 일반 Markdown 파일에 기록됩니다.

## 비전(이미지 이해)

`grok-4.7`은 글과 이미지를 함께 받습니다. 로컬 파일, `https://` URL, `data:image/...` URL을 넘길 수 있고, 로컬 파일은 읽어서 base64 데이터 URL로 전송합니다(JPEG·PNG·WebP·ICO, 이미지당 25MiB까지 — API 제한).

```sh
grok-kit ask "이 에러 스크린샷에 뭐라고 쓰여 있어?" --image shot.png
grok-kit ask "이 두 차트를 비교해줘" --image a.png --image b.png --image-detail high
grok-kit ask "이 다이어그램 설명해줘" --image https://example.org/diagram.png
```

```python
answer = grok.ask(
    "이 스크린샷의 표를 읽어 CSV로 돌려줘.",
    images=["shot.png"],
    image_detail="high",
)
```

요청 본문은 Responses API가 기대하는 모양대로, 한 user 메시지의 `input_text` 앞에 `input_image` 파트들이 옵니다. `detail`은 `low`, `high`, `auto` 중 선택이며 생략할 수 있습니다. `store`는 기본 `false`이고 이는 이미지 요청에 대해 xAI가 권장하는 설정입니다. MCP 도구 `grok_ask`도 `images`·`image_detail` 인자를 그대로 받습니다.

## 파이썬에서

```python
from grok_builders_kit import Grok

grok = Grok()                                  # XAI_API_KEY(또는 GROK_API_KEY)를 읽습니다
print(grok.ask("이 테스트가 왜 불안정한지 설명해줘").text)

# 스키마가 보장되는 JSON
review = grok.review_code(open("src/client.py").read(), focus="재시도 안전성")
for f in review["findings"]:
    print(f["severity"], f["location"], f["fix"])

# 실시간 검색 + 출처
answer = grok.research("최근 Grok 릴리스 변경점", domains=["x.ai", "docs.x.ai"])
print(answer.text, answer.citations)
```

리뷰 결과의 `verdict`는 `approve`, `approve-with-nits`, `request-changes` 중 하나입니다. 스키마를 요청에 함께 보내기 때문에 산문이 섞여 나올 수 없습니다.

## 프리셋

`code-review`, `repo-audit`, `research-brief`, `content-ko`, `outreach-en`, `devils-advocate`, `refactor-plan`, `data-extract`.

프리셋은 그냥 데이터입니다. `grok.build_request(prompt, preset="code-review")`로 전송될 본문을 그대로 확인하고, 필요하면 복사해서 고치면 됩니다.

## MCP 서버

```json
{
  "mcpServers": {
    "grok": { "command": "grok-kit", "args": ["serve"], "env": { "XAI_API_KEY": "xai-..." } }
  }
}
```

`grok_ask`, `grok_review`, `grok_research` 세 도구를 stdio 위 JSON-RPC 2.0으로 제공합니다. MCP SDK 없이 동작하므로 SDK를 설치할 수 없는 환경에서도 붙습니다. `grok_ask`는 `images`(파일 경로·URL 배열)와 `image_detail`도 받습니다.

## 테스트

```bash
make test      # unittest + pytest, 네트워크·키 불필요
make dryrun    # 실제 요청 본문 확인
```

전송 계층을 가짜로 바꿔서 "네트워크로 나갔을 내용"을 검증합니다. 헤더, 재시도 횟수, 백오프 값, SSE 프레이밍, CLI 종료 코드까지. CI에는 실제 API 호출이 없습니다. 파이썬 3.9~3.13 매트릭스, 휠 빌드 후 새 가상환경 설치, MCP 핸드셰이크, 시크릿 스캔까지 돌립니다.

## 설계 원칙

- 런타임 의존성 0개. JSON API 하나에 `urllib`이면 충분합니다.
- **새 API 호스트, 예전 호스트도 계속 동작.** 기본 base URL은 2026-12-17부터 Grok API의 새 주소인 `https://api.grok.com/v1`입니다. `api.x.ai`도 계속 지원되므로 `--base-url https://api.x.ai/v1`(`XAI_BASE_URL`)이나 `Grok(base_url="https://api.x.ai/v1")`로 쓸 수 있습니다. 키는 `XAI_API_KEY`에서 읽고, 비어 있으면 `GROK_API_KEY`를 씁니다.
- **SDK 없이 비전 입력.** `images=`는 로컬 파일을 base64 데이터 URL로 읽어 `input_image` 파트로 넣고, 텍스트 경로는 그대로 둡니다.
- `store`는 기본 `false`. 서버에 프롬프트를 남기지 않습니다. 필요할 때만 `--store`.
- 4xx는 재시도하지 않습니다. 요청이 틀린 것이지 서버가 아픈 것이 아닙니다.
- `Retry-After`가 있으면 그 값을 따르고 `max_backoff`로 상한을 둡니다.
- 프리셋은 읽고 고칠 수 있는 데이터입니다.

아직 없는 것: 비동기 클라이언트, 이미지 생성·영상·음성 엔드포인트. 전송 계층 위에 얹으면 되는 작은 일이라 인터페이스는 미리 열어 두었습니다.

## ⭐ 도움이 되었다면

grok-builders-kit이 쓸모 있었다면 **[저장소에 별을 눌러 주세요](https://github.com/lsszz2100/grok-builders-kit/stargazers)** — 다른 빌더가 이 도구를 찾는 데 도움이 됩니다. 버그와 아이디어는 [Issues](https://github.com/lsszz2100/grok-builders-kit/issues)로 남겨 주세요.

## 라이선스

MIT © Sangseon Lee (AI_Innovation_Studio)
