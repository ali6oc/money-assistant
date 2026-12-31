"""Keeps track of what an AI was asked to do and what it cost."""

from anthropic import Anthropic

# Dollars per million tokens in and out, as of December 2026.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2, 10),
    "claude-opus-5-6": (4, 20),
}
FREE = (0, 0)  # NVIDIA's models, for testing only


class Recorder:
    """Stands in for the real client and remembers every reply."""

    def __init__(self, client: Anthropic):
        self.client = client
        self.messages = self  # so recorder.messages.create works like the real thing
        self.replies = []

    def create(self, **request):
        return self.keep(self.client.messages.create(**request))

    def parse(self, **request):
        return self.keep(self.client.messages.parse(**request))

    def keep(self, reply):
        self.replies.append(reply)
        return reply

    def cost(self, model: str) -> float:
        price_in, price_out = PRICES.get(model, FREE)
        used = [reply.usage for reply in self.replies]
        return sum(u.input_tokens * price_in + u.output_tokens * price_out for u in used) / 1e6
