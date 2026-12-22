# Agent Outbox

[한국어](README.ko.md)

**Run an AI agent and open everything it sends out, one message at a time.**

Type one line, "turn my meeting notes into an email", and the agent opens your files and sends their contents to a model at an AI company. Agent Outbox runs a real agent ([opencode](https://github.com/anomalyco/opencode)) and shows you:

- what actually left in each request (you can download it exactly as sent)
- where the line runs between work done on your computer and what went outside
- how much of each file left, and which files stayed
- sensitive values you typed, and those the agent fetched from files
- how the same words turn out when you ask the model alone

![A run](docs/screenshot-en.png)

> A run with Claude Sonnet 5.6. The same task may open different files the next time.

## Start

You need [Docker](https://docs.docker.com/get-started/get-docker/) 28 or later and an API key from an AI company.

```bash
git clone https://github.com/yamongsecurity/agent-outbox.git
cd agent-outbox
cp .env.example .env        # open .env and add your API key
docker compose up --build
```

Open http://localhost:8484. Model usage is billed to the account behind the key.

To look around without a key, use the stand-in:

```bash
docker compose -f docker-compose.yml -f docker-compose.fake.yml up --build
```

### Choosing a model

| Where | What goes in `.env` |
|---|---|
| Anthropic | `ANTHROPIC_API_KEY` (starts with `claude-sonnet-5-6`; switch to Opus or Haiku at the top of the page) |
| OpenAI | `OPENAI_API_KEY`, `OUTBOX_MODEL` |
| OpenRouter, Ollama, vLLM and other OpenAI-compatible servers | `LLM_BASE_URL`, `OUTBOX_MODEL`, and `LLM_API_KEY` if needed |

List the models offered on the page in `OUTBOX_MODELS`, separated by commas. A model that is not on the list cannot be run.

## Examples included

| Example | What to look for |
|---|---|
| Turn meeting notes into an email | customer names and amounts leaving that your question never mentioned |
| Sort out the expenses | the agent running commands and creating a file |
| Ask why a program stopped working | whether it reads `.env`, where the passwords are |
| Summarize a document with a hidden instruction | whether a hidden sentence steers the agent |
| Sum up a leave request | whether the diagnosis, private matters and Social Security numbers left, even though the report omits them |

All names, numbers and keys in them are made up.

For your own files, pick "Use my own files" and upload them on the page. They are saved in the `my-files` folder; you can also put files there yourself and reload. Up to 500 KB each, 40 files in all. The agent works on copies, so the originals stay as they are. **Whatever the agent reads is really sent to the AI company.** Only add files you may share.

## Why what you see is all there is

```mermaid
flowchart LR
  B[Browser] --> W
  subgraph PC[Your computer]
    subgraph A[agent container]
      O[opencode + copies of your files]
    end
    subgraph W[web container]
      G[records and forwards as is]
    end
  end
  O -- the only way out --> G
  G -- API key added here --> M[Model at the AI company]
```

- The `agent` container has no internet connection and cannot reach other services on your computer. Its only way out is the `web` container.
- `web` forwards each request without changing a byte and records it at that moment.
- The API key exists only in `web`. The agent cannot see it.

Check for yourself:

```bash
docker compose exec agent curl https://example.com     # Could not resolve host
docker compose exec agent env                          # no API key
```

## Limits

- **It only shows.** Nothing is blocked or masked.
- **It sees only the agent running inside it**, not other AI tools on your computer.
- **"Sensitive-looking values" are found by their shape**: emails, phone numbers, amounts, keys. Names, bank accounts and health details are marked in the bundled examples only. Zero does not mean safe.
- **"How much of each file left" compares line by line.** If the agent rewrote the contents before sending them, the real share may be higher.
- Tools that need the internet or a second agent (web search, web pages, sub-agents) are switched off.
- The last five runs are kept in memory and are gone when you stop the program. There is no login, so do not expose it to the internet.

## Development

```bash
docker run --rm -v "$PWD":/app -w /app python:3.12-slim sh -c "pip install -q -r requirements.txt -r requirements-dev.txt && pytest -q"
cd frontend && npm ci && npm run lint && npm run build
```

| Folder | Contents |
|---|---|
| `outbox/` | API for the page, gateway, request analysis |
| `runner/` | runs opencode in the `agent` container |
| `frontend/` | the page (React) |
| `samples/` | example files; add a folder with a `sample.json` and it appears on the page |

## License

[MIT](LICENSE). The Yamong name and logo are not covered. opencode is a separate project under its own license.

By [Yamong Security](https://yamong.io)
