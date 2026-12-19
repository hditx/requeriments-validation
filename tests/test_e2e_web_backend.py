import asyncio
import json
from typing import Any, Dict, List, Tuple
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app, get_db
from app.models import (
    Base,
    FormalKnowledgeSnapshot,
    FormalRuleRecord,
    KernelSentence,
    LELBehavioralResponse,
    LELSymbol,
    RawRequirement,
)

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def override_db():
    Base.metadata.create_all(bind=engine)

    def _get_test_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_test_db
    yield
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def asgi_web_request(
    method: str,
    path: str,
    body: Dict[str, Any] | None = None,
    origin: str = "http://localhost:5173",
) -> Tuple[int, Any, Dict[str, str]]:
    """
    Simula una petición HTTP real originada desde el Frontend Web (http://localhost:5173)
    o desde la ventana de Escritorio Tauri (tauri://localhost) contra el backend FastAPI.
    """
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers: List[Tuple[bytes, bytes]] = [
        (b"host", b"localhost:8000"),
        (b"origin", origin.encode("utf-8")),
    ]
    if method.upper() == "OPTIONS":
        headers.append((b"access-control-request-method", b"POST"))
        headers.append((b"access-control-request-headers", b"content-type"))
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(raw_body)).encode("utf-8")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 51730),
        "server": ("localhost", 8000),
    }

    response_status = 500
    response_headers: Dict[str, str] = {}
    response_chunks: list[bytes] = []
    request_sent = False

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal response_status
        if message["type"] == "http.response.start":
            response_status = message["status"]
            for k, v in message.get("headers", []):
                response_headers[k.decode("latin-1").lower()] = v.decode("latin-1")
        elif message["type"] == "http.response.body":
            response_chunks.append(message.get("body", b""))

    asyncio.run(app(scope, receive, send))
    full_body = b"".join(response_chunks).decode("utf-8")
    parsed_body = None
    if full_body:
        try:
            parsed_body = json.loads(full_body)
        except json.JSONDecodeError:
            parsed_body = full_body
    return response_status, parsed_body, response_headers


def test_e2e_cors_preflight_web_and_tauri_desktop():
    """Verifica que tanto el cliente Web (Vite :5173) como Tauri Desktop tengan acceso CORS permitido."""
    for origin in ("http://localhost:5173", "tauri://localhost"):
        status, _, headers = asgi_web_request("OPTIONS", "/requirements", origin=origin)
        assert status == 200
        assert headers.get("access-control-allow-origin") == origin


def test_e2e_prompt_preview_and_structure():
    """Verifica la generación exacta del prompt enviado a Ollama desde el flujo Web -> Backend."""
    text = "El cliente abre una cuenta. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente."
    status, data, _ = asgi_web_request(
        "POST",
        "/requirements/prompt-preview",
        {
            "source": "Manual Bancario v2.1",
            "original_text": text,
            "model": "llama3.1",
        },
    )
    assert status == 200
    assert data["model"] == "llama3.1"
    assert data["ollama_payload"]["format"] == "json"
    assert data["ollama_payload"]["stream"] is False
    assert "Reglas obligatorias para cada Kernel Sentence:" in data["prompt"]
    assert '"kernel_sentences"' in data["prompt"]
    assert text in data["prompt"]


def test_e2e_complete_web_to_backend_banking_and_agro_pipeline():
    """
    Simula extremo a extremo (E2E) la sesión completa del usuario en la interfaz Vue 3 + TS:
    Etapa 0 (Dominio) -> Etapa 1 (Validación NLP y Aprobación Analista) ->
    Etapa 2 (Construcción LEL y Similitud LSA) -> Etapa 3 (Base Formal, Auditoría Guidelines 1-4 y PlantUML).
    """
    # --- ETAPA 0: Usuario carga el Caso Bancario en Stage0DomainView.vue y envía POST /requirements ---
    banking_text = (
        "El cliente abre una cuenta. "
        "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente. "
        "La cuenta es abierta."
    )
    status, req_resp, headers = asgi_web_request(
        "POST",
        "/requirements",
        {
            "source": "Manual Bancario v2.1",
            "original_text": banking_text,
            "model": "llama3.1",
            "auto_approve_valid": False,
        },
    )
    assert status == 201
    assert headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "Eres un asistente experto en Ingeniería de Requerimientos." in req_resp["llm_prompt"]

    ks_list = req_resp["kernel_sentences"]
    assert len(ks_list) == 3

    # Verificar el semáforo NLP que renderiza Stage1KernelSentencesView.vue
    valid_ks = [k for k in ks_list if k["is_valid_nlp"]]
    invalid_ks = [k for k in ks_list if not k["is_valid_nlp"]]
    assert len(valid_ks) == 2
    assert len(invalid_ks) == 1
    assert invalid_ks[0]["sentence_text"] == "La cuenta es abierta."
    assert "passive_voice" in invalid_ks[0]["nlp_errors"]

    # --- ETAPA 1: Intentar aprobar la oración en voz pasiva debe ser rechazado con 400 ---
    status_bad, err_bad, _ = asgi_web_request(
        "POST", f"/kernel-sentences/{invalid_ks[0]['id']}/approve"
    )
    assert status_bad == 400
    assert "validación NLP" in err_bad["detail"]

    # Aprobar las 2 Kernel Sentences válidas como Analista
    for k in valid_ks:
        st_app, app_data, _ = asgi_web_request(
            "POST", f"/kernel-sentences/{k['id']}/approve"
        )
        assert st_app == 200
        assert app_data["is_approved_analyst"] is True

    # --- ETAPA 2: Construir y consultar el LEL (Stage2LELExplorerView.vue) ---
    st_build, build_data, _ = asgi_web_request(
        "POST",
        "/lel/build",
        {"requirement_id": req_resp["id"], "require_analyst_approval": True},
    )
    assert st_build == 200
    assert build_data["built_symbols_count"] >= 6

    st_lel, lel_data, _ = asgi_web_request("GET", "/lel")
    assert st_lel == 200
    categories_map = {s["lemma_name"]: s["category"] for s in lel_data["symbols"]}
    assert categories_map["cliente"] == "Sujeto"
    assert categories_map["banco"] == "Sujeto"
    assert categories_map["abrir"] == "Verbo"
    assert categories_map["proveer"] == "Verbo"
    assert categories_map["cuenta"] == "Objeto"
    assert categories_map["dinero"] == "Objeto"
    assert categories_map["saldo positivo"] == "Estado"

    # --- ETAPA 3: Generar Base de Conocimiento Formal, Auditoría y PlantUML (Stage3FormalKBView.vue) ---
    st_kb, kb_data, _ = asgi_web_request("GET", "/formal/knowledge-base")
    assert st_kb == 200
    assert kb_data["guidelines_audit"]["is_valid"] is True
    assert kb_data["guidelines_audit"]["violations"] == []
    assert kb_data["snapshot_id"] is not None

    formal_exprs = [r["formal_expression"] for r in kb_data["rules"]]
    assert "abrir(cliente, cuenta)" in formal_exprs
    assert "SI estado(saldo_positivo) ENTONCES proveer(banco, dinero)" in formal_exprs
    assert "@startuml" in kb_data["plantuml"]
    assert "cliente --> cuenta : abrir" in kb_data["plantuml"]

    # Verificar persistencia completa en las 6 tablas de la base de datos
    db = TestingSessionLocal()
    try:
        assert db.query(RawRequirement).count() == 1
        assert db.query(KernelSentence).count() == 3
        assert db.query(LELSymbol).count() == len(lel_data["symbols"])
        assert db.query(LELBehavioralResponse).count() >= 7
        assert db.query(FormalRuleRecord).count() == 2
        assert db.query(FormalKnowledgeSnapshot).count() == 1
    finally:
        db.close()
