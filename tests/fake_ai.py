"""A pretend AI for the tests. Anthropic's own library is real, only the far end is fake."""

import json

import httpx2
from anthropic import Anthropic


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


def says(text, stop_reason="end_turn"):
    return stop_reason, [{"type": "text", "text": text}]


def uses(tool, stop_reason="tool_use", **inputs):
    return stop_reason, [
        {"type": "thinking", "thinking": "", "signature": "signed"},
        {"type": "tool_use", "id": "call_1", "name": tool, "input": inputs},
    ]
