"""Exercise the Astra API contract without provider traffic or database writes."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException


@pytest.mark.parametrize("status", ["completed", "incomplete"])
def test_astra_request(monkeypatch, status):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    import ai

    session = MagicMock()
    session.query().filter().count.return_value = 0
    config = SimpleNamespace(provider="OpenAI", model="gpt-6.3-astra",
                             secret="", limit=1, month="")
    monkeypatch.setattr(ai, "local_provider_key", lambda provider: "test-only")
    post = MagicMock(return_value=httpx.Response(
        200, request=httpx.Request("POST", "https://api.openai.com/v1/responses"),
        json={"status": status, "output": [
            {"type": "reasoning"},
            {"type": "message", "content": [{"type": "output_text", "text": "OK"}]},
        ]},
    ))
    monkeypatch.setattr(ai.httpx, "post", post)
    args = (session, config, SimpleNamespace(id=1), None, "Test", "Reply with OK")
    if status == "completed":
        assert ai.generate(*args) == "OK"
    else:
        with pytest.raises(HTTPException) as error:
            ai.generate(*args)
        assert error.value.status_code == 502
    assert post.call_args.args == ("https://api.openai.com/v1/responses",)
    payload = post.call_args.kwargs["json"]
    assert payload["reasoning"] == {"effort": "medium"}
    assert payload["model"] == config.model
    assert payload["store"] is False
