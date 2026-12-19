import asyncio
import json
from typing import Any, Dict, Tuple
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app, get_db
from app.models import Base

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


def asgi_request(
    method: str,
    path: str,
    body: Dict[str, Any] | None = None,
) -> Tuple[int, Any]:
    """Ejecuta una petición HTTP contra la aplicación FastAPI vía protocolo ASGI."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"host", b"testserver")]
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
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }

    response_status = 500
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
        elif message["type"] == "http.response.body":
            response_chunks.append(message.get("body", b""))

    asyncio.run(app(scope, receive, send))
    full_body = b"".join(response_chunks).decode("utf-8")
    return response_status, json.loads(full_body) if full_body else None


def test_health_and_validate_endpoint():
    status, data = asgi_request("GET", "/health")
    assert status == 200
    assert data["status"] == "ok"
    assert data["nlp"]["nlp_mode"] == "full"
    assert data["nlp"]["has_pos_and_dep"] is True
    assert data["nlp"]["wordnet_spa_available"] is True

    status, val = asgi_request(
        "POST",
        "/kernel-sentences/validate",
        {"sentence": "El agricultor riega los tomates."},
    )
    assert status == 200
    assert val["is_valid"] is True

    status, val_err = asgi_request(
        "POST",
        "/kernel-sentences/validate",
        {"sentence": "La cuenta es abierta."},
    )
    assert status == 200
    assert val_err["is_valid"] is False
    assert "passive_voice" in val_err["errors"]


def test_full_api_strict_pipeline_flow():
    # 1. Intentar construir LEL o KB antes de tener KS validadas debe fallar (400)
    status, _ = asgi_request("POST", "/lel/build", {"require_analyst_approval": True})
    assert status == 400

    status, _ = asgi_request("GET", "/formal/knowledge-base")
    assert status == 400

    # 2. Crear requerimiento (Paso 0 -> Paso 1)
    status, req_data = asgi_request(
        "POST",
        "/requirements",
        {
            "source": "Manual Agrícola",
            "original_text": "El agricultor riega los tomates. El agricultor evalúa la temperatura.",
            "auto_approve_valid": False,
        },
    )
    assert status == 201
    assert len(req_data["kernel_sentences"]) == 2
    assert all(k["is_valid_nlp"] is True for k in req_data["kernel_sentences"])
    assert all(k["is_approved_analyst"] is False for k in req_data["kernel_sentences"])

    # 3. Aprobar las KS como analista
    for ks in req_data["kernel_sentences"]:
        status, approved = asgi_request("POST", f"/kernel-sentences/{ks['id']}/approve")
        assert status == 200
        assert approved["is_approved_analyst"] is True

    # 4. Construir el LEL (Paso 1 -> Paso 2)
    status, lel_built = asgi_request(
        "POST",
        "/lel/build",
        {"requirement_id": req_data["id"], "require_analyst_approval": True},
    )
    assert status == 200
    assert lel_built["built_symbols_count"] >= 4

    status, lel_list = asgi_request("GET", "/lel")
    assert status == 200
    lemmas = {s["lemma_name"] for s in lel_list["symbols"]}
    assert {"agricultor", "regar", "tomate", "evaluar", "temperatura"}.issubset(lemmas)

    # 5. Generar Base de Conocimiento Formal y PlantUML (Paso 2 -> Paso 3)
    status, kb = asgi_request("GET", "/formal/knowledge-base")
    assert status == 200
    assert kb["guidelines_audit"]["is_valid"] is True
    assert "@startuml" in kb["plantuml"]
    assert any("regar(agricultor, tomate)" in r["formal_expression"] for r in kb["rules"])

    status, puml = asgi_request("GET", "/formal/plantuml")
    assert status == 200
    assert "@enduml" in puml["plantuml"]
