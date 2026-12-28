"""The client for every address that speaks OpenAI's API, and its errors in our words."""

from collections.abc import Iterator
from contextlib import contextmanager

import openai
from openai import OpenAI
from pydantic import HttpUrl, SecretStr

from studio.gateways.errors import ModelRefused, ModelTooSlow, ModelUnavailable

TIMEOUT_SECONDS = 120
NO_API = "does not answer as an OpenAI API does. Is its address right?"


def make_client(base_url: HttpUrl, api_key: SecretStr) -> OpenAI:
    """The client itself asks twice more after a timeout, a 429 or a 5xx."""
    return OpenAI(base_url=str(base_url), api_key=api_key.get_secret_value(), timeout=TIMEOUT_SECONDS, max_retries=2)


@contextmanager
def asking(name: str) -> Iterator[None]:
    """The library's own errors can quote the key or the prompt, so they are left out of ours."""
    try:
        yield
    except openai.APITimeoutError:
        raise ModelTooSlow(f"{name} did not answer within {TIMEOUT_SECONDS} seconds") from None
    except openai.APIConnectionError:
        raise ModelUnavailable(f"{name} can't be reached") from None
    except (openai.RateLimitError, openai.InternalServerError) as error:
        raise ModelUnavailable(f"{name} answered {error.status_code}") from None
    except openai.APIStatusError as error:
        raise ModelRefused(f"{name} answered {error.status_code}") from None
    except ValueError:  # an answer that the library can't read
        raise ModelRefused(f"{name} {NO_API}") from None


def expect[T](kind: type[T], answer: object, name: str) -> T:
    """An address that isn't an API answers 200 with a web page, and the library hands that on as a `str`."""
    if not isinstance(answer, kind):
        raise ModelRefused(f"{name} {NO_API}")
    return answer
