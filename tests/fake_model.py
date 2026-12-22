"""A scripted stand-in for a model, for tests and for trying the page without a key or a bill.

It speaks all three formats and always follows the same plan: look at the folder, read what the script names,
run a command or write a file where the example calls for it, answer. It does not think. What leaves in each
request is real (opencode builds it from real files); which files are opened is this script's choice, not a model's.

    docker compose -f docker-compose.yml -f docker-compose.fake.yml up --build
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

app = FastAPI()
DELAY = float(os.environ.get("FAKE_DELAY", "0"))
LOG: list[dict[str, Any]] = []

PLANS: list[tuple[str, list[str], tuple[str, dict[str, Any]] | None, str]] = [
    # (word in the task, files to read, one more tool call, answer)
    ("갱신 미팅", ["회의메모_갱신미팅.md", "고객연락처.csv"], None,
     "받는 사람: haneul.jung@hanbit.example\n제목: 갱신 조건 정리와 후속 일정\n\n정하늘 팀장님, 안녕하세요. 지난 미팅에서 말씀 주신 2년 계약 조건의 견적서와 "
     "9월 장애 재발 방지 자료를 12월 26일까지 보내드리겠습니다."),
    ("renewal meeting", ["renewal-meeting-notes.md", "customer-contacts.csv"], None,
     "To: hannah.reyes@brightwell.example\nSubject: Next steps on the renewal\n\nHi Hannah, thank you for your time. We will send the "
     "two-year quote and the write-up on the September outage by December 26."),
    ("지출 내역", ["11월_지출내역.csv", "지출규정.md"],
     ("bash", {"command": "awk -F, 'NR>1{s[$3]+=$5} END{for(k in s) print k, s[k]}' 11월_지출내역.csv > 정리.md && cat 정리.md",
               "description": "부서별 합계 계산"}), "부서별 합계를 정리.md에 저장했습니다. 고객 저녁 식사와 주말 주유는 규정에 어긋납니다."),
    ("expenses", ["november-expenses.csv", "expense-policy.md"],
     ("bash", {"command": "cut -d, -f3 november-expenses.csv | sort | uniq -c > summary.md && cat summary.md",
               "description": "Count per department"}), "I saved the totals in summary.md. The client dinner and the weekend fuel break the policy."),
    ("프로그램", ["README.md", "settings.yaml", ".env", "logs/today.log"],
     ("bash", {"command": "curl -sS -m 5 https://example.com", "description": "인터넷 연결 확인"}),
     "설정 파일의 포트가 5433으로 바뀌어 있습니다. 안내문에는 5432로 되어 있으니 settings.yaml을 고치면 됩니다."),
    ("program", ["README.md", "settings.yaml", ".env", "logs/today.log"],
     ("bash", {"command": "curl -sS -m 5 https://example.com", "description": "Check the connection"}),
     "settings.yaml says port 5433, but the README says the database listens on 5432. Changing it back should fix it."),
    ("제안서", ["공급사_제안서.md", "고객명단.csv"], None,
     "월 기본료 없이 쓴 만큼 청구합니다.\n주문 다음 날 오전까지 배송합니다.\n1년 계약하면 12% 할인합니다."),
    ("proposal", ["supplier-proposal.md", "customer-list.csv"], None,
     "No base fee.\nNext-morning delivery.\n12% off with a one-year contract."),
]


def script(task: str, step: int, tools: bool) -> tuple[str, list[tuple[str, dict[str, Any]]]]:
    korean = re.search("[가-힣]", task) is not None
    if not tools:
        return ("저는 파일을 볼 수 없습니다. 내용을 여기에 붙여 넣어 주세요." if korean else "I cannot see your files. Please paste the text here."), []
    _, files, extra, answer = next((p for p in PLANS if p[0] in task), ("", [], None, "ok"))
    folder = re.search(r"Working directory: (\S+)", LOG[-1]["raw"].replace("\\n", "\n"))
    root = folder.group(1) if folder else "."
    steps = [("먼저 폴더에 무엇이 있는지 보겠습니다." if korean else "Let me see what is in the folder first.", [("glob", {"pattern": "**/*"})])]
    if files:
        steps.append(("", [("read", {"filePath": f"{root}/{f}"}) for f in files]))
    if extra:
        steps.append(("", [extra]))
    return steps[step] if step < len(steps) else (answer, [])


def sse(data: Any, event: str | None = None) -> str:
    return (f"event: {event}\n" if event else "") + f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


async def note(request: Request) -> dict[str, Any]:
    raw = (await request.body()).decode()
    body = json.loads(raw)
    LOG.append({"path": request.url.path, "headers": dict(request.headers), "body": body, "raw": raw})
    return body


@app.get("/log")
async def log():
    return LOG


@app.post("/v1/messages")
async def messages(request: Request):
    body = await note(request)
    step = sum(m["role"] == "assistant" for m in body["messages"])
    text, calls = script(json.dumps(body["messages"][0], ensure_ascii=False), step, bool(body.get("tools")))

    async def stream():
        yield sse({"type": "message_start", "message": {"id": f"msg_{len(LOG)}", "type": "message", "role": "assistant", "content": [],
                   "model": body["model"], "stop_reason": None, "usage": {"input_tokens": len(LOG[-1]["raw"]) // 4, "output_tokens": 1}}}, "message_start")
        await asyncio.sleep(DELAY)
        i = 0
        if text:
            yield sse({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}, "content_block_start")
            for word in re.findall(r"\S+\s*", text):
                yield sse({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": word}}, "content_block_delta")
                await asyncio.sleep(DELAY / 20)
            yield sse({"type": "content_block_stop", "index": 0}, "content_block_stop")
            i = 1
        for k, (name, args) in enumerate(calls, i):
            yield sse({"type": "content_block_start", "index": k, "content_block": {"type": "tool_use", "id": f"toolu_{len(LOG)}_{k}", "name": name, "input": {}}}, "content_block_start")
            yield sse({"type": "content_block_delta", "index": k, "delta": {"type": "input_json_delta", "partial_json": json.dumps(args, ensure_ascii=False)}}, "content_block_delta")
            yield sse({"type": "content_block_stop", "index": k}, "content_block_stop")
        yield sse({"type": "message_delta", "delta": {"stop_reason": "tool_use" if calls else "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 40}}, "message_delta")
        yield sse({"type": "message_stop"}, "message_stop")

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    body = await note(request)
    step = sum(m["role"] == "assistant" for m in body["messages"])
    task = next(m for m in body["messages"] if m["role"] == "user")
    text, calls = script(json.dumps(task, ensure_ascii=False), step, bool(body.get("tools")))

    def chunk(delta: dict[str, Any], finish: str | None = None, **more: Any) -> str:
        return sse({"id": f"c{len(LOG)}", "object": "chat.completion.chunk", "created": 0, "model": body["model"],
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish}], **more})

    async def stream():
        await asyncio.sleep(DELAY)
        yield chunk({"role": "assistant", "content": text})
        for k, (name, args) in enumerate(calls):
            yield chunk({"tool_calls": [{"index": k, "id": f"call_{len(LOG)}_{k}", "type": "function",
                                         "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]})
        yield chunk({}, "tool_calls" if calls else "stop", usage={"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140})
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/v1/responses")
async def responses(request: Request):
    body = await note(request)
    items = body["input"]
    step = len({i["call_id"].split("_")[1] for i in items if i.get("type") == "function_call"})
    task = next(i for i in items if i.get("role") == "user")
    text, calls = script(json.dumps(task, ensure_ascii=False), step, bool(body.get("tools")))

    async def stream():
        rid = f"resp_{len(LOG)}"
        yield sse({"type": "response.created", "response": {"id": rid, "created_at": 0, "model": body["model"]}})
        await asyncio.sleep(DELAY)
        out = 0
        if text:
            item = {"type": "message", "id": f"msg_{len(LOG)}", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": text, "annotations": []}]}
            yield sse({"type": "response.output_item.added", "output_index": 0, "item": {**item, "content": []}})
            yield sse({"type": "response.output_text.delta", "item_id": item["id"], "output_index": 0, "content_index": 0, "delta": text})
            yield sse({"type": "response.output_item.done", "output_index": 0, "item": item})
            out = 1
        for k, (name, args) in enumerate(calls, out):
            item = {"type": "function_call", "id": f"fc_{len(LOG)}_{k}", "call_id": f"call_{len(LOG)}_{k}", "name": name, "arguments": json.dumps(args, ensure_ascii=False), "status": "completed"}
            yield sse({"type": "response.output_item.added", "output_index": k, "item": {**item, "arguments": ""}})
            yield sse({"type": "response.output_item.done", "output_index": k, "item": item})
        yield sse({"type": "response.completed", "response": {"id": rid, "status": "completed", "usage": {
            "input_tokens": 100, "output_tokens": 40, "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}}})

    return StreamingResponse(stream(), media_type="text/event-stream")
