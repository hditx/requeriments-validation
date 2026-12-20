import asyncio
import json
from typing import Any, Dict, List, Optional, Tuple
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app, get_db
from app.models import Base
from app.services.nlp_validator import validate_kernel_sentence
from app.services.sus_service import classify_sus_grade, compute_sus_score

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


def api_call(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    extra_headers: Optional[List[Tuple[bytes, bytes]]] = None,
) -> Tuple[int, Any]:
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"host", b"testserver")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(raw_body)).encode("utf-8")))
    if extra_headers:
        headers.extend(extra_headers)

    if "?" in path:
        clean_path, query_str = path.split("?", 1)
    else:
        clean_path, query_str = path, ""

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": clean_path,
        "raw_path": clean_path.encode("utf-8"),
        "query_string": query_str.encode("utf-8"),
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }

    response_status = 500
    response_chunks: list[bytes] = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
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


# --- FASE 1: Reglas lingüísticas completas (Sec. 1.2, 1.3, G5, G6, Reglas NLP 1–5) ---

@pytest.mark.parametrize("sentence,expected_valid,expected_error", [
    # Válidas: S+V+O, Guideline 5 (condición/prohibición categórica), Guideline 6 (coordinación S/O), Estado
    ("El cliente deposita dinero en la cuenta.", True, None),
    ("El cliente retira dinero de la cuenta.", True, None),
    ("El banco calcula interés para la cuenta.", True, None),
    ("El saldo es mayor o igual a cero.", True, None),
    ("El cliente deposita dinero y cheques.", True, None),
    ("El cliente y el banco firman el contrato.", True, None),
    ("Si el cliente no está autorizado entonces el sistema bloquea la operación.", True, None),
    ("El sistema no permite el retiro.", True, None),
    # Inválidas: pasiva refleja interna, modales deontológicos, coordinación 'o', negación vaga, no declarativa, sin verbo/objeto
    ("La cuenta se abre.", False, "passive_voice"),
    ("El cliente debe ser capaz de operar.", False, "modal_verb"),
    ("El cliente deposita dinero o solicita préstamo.", False, "multiple_verbs"),
    ("El cliente no autorizado no podrá operar.", False, "vague_negation"),
    ("El cliente no siempre deposita dinero.", False, "vague_negation"),
    ("¿El cliente abre una cuenta?", False, "non_declarative"),
    ("¡El cliente abre una cuenta!", False, "non_declarative"),
    ("El cliente bueno.", False, "missing_verb"),
    ("El cliente duerme.", False, "missing_object"),
    ("El cliente retira dinero cuando tiene fondos.", False, "non_canonical_conditional"),
])
def test_fase1_extended_nlp_validator_rules(sentence, expected_valid, expected_error):
    result = validate_kernel_sentence(sentence)
    assert result["is_valid"] is expected_valid, f"Sentence '{sentence}' -> {result['errors']}"
    if not expected_valid:
        assert expected_error in result["errors"]
        assert len(result["rewriting_hints"]) >= 1


def test_fase1_iterative_rewriting_of_blocked_ks():
    status, req = api_call(
        "POST",
        "/requirements",
        {
            "source": "Manual Bancario",
            "original_text": "La cuenta es abierta.",
            "auto_approve_valid": False,
        },
    )
    assert status == 201
    ks = req["kernel_sentences"][0]
    assert ks["is_valid_nlp"] is False
    assert "passive_voice" in ks["nlp_errors"]
    assert ks["review_status"] == "nlp_blocked"
    assert len(ks["rewriting_hints"]) >= 1

    # Reescribir recuperando el agente (Paso 2 de Sec. 1.3)
    status, updated = api_call(
        "PATCH",
        f"/kernel-sentences/{ks['id']}",
        {"sentence_text": "El cliente abre una cuenta."},
    )
    assert status == 200
    assert updated["is_valid_nlp"] is True
    assert updated["nlp_errors"] == []
    assert updated["review_status"] == "in_review"

    # Ahora sí se puede aprobar
    status, approved = api_call("POST", f"/kernel-sentences/{ks['id']}/approve")
    assert status == 200
    assert approved["is_approved_analyst"] is True
    assert approved["review_status"] == "approved"


# --- FASE 2: Curación LEL, Preguntas Guía (Tabla 2.2), WSD (Regla NLP 6) y Auditoría G1-G6 ---

def test_fase2_lel_curation_wsd_and_guiding_questions():
    status, questions = api_call("GET", "/lel/guiding-questions")
    assert status == 200
    assert set(questions.keys()) == {"Sujeto", "Objeto", "Verbo", "Estado"}
    assert "cuantitativamente" in questions["Estado"]["behavioral_responses"]

    # Violación de Guideline 1 al intentar crear símbolo con respuesta en voz pasiva
    status, err = api_call(
        "POST",
        "/lel/symbols",
        {
            "lemma_name": "cuenta",
            "category": "Objeto",
            "notion": "Instrumento usado por el cliente para ahorrar dinero.",
            "behavioral_responses": ["La cuenta es abierta."],
        },
    )
    assert status == 400
    assert "Guideline 1" in err["detail"]

    # Creación válida de símbolo polisémico ("banco") sin desambiguar -> alerta WSD
    status, sym = api_call(
        "POST",
        "/lel/symbols",
        {
            "lemma_name": "banco",
            "category": "Sujeto",
            "is_disambiguated": False,
        },
    )
    assert status == 201
    assert sym["wsd"]["is_polysemous"] is True
    assert sym["wsd"]["needs_disambiguation"] is True
    assert len(sym["wsd"]["candidate_senses"]) >= 2

    # Confirmar desambiguación WSD (Regla NLP 6)
    selected = sym["wsd"]["candidate_senses"][0]["synset"]
    status, updated = api_call(
        "PATCH",
        f"/lel/symbols/{sym['id']}",
        {
            "notion": "Institución financiera que administra cuentas y fondos.",
            "selected_sense": selected,
            "is_disambiguated": True,
        },
    )
    assert status == 200
    assert updated["is_disambiguated"] is True
    assert updated["wsd"]["needs_disambiguation"] is False


# --- FASE 3: Caso Práctico Bancario de la Sección 5.2 (Reglas Formales 1–4 + PlantUML) ---

def test_fase3_section_5_2_banking_case_study_formal_rules():
    """
    Reproduce exactamente la Tabla del Paso 1 y la Ejecución del Paso 2 de la Sección 5.2:
    - Sujeto: Cliente | El cliente abre una cuenta. / El cliente retira dinero de la cuenta.
    - Objeto: Cuenta  | El banco calcula interés para la cuenta.
    - Verbo:  Retirar | El banco reduce el saldo de la cuenta. / Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.
    - Estado: Saldo positivo | El saldo es mayor o igual a cero.
    Resultado formal esperado: <Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]
    """
    symbols_payload = [
        {
            "lemma_name": "cliente",
            "category": "Sujeto",
            "notion": "Persona que ahorra dinero en el banco.",
            "is_disambiguated": True,
            "behavioral_responses": [
                "El cliente abre una cuenta.",
                "El cliente retira dinero de la cuenta.",
            ],
        },
        {
            "lemma_name": "cuenta",
            "category": "Objeto",
            "notion": "Instrumento usado por el cliente para ahorrar dinero.",
            "is_disambiguated": True,
            "behavioral_responses": [
                "El banco calcula interés para la cuenta.",
            ],
        },
        {
            "lemma_name": "retirar",
            "category": "Verbo",
            "notion": "Acto de extraer dinero de una cuenta.",
            "is_disambiguated": True,
            "behavioral_responses": [
                "El banco reduce el saldo de la cuenta.",
                "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
            ],
        },
        {
            "lemma_name": "saldo positivo",
            "category": "Estado",
            "notion": "Situación donde la cuenta tiene dinero.",
            "is_disambiguated": True,
            "behavioral_responses": [
                "El saldo es mayor o igual a cero.",
            ],
        },
    ]

    for payload in symbols_payload:
        status, _ = api_call("POST", "/lel/symbols", payload)
        assert status == 201

    status, kb = api_call("GET", "/formal/knowledge-base")
    assert status == 200
    fm = kb["formal_model"]

    # Regla 1: C = S_LEL ∪ O_LEL = {cliente, cuenta}
    concept_lemmas = {c["lemma"] for c in fm["concepts"]}
    assert concept_lemmas == {"cliente", "cuenta"}

    # Regla 2: (Cliente) —Retirar→ (Cuenta)
    assert any(
        r["origin"] == "cliente" and r["relation"] == "retirar" and r["target"] == "cuenta"
        for r in fm["relations"]
    )

    # Regla 3: P_Saldo positivo vinculada a la verificación cuantitativa
    assert any(
        c["state"] == "saldo positivo" and "mayor o igual a cero" in c["verification"]
        for c in fm["conditions"]
    )

    # Regla 4: <Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]
    tuples_text = [t["formal_tuple"] for t in fm["restricted_tuples"]]
    assert "<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]" in tuples_text

    # PlantUML fiel: conceptos como nodos, verbos como aristas con guarda [saldo positivo]
    puml = kb["plantuml"]
    assert "<<Verbo>>" not in puml
    assert "cliente --> cuenta : retirar [saldo positivo]" in puml
    assert "saldo_positivo ..> cuenta : restricts retirar" in puml

    # Auditoría lista todas las 6 Guidelines
    assert len(kb["guidelines_audit"]["audited_guidelines"]) == 6


# --- FASE 4: Proyectos, Roles, Peer Review y Módulo SUS ---

def test_fase4_projects_roles_peer_review_and_sus():
    # Crear usuarios Admin y Analista
    status, admin = api_call(
        "POST",
        "/users",
        {"username": "admin_re", "display_name": "Admin Proyecto", "role": "admin"},
    )
    assert status == 201

    status, analyst = api_call(
        "POST",
        "/users",
        {"username": "expert_bank", "display_name": "Experto Bancario", "role": "analyst"},
    )
    assert status == 201

    # Analista no puede crear/modificar alcance del proyecto (403)
    status, _ = api_call(
        "POST",
        "/projects",
        {"name": "Banca Core", "scope_description": "Cuentas de ahorro", "strict_mode": True},
        extra_headers=[(b"x-user-id", str(analyst["id"]).encode())],
    )
    assert status == 403

    # Admin sí puede crear el proyecto
    status, proj = api_call(
        "POST",
        "/projects",
        {
            "name": "Banca Core",
            "scope_description": "Gestión de cuentas de ahorro y retiros.",
            "out_of_scope": "Inversiones bursátiles y diseño de microservicios.",
            "lsa_threshold": 0.8,
            "strict_mode": True,
        },
        extra_headers=[(b"x-user-id", str(admin["id"]).encode())],
    )
    assert status == 201

    # En proyecto con strict_mode=True, auto_approve_valid se deshabilita para exigir revisión humana
    status, req = api_call(
        "POST",
        "/requirements",
        {
            "project_id": proj["id"],
            "source": "Entrevista Gerente",
            "original_text": "El cliente abre una cuenta.",
            "auto_approve_valid": True,
        },
    )
    assert status == 201
    ks_id = req["kernel_sentences"][0]["id"]
    assert req["kernel_sentences"][0]["is_approved_analyst"] is False

    # Peer Review: solicitar cambios y luego aprobar
    status, rev1 = api_call(
        "POST",
        f"/kernel-sentences/{ks_id}/reviews",
        {
            "author_id": analyst["id"],
            "decision": "request_changes",
            "comment_text": "Verificar si corresponde especificar cuenta de ahorro.",
        },
    )
    assert status == 201
    assert rev1["kernel_sentence"]["review_status"] == "changes_requested"

    status, rev2 = api_call(
        "POST",
        f"/kernel-sentences/{ks_id}/reviews",
        {
            "author_id": admin["id"],
            "decision": "approve",
            "comment_text": "Consensuado con el experto del dominio.",
        },
    )
    assert status == 201
    assert rev2["kernel_sentence"]["is_approved_analyst"] is True
    assert rev2["kernel_sentence"]["review_status"] == "approved"

    status, rev_list = api_call("GET", f"/kernel-sentences/{ks_id}/reviews")
    assert status == 200
    assert len(rev_list) == 2

    # Módulo SUS (Sec. 4.2): fórmula Brooke (1996) + clasificación McLellan et al. (2012)
    assert compute_sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]) == 100.0
    assert classify_sus_grade(100.0) == "Excelente"
    assert compute_sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]) == 0.0
    assert classify_sus_grade(0.0) == "Deficiente"

    status, q_data = api_call("GET", "/sus/questions")
    assert status == 200
    assert len(q_data["questions"]) == 10
    assert q_data["empirical_benchmark"]["mean_score"] == 88.5

    # Registrar 2 evaluaciones que promedien 88.75 -> Excelente
    status, s1 = api_call(
        "POST",
        "/sus",
        {
            "project_id": proj["id"],
            "participant_name": "Participante 1",
            "responses": [5, 1, 5, 2, 4, 1, 5, 1, 4, 2],  # (4+4+4+3+3+4+4+4+3+3)*2.5 = 90.0
        },
    )
    assert status == 201
    assert s1["sus_score"] == 90.0
    assert s1["usability_grade"] == "Excelente"

    status, s2 = api_call(
        "POST",
        "/sus",
        {
            "project_id": proj["id"],
            "participant_name": "Participante 2",
            "responses": [5, 2, 4, 1, 5, 2, 4, 1, 5, 2],  # (4+3+3+4+4+3+3+4+4+3)*2.5 = 87.5
        },
    )
    assert status == 201
    assert s2["sus_score"] == 87.5

    status, summary = api_call("GET", "/sus/summary")
    assert status == 200
    assert summary["count"] == 2
    assert summary["mean_score"] == 88.75
    assert summary["overall_grade"] == "Excelente"


def test_e2e_edge_cases_shared_object_accented_singular_and_copular_state():
    """Verifica regresiones reales descubiertas en pruebas E2E:
    1. Propagación de objeto compartido ('El cliente deposita y retira fondos.').
    2. Preservación de sustantivos agudos terminados en -és ('interés', no 'interé').
    3. Oración copulativa de verificación de estado ('El saldo es mayor o igual a cero.')
       no contamina el LEL con verbo 'ser' ni objeto 'cero'.
    4. Términos polisémicos no inyectan definiciones en inglés fuera de dominio.
    """
    raw = (
        "El cliente deposita y retira fondos. "
        "El banco calcula interés para la cuenta. "
        "El saldo es mayor o igual a cero."
    )
    status, req = api_call(
        "POST",
        "/requirements",
        {"source": "E2E Regresión", "original_text": raw, "auto_approve_valid": True},
    )
    assert status == 201
    texts = [k["sentence_text"] for k in req["kernel_sentences"]]
    assert "El cliente deposita fondos." in texts
    assert "El cliente retira fondos." in texts
    assert all(k["is_valid_nlp"] for k in req["kernel_sentences"])

    status, _ = api_call(
        "POST",
        "/lel/build",
        {"requirement_id": req["id"], "require_analyst_approval": True},
    )
    assert status == 200

    status, lel = api_call("GET", "/lel")
    assert status == 200
    by_lemma = {s["lemma_name"]: s for s in lel["symbols"]}
    assert "interés" in by_lemma
    assert "interé" not in by_lemma
    assert "ser" not in by_lemma
    assert "cero" not in by_lemma
    assert "baseball" not in (by_lemma["cuenta"]["notion"] or "").lower()
    assert "Requiere desambiguación WSD" in (by_lemma["cuenta"]["notion"] or "")

    status, audit = api_call("GET", "/formal/audit")
    assert status == 200
    assert audit["is_valid"] is True
    assert audit["violations"] == []


def test_project_isolation_between_banking_and_agro_domains():
    """Tarea 1.1: Verifica aislamiento real por project_id en Requerimientos, LEL, Base Formal y SUS."""
    status, proj_bank = api_call(
        "POST",
        "/projects",
        {
            "name": "Dominio Bancario",
            "scope_description": "Operaciones de cuentas",
            "lsa_threshold": 0.8,
            "strict_mode": False,
        },
        extra_headers=[(b"x-user-role", b"admin")],
    )
    assert status == 201

    status, proj_agro = api_call(
        "POST",
        "/projects",
        {
            "name": "Dominio Agrícola",
            "scope_description": "Invernadero de tomates",
            "lsa_threshold": 0.7,
            "strict_mode": False,
        },
        extra_headers=[(b"x-user-role", b"admin")],
    )
    assert status == 201

    # Procesar proyecto 1 (Bancario)
    status, req_bank = api_call(
        "POST",
        "/requirements",
        {
            "project_id": proj_bank["id"],
            "source": "Manual Bancario",
            "original_text": "El cliente abre una cuenta.",
            "auto_approve_valid": True,
        },
    )
    assert status == 201
    status, _ = api_call(
        "POST",
        "/lel/build",
        {"project_id": proj_bank["id"], "require_analyst_approval": True},
    )
    assert status == 200

    # Procesar proyecto 2 (Agrícola)
    status, req_agro = api_call(
        "POST",
        "/requirements",
        {
            "project_id": proj_agro["id"],
            "source": "Manual Agrícola",
            "original_text": "El agricultor riega los tomates.",
            "auto_approve_valid": True,
        },
    )
    assert status == 201
    status, _ = api_call(
        "POST",
        "/lel/build",
        {"project_id": proj_agro["id"], "require_analyst_approval": True},
    )
    assert status == 200

    # Verificar aislamiento en /requirements, /lel y /formal/knowledge-base
    status, reqs_p1 = api_call("GET", f"/requirements?project_id={proj_bank['id']}")
    assert status == 200 and len(reqs_p1) == 1 and reqs_p1[0]["id"] == req_bank["id"]

    status, lel_p1 = api_call("GET", f"/lel?project_id={proj_bank['id']}")
    assert status == 200
    assert lel_p1["lsa_threshold"] == 0.8
    lemmas_p1 = {s["lemma_name"] for s in lel_p1["symbols"]}
    assert {"cliente", "abrir", "cuenta"}.issubset(lemmas_p1)
    assert "agricultor" not in lemmas_p1
    assert "tomate" not in lemmas_p1

    status, kb_p1 = api_call("GET", f"/formal/knowledge-base?project_id={proj_bank['id']}")
    assert status == 200
    assert kb_p1["project_id"] == proj_bank["id"]
    concepts_p1 = {c["lemma"] for c in kb_p1["formal_model"]["concepts"]}
    assert "cliente" in concepts_p1
    assert "agricultor" not in concepts_p1

    status, kb_p2 = api_call("GET", f"/formal/knowledge-base?project_id={proj_agro['id']}")
    assert status == 200
    concepts_p2 = {c["lemma"] for c in kb_p2["formal_model"]["concepts"]}
    assert "agricultor" in concepts_p2
    assert "cliente" not in concepts_p2

    # Verificar aislamiento en SUS summary
    api_call(
        "POST",
        "/sus",
        {"project_id": proj_bank["id"], "participant_name": "P1", "responses": [5, 1, 5, 1, 5, 1, 5, 1, 5, 1]},
    )
    api_call(
        "POST",
        "/sus",
        {"project_id": proj_agro["id"], "participant_name": "P2", "responses": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2]},
    )
    status, sus_p1 = api_call("GET", f"/sus/summary?project_id={proj_bank['id']}")
    assert status == 200
    assert sus_p1["count"] == 1
    assert sus_p1["mean_score"] == 100.0


def test_strict_mode_blocks_stage3_on_wsd_and_guideline_violations():
    """Tarea 1.2: strict_mode=True bloquea Paso 3 con HTTP 409 ante polisemia WSD o violación de Guideline."""
    status, proj = api_call(
        "POST",
        "/projects",
        {"name": "Proyecto Estricto Bancario", "strict_mode": True},
        extra_headers=[(b"x-user-role", b"admin")],
    )
    assert status == 201
    pid = proj["id"]

    status, req = api_call(
        "POST",
        "/requirements",
        {
            "project_id": pid,
            "source": "Manual Bancario",
            "original_text": "El banco abre una cuenta.",
            "auto_approve_valid": True,  # Debe ser ignorado por strict_mode=True
        },
    )
    assert status == 201
    ks_id = req["kernel_sentences"][0]["id"]
    assert req["kernel_sentences"][0]["is_approved_analyst"] is False

    # Aprobar KS manualmente y construir LEL
    status, _ = api_call("POST", f"/kernel-sentences/{ks_id}/approve")
    assert status == 200
    status, _ = api_call("POST", "/lel/build", {"project_id": pid, "require_analyst_approval": True})
    assert status == 200

    # 'banco' y 'cuenta' tienen polisemia en WordNet -> strict_mode debe bloquear con 409
    status, blocked = api_call("GET", f"/formal/knowledge-base?project_id={pid}")
    assert status == 409
    detail = blocked["detail"]
    assert "guidelines_audit" in detail
    assert len(detail["wsd_warnings"]) >= 1

    # Confirmar desambiguación WSD de todos los símbolos del proyecto
    status, lel = api_call("GET", f"/lel?project_id={pid}")
    assert status == 200
    for sym in lel["symbols"]:
        if sym["wsd"]["needs_disambiguation"]:
            st_upd, _ = api_call(
                "PATCH",
                f"/lel/symbols/{sym['id']}",
                {"is_disambiguated": True, "notion": f"Noción curada de {sym['lemma_name']}."},
            )
            assert st_upd == 200

    # Ahora Paso 3 debe pasar con 200 y crear snapshot
    status, kb = api_call("GET", f"/formal/knowledge-base?project_id={pid}")
    assert status == 200
    assert kb["snapshot_id"] is not None
    assert kb["guidelines_audit"]["is_valid"] is True
    assert kb["guidelines_audit"]["wsd_warnings"] == []


def test_lel_peer_review_selective_rule4_and_small_glossary_lsa():
    """Tareas 2.1 y 2.2: Peer Review en LEL, Regla 4 selectiva y calibración LSA en glosarios pequeños."""
    status, proj = api_call(
        "POST",
        "/projects",
        {"name": "Proyecto Regla4 y LEL Review", "strict_mode": False},
        extra_headers=[(b"x-user-role", b"admin")],
    )
    assert status == 201
    pid = proj["id"]

    # Crear glosario donde 'retirar' tiene dos relaciones distintas:
    # (cliente, retirar, cuenta) y (operador, retirar, equipo), pero la condición solo involucra cuenta/cliente
    symbols_payload = [
        {"project_id": pid, "lemma_name": "cliente", "category": "Sujeto", "notion": "Titular bancario.", "behavioral_responses": ["El cliente retira dinero de la cuenta."]},
        {"project_id": pid, "lemma_name": "operador", "category": "Sujeto", "notion": "Técnico de planta.", "behavioral_responses": ["El operador retira el equipo."]},
        {"project_id": pid, "lemma_name": "cuenta", "category": "Objeto", "notion": "Registro financiero."},
        {"project_id": pid, "lemma_name": "dinero", "category": "Objeto", "notion": "Efectivo."},
        {"project_id": pid, "lemma_name": "equipo", "category": "Objeto", "notion": "Herramienta técnica."},
        {"project_id": pid, "lemma_name": "banco", "category": "Sujeto", "notion": "Entidad financiera."},
        {"project_id": pid, "lemma_name": "proveer", "category": "Verbo", "notion": "Entregar fondos."},
        {
            "project_id": pid,
            "lemma_name": "retirar",
            "category": "Verbo",
            "notion": "Extraer elemento o fondos.",
            "behavioral_responses": [
                "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente."
            ],
        },
        {"project_id": pid, "lemma_name": "saldo positivo", "category": "Estado", "notion": "Saldo no negativo.", "behavioral_responses": ["El saldo es mayor o igual a cero."]},
    ]
    created_ids = {}
    for p in symbols_payload:
        st, sym = api_call("POST", "/lel/symbols", p)
        assert st == 201, f"Falló creación de {p['lemma_name']}: {sym}"
        created_ids[p["lemma_name"]] = sym["id"]

    # 1. Peer Review sobre símbolo LEL
    sym_id = created_ids["cliente"]
    st, rev1 = api_call(
        "POST",
        f"/lel/symbols/{sym_id}/reviews",
        {"author_name": "Revisor Par", "decision": "request_changes", "comment_text": "Precisar tipo de titular."},
    )
    assert st == 201
    assert rev1["symbol"]["review_status"] == "changes_requested"

    st, rev2 = api_call(
        "POST",
        f"/lel/symbols/{sym_id}/reviews",
        {"author_name": "Revisor Par", "decision": "approve", "comment_text": "Noción aprobada."},
    )
    assert st == 201
    assert rev2["symbol"]["review_status"] == "approved"

    st, rev_list = api_call("GET", f"/lel/symbols/{sym_id}/reviews")
    assert st == 200 and len(rev_list) == 2

    # 2. Regla 4 selectiva: restringe (cliente, retirar, cuenta) pero NO (operador, retirar, equipo)
    st, kb = api_call("GET", f"/formal/knowledge-base?project_id={pid}")
    assert st == 200
    tuples = [t["formal_tuple"] for t in kb["formal_model"]["restricted_tuples"]]
    assert "<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]" in tuples
    assert "<Operador, Retirar, Equipo> RESTRICTED BY [Saldo positivo]" not in tuples

    # 3. Glosario pequeño (< 5 símbolos) no produce falsos positivos de similitud entre términos inconexos
    st, proj_small = api_call(
        "POST",
        "/projects",
        {"name": "Glosario Pequeño", "strict_mode": False},
        extra_headers=[(b"x-user-role", b"admin")],
    )
    assert st == 201
    api_call("POST", "/lel/symbols", {"project_id": proj_small["id"], "lemma_name": "satélite", "category": "Objeto", "notion": "Vehículo orbital espacial."})
    api_call("POST", "/lel/symbols", {"project_id": proj_small["id"], "lemma_name": "manzana", "category": "Objeto", "notion": "Fruta comestible del manzano."})
    st, lel_small = api_call("GET", f"/lel?project_id={proj_small['id']}")
    assert st == 200
    assert lel_small["lsa_mode"] == "bow_small_glossary"
    assert lel_small["lsa_low_sample_warning"] is True
    assert lel_small["lsa_similar_pairs"] == []
