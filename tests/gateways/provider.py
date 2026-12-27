"""A model's address that needs no network."""

import json
from typing import Any

import httpx2
from openai import OpenAI

KEY = "not-a-real-key"
type Answer = str | int | httpx2.Response | Exception


class Provider:
    """Answers each call with the next answer: what the model writes, or the status of an error."""

    def __init__(self, *answers: Answer, counts_tokens: bool = True) -> None:
        self.asked: list[httpx2.Request] = []
        self._answers = iter(answers)
        self._counts_tokens = counts_tokens

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append(request)
        answer = next(self._answers)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, httpx2.Response):
            return answer
        if isinstance(answer, int):
            return httpx2.Response(answer, json={"error": {"message": f"key {KEY} was refused"}})
        choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": answer}}
        body = {"id": "1", "object": "chat.completion", "created": 1, "model": "m", "choices": [choice]}
        if self._counts_tokens:
            body["usage"] = {"prompt_tokens": 1001, "completion_tokens": 203, "total_tokens": 1204}
        return httpx2.Response(200, json=body)

    def sent(self, call: int) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.asked[call].content)
        return body

    def client(self, base_url: str) -> OpenAI:
        http = httpx2.Client(transport=httpx2.MockTransport(self))
        return OpenAI(base_url=base_url, api_key=KEY, max_retries=0, http_client=http)
