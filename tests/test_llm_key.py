"""The model server's key (review T17.F10): LM Studio needs none, a gateway such as a LiteLLM proxy does."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import server
from copilot import config, decisions, llm


@pytest.fixture
def client():
    with TestClient(server.app) as c:
        yield c


def test_the_key_is_sent_with_model_calls_and_decision_gates(monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "sk-gateway")
    assert decisions.decider().api_key == "sk-gateway"

    async def key():
        return llm._client().api_key

    assert asyncio.run(key()) == "sk-gateway"


def test_readiness_asks_the_model_server_with_the_key(client, fake_lm, monkeypatch):
    sent = []
    real = httpx.AsyncClient.get

    async def get(self, url, **kwargs):
        sent.append((kwargs.get("headers") or {}).get("Authorization"))
        return await real(self, url, **kwargs)

    monkeypatch.setattr(config, "LLM_API_KEY", "sk-gateway")
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    body = client.get("/api/health").json()
    assert body["llm"]["reachable"] is True and sent == ["Bearer sk-gateway"]
    assert "sk-gateway" not in str(body)
