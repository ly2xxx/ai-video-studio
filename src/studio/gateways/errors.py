"""What can go wrong with a paid model. The messages are safe to show: they have neither the key nor the prompt."""

from studio.domain import ModelUsage


class ModelError(Exception):
    def __init__(self, message: str, usage: ModelUsage | None = None) -> None:
        super().__init__(message)
        self.usage = usage  # what was paid for before it failed


class ModelUnavailable(ModelError):
    """The model can't be reached, or is too busy. Asking again later may work."""


class ModelTooSlow(ModelError):
    """The answer took too long. The model may have written it, and billed it, so asking again may cost again."""


class ModelRefused(ModelError):
    """The model's address said no: a wrong key, an unknown model, a request it won't take."""


class ScriptRejected(ModelError):
    """The model answered twice, and neither answer was a valid script. Both were paid for."""
