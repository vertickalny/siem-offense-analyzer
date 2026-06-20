import json
import requests
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from google.genai.errors import APIError

from config import settings
from vector_store import ChromaVectorStore

app = FastAPI(
    title="SIEM Offense Analyzer",
    description="RAG-based triage service for SIEM offenses",
    version="1.0.0"
)

vector_store = ChromaVectorStore()


class EventDetail(BaseModel):
    qid: int
    low_level_category: str
    high_level_category: str
    sourceip: str
    sourceport: int
    destinationip: str
    destinationport: int
    username: str
    event_outcome: str
    PROTOCOLNAME: str
    count: int


class OffenseRequest(BaseModel):
    id: int
    magnitude: int
    description: str
    offenseSource: str
    formattedOffenseType: str
    offenseMapperType: str
    attacker: str
    attackerDescription: Optional[str] = None
    target: str
    targetDescription: Optional[str] = None
    targetNetwork: str
    domainName: str
    credibility: int
    severity: int
    relevance: int
    eventCount: int
    eventDescription: str
    categoryCount: int
    attackerCount: int
    targetCount: int
    startTime: str
    endTime: str
    formattedDuration: str
    closedWithCustomizedReason: bool
    archived: int
    top_events: List[EventDetail]


class AnalysisResponse(BaseModel):
    summary: str = Field(description="Краткое резюме инцидента на русском языке.")
    classification: str = Field(description="'TP' или 'FP'.")
    justification: str = Field(description="Обоснование классификации.")
    recommended_action: str = Field(description="Рекомендованное действие для аналитика SOC.")
    confidence_score: str = Field(description="Уровень уверенности: High, Medium или Low.")


SYSTEM_PROMPT = """Вы — аналитик Security Operations Center (SOC).
Проанализируйте входящий инцидент из SIEM, сопоставьте его с базой знаний и дайте структурированный отчет на русском языке.

Правила классификации:
1. Если есть хотя бы одно успешное событие аутентификации (outcome=success) от атакующего — это TP, требующий немедленной эскалации.
2. Источник с Tor exit node + успешный вход = критический инцидент, TP без исключений.
3. Хосты с именами, содержащими auth, dc, ldap, sso, prod, bastion, или сеть PROD_SERVERS — критические активы.

Верните JSON строго в следующем формате:
{
  "summary": "...",
  "classification": "TP или FP",
  "justification": "...",
  "recommended_action": "...",
  "confidence_score": "High / Medium / Low"
}"""


def format_offense(offense: OffenseRequest) -> str:
    events = ""
    for i, ev in enumerate(offense.top_events):
        events += (
            f"  [{i+1}] user='{ev.username}' category='{ev.low_level_category}' "
            f"outcome='{ev.event_outcome}' port={ev.destinationport} count={ev.count}\n"
        )

    return f"""Offense ID: {offense.id}
Rule: {offense.description}
Attacker: {offense.attacker} ({offense.attackerDescription or '-'})
Target: {offense.target} ({offense.targetDescription or '-'})
Network: {offense.targetNetwork}
Severity: {offense.severity}/10  Credibility: {offense.credibility}/10  Relevance: {offense.relevance}/10
Duration: {offense.formattedDuration}  Events: {offense.eventCount}

Top events:
{events}"""


def call_gemini(prompt: str) -> AnalysisResponse:
    if not settings.GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY not set.")
    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        resp = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=AnalysisResponse,
                temperature=0.1
            )
        )
        return AnalysisResponse(**json.loads(resp.text))
    except APIError as e:
        raise HTTPException(status_code=502, detail=f"Gemini error: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def call_ollama(prompt: str) -> AnalysisResponse:
    content_str = ""
    try:
        resp = requests.post(
            f"{settings.OLLAMA_BASE_URL}/api/chat",
            json={
                "model": settings.OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}
                ],
                "stream": False,
                "options": {"temperature": 0.1},
                "format": AnalysisResponse.model_json_schema()
            },
            timeout=60
        )
        resp.raise_for_status()
        content_str = resp.json()["message"]["content"]
        return AnalysisResponse(**json.loads(content_str))
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Ollama connection error: {e}")
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        raise HTTPException(status_code=500, detail=f"Bad response from Ollama: {e}. Got: {content_str}")


@app.on_event("startup")
def startup_event():
    try:
        vector_store.populate_from_directory(settings.KNOWLEDGE_BASE_DIR)
    except Exception as e:
        print(f"Warning: failed to index knowledge base: {e}")


@app.post("/analyze", response_model=AnalysisResponse)
def analyze_offense(offense: OffenseRequest):
    offense_text = format_offense(offense)

    # retrieve relevant context from the knowledge base
    query = f"{offense.description} {offense.attacker} {offense.target}"
    hits = vector_store.search(query, limit=4)
    kb_context = "\n\n".join(
        f"[KB doc {i+1}]\n{h['text']}" for i, h in enumerate(hits)
    )

    prompt = f"""Данные инцидента:
{offense_text}

Релевантные документы базы знаний:
{kb_context}

Проанализируй и дай структурированный ответ."""

    if settings.LLM_PROVIDER.lower() == "gemini":
        return call_gemini(prompt)
    elif settings.LLM_PROVIDER.lower() == "ollama":
        return call_ollama(prompt)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown LLM provider: {settings.LLM_PROVIDER}")
