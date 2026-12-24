from unittest.mock import Mock

import httpx
import pytest

from nexus import answers
from nexus.documents import chunks, extract


def tokenizer(line, **kwargs):
    return {"offset_mapping": [(i, i+1) for i in range(len(line))]}


def test_page_boundaries_and_long_line():
    assert list(chunks([(1, "ab. cd."), (2, "123456789")], tokenizer, 6)) == [
        (1, "ab.\ncd."), (2, "123456"), (2, "789")]


def test_bom():
    assert list(extract(b"\xef\xbb\xbfhello", "md")) == [(None, "hello")]


@pytest.mark.parametrize("kind", ["exe", "doc"])
def test_reject_unknown(kind):
    with pytest.raises(ValueError):
        list(extract(b"hi", kind))


def test_provider_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setattr(httpx, "post", Mock(side_effect=httpx.TimeoutException("timeout")))
    assert answers.select("question", ["quote"]) == (0, "local-fallback")


def test_invalid_provider_index(monkeypatch):
    import numpy as np
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    response = Mock()
    response.json.return_value = {"choices": [{"message": {"content": "55"}}]}
    monkeypatch.setattr(httpx, "post", Mock(return_value=response))
    result = answers.answer("Who approves travel?", np.ones(1),
                            [{"content": "Alice approves travel."}], lambda _: np.ones((1, 1)))
    assert not result["supported"]
