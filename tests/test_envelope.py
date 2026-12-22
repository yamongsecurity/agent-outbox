import json

from outbox.envelope import parse
from outbox.reply import ReplyReader

TASK = "메모를 정리해 줘."
TOOL = {"name": "read", "description": "Read a file", "input_schema": {"type": "object"}}
ANTHROPIC = {
    "system": [{"type": "text", "text": "be brief"}],
    "tools": [TOOL],
    "messages": [
        {"role": "user", "content": [{"type": "text", "text": TASK}]},
        {"role": "assistant", "content": [{"type": "text", "text": "ok"}, {"type": "tool_use", "id": "t1", "name": "read", "input": {"filePath": "a.md"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "secret"}, {"type": "text", "text": "reminder"}]},
    ],
}
CHAT = {
    "tools": [{"type": "function", "function": TOOL}],
    "messages": [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": TASK},
        {"role": "assistant", "content": "ok", "tool_calls": [{"id": "t1", "function": {"name": "read", "arguments": '{"filePath": "a.md"}'}}]},
        {"role": "tool", "tool_call_id": "t1", "content": "secret"},
    ],
}
RESPONSES = {
    "tools": [{"type": "function", **TOOL}],
    "input": [
        {"role": "developer", "content": "be brief"},
        {"role": "user", "content": [{"type": "input_text", "text": TASK}]},
        {"role": "assistant", "content": [{"type": "output_text", "text": "ok"}]},
        {"type": "function_call", "call_id": "t1", "name": "read", "arguments": '{"filePath": "a.md"}'},
        {"type": "function_call_output", "call_id": "t1", "output": "secret"},
    ],
}


def test_every_format_yields_the_same_parts():
    for provider, body in (("anthropic", ANTHROPIC), ("compatible", CHAT), ("openai", RESPONSES)):
        parts = parse(body, provider, TASK)
        by_kind = {k: [p for p in parts if p.kind == k] for k in ("task", "system", "tools", "result", "history")}
        assert [p.text for p in by_kind["task"]] == [TASK], provider
        assert [p.text for p in by_kind["system"]] == ["be brief"], provider
        assert by_kind["tools"][0].names == ["read"], provider
        [result] = by_kind["result"]
        assert (result.text, result.tool, result.input) == ("secret", "read", {"filePath": "a.md"}), provider
        assert len(by_kind["history"]) == 2, provider


def test_text_the_agent_program_adds_is_not_taken_for_the_users():
    assert [p.text for p in parse(ANTHROPIC, "anthropic", TASK) if p.kind == "context"] == ["reminder"]


def test_attachments_are_counted_in_full():
    image = {"type": "image", "source": {"type": "base64", "data": "A" * 5000}}
    [part] = parse({"messages": [{"role": "user", "content": [image]}]}, "anthropic", TASK)
    assert part.kind == "attachment" and len(part.text) > 5000


def frames(*events):
    return "".join(f"data: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events).encode()


def test_replies_survive_being_cut_anywhere():
    streams = {
        "anthropic": frames(
            {"type": "message_start", "message": {"usage": {"input_tokens": 5, "cache_read_input_tokens": 7, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "읽겠습니다"}},
            {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t1", "name": "read"}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"filePath":'}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '"a.md"}'}},
            {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 9}}),
        "compatible": frames(
            {"choices": [{"delta": {"content": "읽겠습니다"}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "t1", "function": {"name": "read", "arguments": '{"filePath":'}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"a.md"}'}}]}, "finish_reason": "tool_calls"}]},
            {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 9}}) + b"data: [DONE]\n\n",
        "openai": frames(
            {"type": "response.output_text.delta", "delta": "읽겠습니다"},
            {"type": "response.output_item.done", "output_index": 1, "item": {"type": "function_call", "call_id": "t1", "name": "read", "arguments": '{"filePath":"a.md"}'}},
            {"type": "response.completed", "response": {"status": "completed", "usage": {"input_tokens": 12, "output_tokens": 9}}}),
    }
    for provider, raw in streams.items():
        for size in (1, 7, len(raw)):
            reader = ReplyReader(provider)
            fresh = "".join(reader.feed(raw[i:i + size]) for i in range(0, len(raw), size))
            assert fresh == reader.text == "읽겠습니다", (provider, size)
            assert reader.calls == [{"id": "t1", "name": "read", "input": {"filePath": "a.md"}}], (provider, size)
            assert (reader.usage["input"], reader.usage["output"]) == (12, 9), (provider, size)
