"""One client for every address that speaks OpenAI's chat API, with tokens and cost written down."""

from openai import OpenAI
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam
from pydantic import ValidationError

from studio.domain import ModelUsage
from studio.gateways.catalog import OpenAIScripting
from studio.gateways.errors import ModelError, ScriptRejected
from studio.gateways.openai_client import asking, expect
from studio.gateways.prompts import describe, repair_messages, script_messages
from studio.gateways.scripting import ScriptDraft, ScriptReply, ScriptRequest


class OpenAICompatibleScriptingGateway:
    def __init__(self, client: OpenAI, profile: OpenAIScripting) -> None:
        self._client = client
        self._profile = profile

    def write(self, request: ScriptRequest) -> ScriptReply:
        """A script, or `ModelError`. An invalid answer goes back once, with what is wrong with it."""
        messages = script_messages(request)
        usage = ModelUsage(model=self._profile.model, prompt_tokens=0, completion_tokens=0, estimated_cost_usd=0)
        problems = ""
        for _ in range(2):
            try:
                completion = self._ask(messages)
            except ModelError as error:
                error.usage = usage
                raise
            usage = self._add(usage, completion)
            answer = _text(completion)
            try:
                script = ScriptDraft.model_validate_json(answer).to_script(request)
            except ValidationError as error:
                problems = describe(error)
                messages = [*messages, *repair_messages(answer, problems)]
            else:
                return ScriptReply(script=script, usage=usage)
        raise ScriptRejected(f"{self._profile.id} did not write a valid script:\n{problems}", usage)

    def _ask(self, messages: list[ChatCompletionMessageParam]) -> ChatCompletion:
        with asking(self._profile.id):
            completion = self._client.chat.completions.create(
                model=self._profile.model, messages=messages, response_format={"type": "json_object"}
            )
        return expect(ChatCompletion, completion, self._profile.id)

    def _add(self, usage: ModelUsage, completion: ChatCompletion) -> ModelUsage:
        """Some servers count nothing; then nothing is added."""
        if completion.usage is None:
            return usage
        prompt = usage.prompt_tokens + (completion.usage.prompt_tokens or 0)
        written = usage.completion_tokens + (completion.usage.completion_tokens or 0)
        profile = self._profile
        cost = (prompt * profile.prompt_cost_per_1k_usd + written * profile.completion_cost_per_1k_usd) / 1000
        return ModelUsage(model=profile.model, prompt_tokens=prompt, completion_tokens=written, estimated_cost_usd=cost)


def _text(completion: ChatCompletion) -> str:
    """The library checks nothing it is sent, so any of these can be missing. Then the answer is an invalid script."""
    message = completion.choices[0].message if completion.choices else None
    return (message.content if message else None) or ""
