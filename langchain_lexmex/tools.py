"""
langchain_lexmex/tools.py — LEX-MEX v1.0
═══════════════════════════════════════════════════════════════════════
Tool de LangChain para consultar LEX-MEX (asesor jurídico de leyes
federales mexicanas) desde cualquier agente construido con LangChain.

Pensado para vivir como PR en langchain-community
(libs/community/langchain_community/tools/lexmex/) siguiendo la misma
convención que otras integraciones de terceros del repo: una clase
StructuredTool-compatible con args_schema de Pydantic, sync + async,
y sin dependencias fuera de lo que langchain-community ya trae
(requests para el modo sync, httpx opcional para el async).

Requiere una API key real de LEX-MEX (plan VIP o pay-as-you-go),
obtenida por un humano en https://lex-mex.xyz tras registrarse
(Google OAuth) — ver .well-known/ai-plugin.json para el detalle
completo del flujo. Esta tool NO emite ni gestiona la key, solo la usa.

Uso:
    from langchain_lexmex import LexMexTool

    tool = LexMexTool(api_key="lmx_live_...")
    tool.run("¿Qué dice el artículo 47 de la Ley Federal del Trabajo sobre despido justificado?")

    # o vía variable de entorno LEXMEX_API_KEY
    import os
    os.environ["LEXMEX_API_KEY"] = "lmx_live_..."
    tool = LexMexTool()
"""

from __future__ import annotations

import os
from typing import Optional, Type

import requests
from pydantic import BaseModel, Field

try:
    from langchain_core.tools import BaseTool
    from langchain_core.callbacks import (
        CallbackManagerForToolRun,
        AsyncCallbackManagerForToolRun,
    )
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "LexMexTool requiere langchain-core. Instala con: "
        "pip install langchain-core"
    ) from e


LEXMEX_API_BASE = "https://lex-mex.xyz"


class LexMexInput(BaseModel):
    pregunta: str = Field(
        ...,
        description=(
            "Consulta jurídica en español sobre derecho federal mexicano "
            "(316 leyes federales indexadas, sincronizadas con "
            "diputados.gob.mx). Ej: '¿Cuáles son las causales de despido "
            "justificado según la LFT?'"
        ),
        min_length=1,
        max_length=2000,
    )


class LexMexTool(BaseTool):
    """Consulta leyes federales mexicanas con respuestas citadas al DOF.

    Motor RAG+LLM real de lex-mex.xyz — no alucina artículos, cita la
    ley y el artículo exacto de donde saca cada respuesta. Requiere
    API key de plan VIP o de créditos pay-as-you-go.
    """

    name: str = "lexmex_consulta_legal"
    description: str = (
        "Útil para responder preguntas sobre leyes federales mexicanas "
        "(laboral, civil, fiscal, penal, mercantil, etc.). Devuelve la "
        "respuesta junto con las fuentes legales citadas (ley y "
        "artículo) y un nivel de confianza. Input: una pregunta legal "
        "en español, texto plano."
    )
    args_schema: Type[BaseModel] = LexMexInput

    api_key: Optional[str] = None
    api_base: str = LEXMEX_API_BASE
    timeout: int = 30

    def _resolved_key(self) -> str:
        key = self.api_key or os.getenv("LEXMEX_API_KEY")
        if not key:
            raise ValueError(
                "Falta la API key de LEX-MEX. Pásala como LexMexTool(api_key=...) "
                "o define la variable de entorno LEXMEX_API_KEY. Genera una en "
                "https://lex-mex.xyz tras registrarte (plan VIP o pay-as-you-go)."
            )
        return key

    def _run(
        self,
        pregunta: str,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        resp = requests.post(
            f"{self.api_base}/api/v1/consulta",
            json={"pregunta": pregunta},
            headers={"X-API-Key": self._resolved_key()},
            timeout=self.timeout,
        )
        return self._formatear(resp)

    async def _arun(
        self,
        pregunta: str,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        import httpx

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.api_base}/api/v1/consulta",
                json={"pregunta": pregunta},
                headers={"X-API-Key": self._resolved_key()},
            )
        return self._formatear(resp)

    def _formatear(self, resp: "requests.Response") -> str:
        if resp.status_code == 401:
            return "Error: API key de LEX-MEX inválida o revocada."
        if resp.status_code == 402:
            return "Error: sin saldo/plan suficiente en LEX-MEX para esta consulta."
        if resp.status_code == 429:
            return "Error: límite diario de consultas de LEX-MEX alcanzado."
        resp.raise_for_status()
        data = resp.json()

        fuentes = data.get("fuentes") or []
        fuentes_txt = "; ".join(
            f.get("cita", str(f)) if isinstance(f, dict) else str(f)
            for f in fuentes
        ) or "sin fuentes citadas"

        return (
            f"{data.get('respuesta', '')}\n\n"
            f"Fuentes: {fuentes_txt}\n"
            f"Confianza: {data.get('confianza', 'n/d')}"
        )
