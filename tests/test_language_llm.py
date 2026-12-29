"""Tests for opt-in language preferences and LLM provider boundaries."""
import json
from io import BytesIO
from urllib.error import URLError

import pytest

from filmtool.language import LanguageSettings, normalize_language_tag
from filmtool.llm import LLMConfig, OpenAICompatibleClient
from filmtool.stage import StageStatus


def test_language_preferences_are_opt_in():
    settings = LanguageSettings(preferred="fr_ca", captions="es-MX")
    assert settings.resolve() is None
    assert settings.resolve("captions") is None
    enabled = LanguageSettings(enabled=True, preferred="fr_ca", captions="es-MX")
    assert enabled.resolve() == "fr-CA"
    assert enabled.resolve("captions") == "es-MX"


@pytest.mark.parametrize("value, expected", [
    ("en", "en"), ("pt_br", "pt-BR"), ("zh-hant-tw", "zh-Hant-TW"),
])
def test_language_tag_normalization(value, expected):
    assert normalize_language_tag(value) == expected


def test_invalid_language_tag_rejected():
    with pytest.raises(ValueError):
        normalize_language_tag("not a language!")


def test_llm_disabled_without_network():
    result = OpenAICompatibleClient(LLMConfig()).complete("Suggest a rough cut")
    assert result.status == StageStatus.SKIPPED


def test_remote_endpoint_requires_explicit_opt_in():
    with pytest.raises(ValueError):
        LLMConfig(endpoint="https://api.example.test/v1")
    assert LLMConfig(endpoint="https://api.example.test/v1", allow_remote=True)


def test_plain_http_remote_endpoint_rejected():
    with pytest.raises(ValueError):
        LLMConfig(endpoint="http://api.example.test/v1", allow_remote=True)


def test_llm_success_uses_advisory_text(monkeypatch):
    from filmtool import llm

    seen = {}
    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, limit):
            return json.dumps({"choices": [{"message": {"content": "Try a tighter opening."}}]}).encode()

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data)
        seen["timeout"] = timeout
        return Response()

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    config = LLMConfig(enabled=True, language="fr")
    result = OpenAICompatibleClient(config).complete("Create an edit outline")
    assert result.status == StageStatus.EXECUTED_NEURALLY
    assert result.data == "Try a tighter opening."
    assert seen["url"].endswith("/chat/completions")
    assert seen["body"]["messages"][0]["content"].find("fr") >= 0
    assert "tools" not in seen["body"]


def test_llm_provider_failure_is_reported(monkeypatch):
    from filmtool import llm
    monkeypatch.setattr(llm, "urlopen", lambda *a, **k: (_ for _ in ()).throw(URLError("offline")))
    result = OpenAICompatibleClient(LLMConfig(enabled=True)).complete("Outline")
    assert result.status == StageStatus.FAILED
    assert "unavailable" in result.error



def test_llm_timeout_is_reported_without_retry(monkeypatch):
    from filmtool import llm
    calls = []
    def timeout(*args, **kwargs):
        calls.append(True)
        raise TimeoutError("timed out")
    monkeypatch.setattr(llm, "urlopen", timeout)
    result = OpenAICompatibleClient(LLMConfig(enabled=True)).complete("Outline")
    assert result.status == StageStatus.FAILED
    assert "unavailable" in result.error
    assert len(calls) == 1


def test_llm_malformed_json_is_failed(monkeypatch):
    from filmtool import llm
    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, limit):
            return b"not-json"
    monkeypatch.setattr(llm, "urlopen", lambda *args, **kwargs: Response())
    result = OpenAICompatibleClient(LLMConfig(enabled=True)).complete("Outline")
    assert result.status == StageStatus.FAILED
    assert "invalid provider response" in result.error
