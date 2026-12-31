"""Lets the assistant use the open models NVIDIA hosts, which are free to test with.

NVIDIA's API uses OpenAI's format and the rest of this project uses Anthropic's. This
stands in for Anthropic's client and translates both ways, so nothing else has to know
which company it's talking to.

The free access is for testing only. NVIDIA's terms rule out live products and anything
personal or financial about a real person, so only use it with the made-up customers.
"""

import json
import os
import time
from threading import Lock
from types import SimpleNamespace

from openai import APIStatusError, OpenAI
from openai.types.chat import ChatCompletion

from money_assistant.calculations import CannotAnswer

ADDRESS = "https://integrate.api.nvidia.com/v1"
SECONDS_APART = 1.6  # people report a limit of about 40 requests a minute


class Nvidia:
    def __init__(self, client: OpenAI, seconds_apart: float = SECONDS_APART):
        self.client = client
        self.messages = self  # so nvidia.messages.create works like the real thing
        self.seconds_apart = seconds_apart
        self.next_turn = 0.0
        self.lock = Lock()

    def create(self, *, model, max_tokens, system, messages, tools=(), output_config=None):
        # output_config is how hard Claude should think. Other models have their own settings
        # for that, and some refuse a request with a setting they don't know.
        self.wait_for_a_turn()
        translated = [part for message in messages for part in to_openai(message)]
        reply = self.client.chat.completions.with_raw_response.create(
            model=model,
            max_tokens=max_tokens,
            messages=[{"role": "system", "content": system}, *translated],
            stream=False,
            **({"tools": [describe_tool(tool) for tool in tools]} if tools else {}),
        )
        completion = reply.parse()
        if not completion.choices:
            busy = "NVIDIA took the question but didn't answer, so try again later."
            raise APIStatusError(busy, response=reply.http_response, body=None)
        return from_openai(completion)

    def parse(self, *, system, output_format, **request):
        """Not every model can be held to a format, so ask for JSON and check it ourselves."""
        schema = json.dumps(output_format.model_json_schema())
        system += f"\n\nReply with only a JSON object that fits this schema:\n{schema}"
        reply = self.create(system=system, **request)
        text = "".join(block.text for block in reply.content if block.type == "text")
        json_part = text[text.find("{") : text.rfind("}") + 1]
        reply.parsed_output = output_format.model_validate_json(json_part)
        return reply

    def wait_for_a_turn(self) -> None:
        with self.lock:
            time.sleep(max(0, self.next_turn - time.monotonic()))
            self.next_turn = time.monotonic() + self.seconds_apart


def connect() -> Nvidia:
    key = os.environ.get("NVIDIA_API_KEY")
    if not key:
        raise CannotAnswer("Set NVIDIA_API_KEY to use this model. The README says how.")
    return Nvidia(OpenAI(api_key=key, base_url=ADDRESS, timeout=120, max_retries=8))


def describe_tool(tool: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": tool["input_schema"],
        },
    }


def to_openai(message: dict) -> list[dict]:
    content = message["content"]
    if isinstance(content, str):
        return [message]
    if message["role"] == "user":
        return [
            {"role": "tool", "tool_call_id": result["tool_use_id"], "content": result["content"]}
            for result in content
        ]
    calls = [
        {
            "id": block.id,
            "type": "function",
            "function": {"name": block.name, "arguments": json.dumps(block.input)},
        }
        for block in content
        if block.type == "tool_use"
    ]
    text = "".join(block.text for block in content if block.type == "text")
    return [{"role": "assistant", "content": text, "tool_calls": calls}]


def from_openai(completion: ChatCompletion) -> SimpleNamespace:
    choice = completion.choices[0]
    calls = choice.message.tool_calls or []
    stop_reason = choice.finish_reason
    if stop_reason in ("stop", "tool_calls"):  # some models say "stop" for both
        stop_reason = "tool_use" if calls else "end_turn"
    used = completion.usage
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="text", text=choice.message.content or ""),
            *(
                SimpleNamespace(
                    type="tool_use",
                    id=call.id,
                    name=call.function.name,
                    input=read_arguments(call.function.arguments),
                )
                for call in calls
            ),
        ],
        usage=SimpleNamespace(
            input_tokens=used.prompt_tokens if used else 0,
            output_tokens=(used.completion_tokens or 0) if used else 0,
        ),
    )


def read_arguments(text: str) -> dict:
    """If it isn't a JSON object, leave it empty and the tool will say what's missing."""
    try:
        arguments = json.loads(text or "{}")
    except ValueError:
        arguments = None
    if not isinstance(arguments, dict):
        return {}
    # Some models write the word None when they mean to leave something empty.
    return {name: None if value in ("None", "null") else value for name, value in arguments.items()}
