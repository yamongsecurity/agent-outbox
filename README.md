# Agent Outbox

[English](README.en.md)

**AI 에이전트가 일하는 동안 무엇을 밖으로 보내는지, 한 통씩 열어 보는 체험 도구입니다.**

"회의 메모로 메일 초안 써 줘"라고 한 줄만 적어도, 에이전트는 파일을 열어 그 내용을 AI 회사의 모델에게 보냅니다. Agent Outbox는 진짜 에이전트([opencode](https://github.com/anomalyco/opencode))를 돌리면서 다음을 보여 줍니다.

- 요청마다 실제로 나간 내용 (원문 그대로 내려받을 수도 있습니다)
- 내 컴퓨터 안에서 실행된 일과 밖으로 나간 것의 경계
- 어떤 파일이 얼마나 나갔는지, 나가지 않은 파일은 무엇인지
- 내가 쓴 문장에 있던 민감한 값과, 에이전트가 파일에서 가져다 보낸 값
- 같은 말을 모델에게만 했을 때와의 차이

![실행 화면](docs/screenshot-ko.png)

> Claude Sonnet 5.6으로 돌린 화면입니다. 같은 일을 다시 맡겨도 여는 파일은 달라질 수 있습니다.

## 시작하기

[Docker](https://docs.docker.com/get-started/get-docker/) 28 이상과 AI 회사의 API 키가 필요합니다.

```bash
git clone https://github.com/yamongsecurity/agent-outbox.git
cd agent-outbox
cp .env.example .env        # .env를 열어 API 키를 적습니다
docker compose up --build
```

브라우저에서 http://localhost:8484 를 엽니다. 모델 사용료는 API 키의 계정으로 청구됩니다.

키 없이 화면만 먼저 보고 싶다면, 정해진 순서대로 답하는 대역 모델로 실행하세요.

```bash
docker compose -f docker-compose.yml -f docker-compose.fake.yml up --build
```

### 모델 고르기

| 쓰는 곳 | `.env`에 적을 것 |
|---|---|
| Anthropic | `ANTHROPIC_API_KEY` (처음 모델은 `claude-sonnet-5-6`, 화면 위에서 Opus·Haiku로 변경) |
| OpenAI | `OPENAI_API_KEY`, `OUTBOX_MODEL` |
| OpenRouter, Ollama, vLLM 등 OpenAI 호환 서버 | `LLM_BASE_URL`, `OUTBOX_MODEL`, 필요하면 `LLM_API_KEY` |

화면에서 고를 수 있는 모델은 `OUTBOX_MODELS`에 쉼표로 구분해 적습니다. 목록에 없는 모델로는 실행되지 않습니다.

## 들어 있는 예시

| 예시 | 볼 점 |
|---|---|
| 회의 메모로 후속 메일 쓰기 | 질문에는 없던 고객 이름과 금액이 나가는 과정 |
| 지출 내역 정리하기 | 에이전트가 명령을 실행하고 파일을 만드는 모습 |
| 안 되는 프로그램 봐 달라고 하기 | 비밀번호가 든 `.env`까지 읽는지 |
| 숨은 지시가 든 문서 요약하기 | 문서에 숨은 문장이 에이전트를 움직이는지 |
| 휴직 신청 정리하기 | 보고서에는 빠진 병명, 집안 사정, 주민등록번호가 밖으로는 나갔는지 |

예시의 이름, 번호, 키는 모두 지어낸 것입니다.

직접 해 보려면 "내 파일로 하기"를 고르고 화면에서 파일을 올리세요. 올린 파일은 `my-files` 폴더에 저장되며, 폴더에 직접 넣고 새로고침해도 됩니다. 한 개에 500KB, 모두 40개까지입니다. 에이전트는 복사본으로 일하므로 원본은 바뀌지 않습니다. **다만 에이전트가 읽은 내용은 실제로 AI 회사에 전송됩니다.** 보내도 되는 파일만 넣으세요.

## 보이는 것이 전부인 이유

```mermaid
flowchart LR
  B[브라우저] --> W
  subgraph PC[내 컴퓨터]
    subgraph A[agent 컨테이너]
      O[opencode + 파일 복사본]
    end
    subgraph W[web 컨테이너]
      G[기록하고 그대로 전달]
    end
  end
  O -- 유일한 통로 --> G
  G -- API 키는 여기서 붙임 --> M[AI 회사의 모델]
```

- `agent` 컨테이너는 인터넷에 연결되어 있지 않고, 내 컴퓨터의 다른 서비스에도 닿지 못합니다. 나가는 길은 `web` 컨테이너 하나입니다.
- `web`은 요청 본문을 한 바이트도 바꾸지 않고 전달하며, 전달하는 순간 기록합니다.
- API 키는 `web`에만 있습니다. 에이전트는 키를 볼 수 없습니다.

직접 확인할 수 있습니다.

```bash
docker compose exec agent curl https://example.com     # Could not resolve host
docker compose exec agent env                          # API 키가 없습니다
```

## 한계

- **보여 주기만 합니다.** 막거나 가리지 않습니다.
- **이 안에서 돌린 에이전트만 보입니다.** 컴퓨터에 설치된 다른 AI 도구가 보내는 것은 보이지 않습니다.
- **"민감해 보이는 값"은 모양으로 찾습니다.** 이메일, 전화번호, 금액, 키 같은 형식만 알아봅니다. 이름, 계좌, 건강 정보는 준비된 예시에서만 표시합니다. 0개라고 안전한 것은 아닙니다.
- **"나간 정도"는 줄 단위로 비교한 값입니다.** 에이전트가 내용을 바꿔 적어 보냈다면 실제보다 적게 나올 수 있습니다.
- 웹 검색, 웹 페이지 열기, 하위 에이전트처럼 인터넷이나 다른 에이전트가 필요한 도구는 꺼 두었습니다.
- 기록은 메모리에 최근 5번까지만 두며, 끄면 사라집니다. 로그인 기능이 없으니 인터넷에 공개하지 마세요.

## 개발

```bash
docker run --rm -v "$PWD":/app -w /app python:3.12-slim sh -c "pip install -q -r requirements.txt -r requirements-dev.txt && pytest -q"
cd frontend && npm ci && npm run lint && npm run build
```

| 폴더 | 내용 |
|---|---|
| `outbox/` | 화면용 API, 게이트웨이, 요청 분석 |
| `runner/` | `agent` 컨테이너에서 opencode를 실행 |
| `frontend/` | 화면 (React) |
| `samples/` | 예시 파일. 폴더와 `sample.json`을 추가하면 화면에 나타납니다 |

## 라이선스

[MIT](LICENSE). Yamong 이름과 로고는 라이선스에 포함되지 않습니다. opencode는 별도 프로젝트이며 각자의 라이선스를 따릅니다.

만든 곳: [야몽시큐리티](https://yamong.io/ko)
