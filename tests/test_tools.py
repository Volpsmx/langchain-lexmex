import os

import pytest

from langchain_lexmex import LexMexTool


def test_requires_api_key(monkeypatch):
    monkeypatch.delenv("LEXMEX_API_KEY", raising=False)
    tool = LexMexTool()
    with pytest.raises(ValueError):
        tool._resolved_key()


def test_reads_key_from_env(monkeypatch):
    monkeypatch.setenv("LEXMEX_API_KEY", "lmx_live_test")
    tool = LexMexTool()
    assert tool._resolved_key() == "lmx_live_test"


def test_explicit_key_overrides_env(monkeypatch):
    monkeypatch.setenv("LEXMEX_API_KEY", "lmx_live_env")
    tool = LexMexTool(api_key="lmx_live_explicit")
    assert tool._resolved_key() == "lmx_live_explicit"


def test_happy_path(monkeypatch):
    tool = LexMexTool(api_key="lmx_live_test")

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {
                "respuesta": "El despido justificado requiere...",
                "fuentes": [{"cita": "LFT, art. 47"}],
                "confianza": "alta",
            }

    monkeypatch.setattr(
        "langchain_lexmex.tools.requests.post",
        lambda *a, **kw: FakeResponse(),
    )

    resultado = tool.invoke("¿Causales de despido justificado?")
    assert "despido justificado" in resultado
    assert "LFT, art. 47" in resultado
    assert "alta" in resultado


def test_unauthorized(monkeypatch):
    tool = LexMexTool(api_key="lmx_live_bad")

    class FakeResponse:
        status_code = 401

    monkeypatch.setattr(
        "langchain_lexmex.tools.requests.post",
        lambda *a, **kw: FakeResponse(),
    )

    resultado = tool.invoke("cualquier pregunta")
    assert "inválida" in resultado.lower()
