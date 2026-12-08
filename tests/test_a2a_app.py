import importlib
import sys

from starlette.testclient import TestClient


def card_url(monkeypatch, **env):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    sys.modules.pop("agent.a2a_app", None)
    module = importlib.import_module("agent.a2a_app")
    with TestClient(module.app) as client:
        card = client.get("/.well-known/agent-card.json").json()
    return card["supportedInterfaces"][0]["url"]


def test_https_announces_public_port(monkeypatch):
    url = card_url(monkeypatch, VITAE_A2A_HOST="vitae.run.app", VITAE_A2A_PROTOCOL="https", PORT="8080")
    assert url.startswith("https://vitae.run.app:443")


def test_http_announces_local_port(monkeypatch):
    url = card_url(monkeypatch, VITAE_A2A_HOST="localhost", VITAE_A2A_PROTOCOL="http", PORT="8000")
    assert url.startswith("http://localhost:8000")
