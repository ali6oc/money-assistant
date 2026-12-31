"""Pretend AIs for the tests. The companies' own libraries are real, only the far end is fake."""

import json

import httpx2
from anthropic import Anthropic
from openai import OpenAI

from money_assistant.nvidia import Nvidia


def fake_client(reply):
    """A client whose answers come from reply(request), so nothing is sent or charged."""

    def handle(http_request):
        stop_reason, content = reply(json.loads(http_request.content))
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-6",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100},
        }
        return httpx2.Response(200, json=message)

    transport = httpx2.MockTransport(handle)
    return Anthropic(api_key="test", http_client=httpx2.Client(transport=transport))


def fake_nvidia(reply):
    """The same, but in the format NVIDIA uses."""

    def handle(http_request):
        stop_reason, content = reply(json.loads(http_request.content))
        calls = [
            {
                "id": block["id"],
                "type": "function",
                "function": {"name": block["name"], "arguments": json.dumps(block["input"])},
            }
            for block in content
            if block["type"] == "tool_use"
        ]
        text = "".join(block["text"] for block in content if block["type"] == "text")
        return completion(text, calls, "length" if stop_reason == "max_tokens" else "stop")

    return nvidia_client(handle)


def completion(text, calls=(), finish_reason="stop"):
    message = {"role": "assistant", "content": text or None}
    message |= {"tool_calls": list(calls)} if calls else {}
    body = {
        "id": "chat_1",
        "object": "chat.completion",
        "created": 0,
        "model": "qwen/qwen4-35b-a3b",
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100},
    }
    return httpx2.Response(200, json=body)


def nvidia_client(handle, seconds_apart=0):
    http_client = httpx2.Client(transport=httpx2.MockTransport(handle))
    client = OpenAI(api_key="test", base_url="http://test", http_client=http_client, max_retries=0)
    return Nvidia(client, seconds_apart)


def says(text, stop_reason="end_turn"):
    return stop_reason, [{"type": "text", "text": text}]


def uses(tool, stop_reason="tool_use", **inputs):
    return stop_reason, [
        {"type": "thinking", "thinking": "", "signature": "signed"},
        {"type": "tool_use", "id": "call_1", "name": tool, "input": inputs},
    ]
