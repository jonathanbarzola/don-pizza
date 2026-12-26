import json

import httpx
import openai
import pytest

from app import azure


@pytest.mark.parametrize("mode", ["azure_cli", "api_key"])
def test_azure_responses_contract(monkeypatch, mode):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "test-deployment")
    monkeypatch.setenv("AZURE_OPENAI_AUTH", mode)
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "fake-api-key")
    monkeypatch.setattr(azure.shutil, "which", lambda _: "/example/az")
    monkeypatch.setattr(azure, "cli_token_provider", lambda: lambda: "fake-cli-token")
    sdk = openai.OpenAI

    def fake_transport(request):
        assert str(request.url) == "https://example.openai.azure.com/openai/v1/responses"
        token = "fake-cli-token" if mode == "azure_cli" else "fake-api-key"
        assert request.headers["authorization"] == "Bearer " + token
        payload = json.loads(request.content)
        assert payload["store"] is False
        assert payload["model"] == "test-deployment"
        assert payload["text"]["format"]["strict"]
        reply = dict.fromkeys(azure.Plan.model_fields)
        reply.update(intent="menu", changes=[], products=[])
        return httpx.Response(
            200,
            json={
                "id": "resp_demo",
                "status": "completed",
                "object": "response",
                "usage": {"input_tokens": 8, "output_tokens": 5, "total_tokens": 13},
                "output": [
                    {
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [{"type": "output_text", "text": json.dumps(reply)}],
                    }
                ],
            },
        )

    def client(**kwargs):
        return sdk(http_client=httpx.Client(transport=httpx.MockTransport(fake_transport)), **kwargs)

    monkeypatch.setattr(openai, "OpenAI", client)
    plan, tin, tout = azure.infer({"message": "Carta"})
    assert (plan.intent, tin, tout) == ("menu", 8, 5)
