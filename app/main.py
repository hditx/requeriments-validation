import json
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.models import (
    DomainProject,
    KernelSentence,
    LELBehavioralResponse,
    LELCategory,
    LELSymbol,
    RawRequirement,
    ReviewComment,
    SUSEvaluation,
    SessionLocal,
    User,
    UserRole,
    init_db,
)
from app.services.formal_rules import (
    StrictModeBlockedError,
    generate_formal_knowledge_base,
    generate_plantuml_diagram,
    verify_lel_guidelines,
)
from app.services.lel_builder import (
    LEL_GUIDING_QUESTIONS,
    analyze_notion_wsd,
    build_lel_from_validated_ks,
    find_similar_symbols_lsa,
    get_wordnet_notion,
)
from app.services.llm_extractor import (
    DEFAULT_MODEL,
    OLLAMA_URL,
    build_extraction_prompt,
    extract_and_validate_kernel_sentences,
)
from app.services.nlp_validator import (
    REWRITING_HINTS_BY_ERROR,
    get_nlp_capabilities,
    validate_kernel_sentence,
)
from app.services.sus_service import (
    SUS_EMPIRICAL_BENCHMARK,
    SUS_QUESTIONS,
    classify_sus_grade,
    compute_sus_score,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Sistema de Ingeniería de Requerimientos (Strict Pipeline)",
    description=(
        "Pipeline secuencial estricto: Conocimiento del Dominio -> "
        "Kernel Sentences (KS) -> Léxico Extendido del Lenguaje (LEL) -> "
        "Base de Conocimiento Formal (Reglas 1-4) + Validación Colaborativa & SUS."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# --- Helpers de serialización y permisos ---

def _hints_for_errors(errors: List[str]) -> List[str]:
    return [REWRITING_HINTS_BY_ERROR[e] for e in errors if e in REWRITING_HINTS_BY_ERROR]


def _serialize_ks(k: KernelSentence) -> Dict[str, Any]:
    errs = json.loads(k.nlp_errors) if k.nlp_errors else []
    return {
        "id": k.id,
        "requirement_id": k.requirement_id,
        "sentence_text": k.sentence_text,
        "is_valid_nlp": k.is_valid_nlp,
        "nlp_errors": errs,
        "rewriting_hints": _hints_for_errors(errs),
        "is_approved_analyst": k.is_approved_analyst,
        "review_status": k.review_status or ("approved" if k.is_approved_analyst else ("draft" if k.is_valid_nlp else "nlp_blocked")),
    }


def _serialize_lel_symbol(s: LELSymbol) -> Dict[str, Any]:
    wsd = analyze_notion_wsd(
        lemma=s.lemma_name,
        category=s.category,
        notion=s.notion,
        is_disambiguated=bool(s.is_disambiguated),
    )
    return {
        "id": s.id,
        "project_id": s.project_id,
        "lemma_name": s.lemma_name,
        "category": s.category.value,
        "notion": s.notion,
        "is_disambiguated": bool(s.is_disambiguated),
        "selected_sense": s.selected_sense,
        "review_status": s.review_status or "draft",
        "guiding_questions": LEL_GUIDING_QUESTIONS.get(s.category.value, {}),
        "wsd": wsd,
        "behavioral_responses": [
            br.kernel_sentence.sentence_text
            for br in s.behavioral_responses
            if br.kernel_sentence is not None
        ],
    }


def _require_admin_role(
    x_user_role: Optional[str] = Header(default=None),
    x_user_id: Optional[int] = Header(default=None),
    db: Session = Depends(get_db),
) -> None:
    """Verifica rol Administrador del Proyecto cuando se envía cabecera de identidad/rol."""
    if x_user_id is not None:
        user = db.query(User).filter(User.id == x_user_id).first()
        if user is None:
            raise HTTPException(status_code=404, detail="Usuario no encontrado.")
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=403,
                detail="Acción reservada al rol Administrador del Proyecto.",
            )
        return
    if x_user_role is not None and x_user_role.strip().lower() != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=403,
            detail="Acción reservada al rol Administrador del Proyecto.",
        )


def _resolve_project_strict_mode(
    db: Session,
    project_id: Optional[int],
    enforce_strict: Optional[bool],
) -> bool:
    """Resuelve si el Paso 3 debe bloquearse bajo strict_mode."""
    if enforce_strict is not None:
        return enforce_strict
    if project_id is not None:
        proj = db.query(DomainProject).filter(DomainProject.id == project_id).first()
        if proj is None:
            raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")
        return bool(proj.strict_mode)
    return False


# --- Esquemas Pydantic ---

class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    scope_description: Optional[str] = None
    out_of_scope: Optional[str] = None
    lsa_threshold: float = Field(default=0.75, ge=0.1, le=1.0)
    strict_mode: bool = Field(default=True)


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    scope_description: Optional[str] = None
    out_of_scope: Optional[str] = None
    lsa_threshold: Optional[float] = Field(default=None, ge=0.1, le=1.0)
    strict_mode: Optional[bool] = None


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    display_name: str = Field(..., min_length=2, max_length=120)
    role: UserRole = Field(default=UserRole.ANALYST)


class RequirementCreateRequest(BaseModel):
    project_id: Optional[int] = None
    source: str = Field(default="Entrevista / Documento")
    original_text: str = Field(..., min_length=1)
    model: str = Field(default=DEFAULT_MODEL)
    auto_approve_valid: bool = Field(default=False)


class ValidateKSRequest(BaseModel):
    sentence: str = Field(..., min_length=1)


class UpdateKSRequest(BaseModel):
    sentence_text: str = Field(..., min_length=1, max_length=500)


class ReviewCreateRequest(BaseModel):
    author_id: Optional[int] = None
    author_name: str = Field(default="Analista")
    decision: str = Field(default="comment")  # comment | request_changes | approve
    comment_text: str = Field(..., min_length=1)


class BuildLELRequest(BaseModel):
    requirement_id: Optional[int] = None
    project_id: Optional[int] = None
    require_analyst_approval: bool = True


class CreateLELSymbolRequest(BaseModel):
    project_id: Optional[int] = None
    lemma_name: str = Field(..., min_length=1, max_length=150)
    category: LELCategory
    notion: Optional[str] = None
    is_disambiguated: bool = False
    selected_sense: Optional[str] = None
    behavioral_responses: List[str] = Field(default_factory=list)


class UpdateLELSymbolRequest(BaseModel):
    category: Optional[LELCategory] = None
    notion: Optional[str] = None
    is_disambiguated: Optional[bool] = None
    selected_sense: Optional[str] = None
    review_status: Optional[str] = None


class AddLELResponseRequest(BaseModel):
    kernel_sentence_id: Optional[int] = None
    sentence_text: Optional[str] = None


class SUSCreateRequest(BaseModel):
    project_id: Optional[int] = None
    participant_name: str = Field(..., min_length=1, max_length=120)
    participant_role: str = Field(default="Analista / Experto del Dominio", max_length=80)
    responses: List[int] = Field(..., min_length=10, max_length=10)


class KernelSentenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    requirement_id: int
    sentence_text: str
    is_valid_nlp: bool
    nlp_errors: Optional[str] = None
    is_approved_analyst: bool


# --- Endpoints de Salud y Delimitaciones (Fase 0) ---

@app.get("/health")
def health_check() -> Dict[str, Any]:
    """Devuelve estado operativo de la API, capacidades NLP reales y delimitaciones del sistema."""
    return {
        "status": "ok",
        "nlp": get_nlp_capabilities(),
        "scope": {
            "language": "es",
            "architecture": "lightweight_spacy_nltk_plantuml",
            "llm_role": "optional_draft_assistant",
            "human_in_the_loop": True,
        },
    }


# --- Endpoints de Alcance del Proyecto y Roles (Fase 4 / Sec. 4.1) ---

@app.post("/projects", status_code=201)
def create_project(
    payload: ProjectCreateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_require_admin_role),
) -> Dict[str, Any]:
    proj = DomainProject(
        name=payload.name.strip(),
        scope_description=payload.scope_description,
        out_of_scope=payload.out_of_scope,
        lsa_threshold=payload.lsa_threshold,
        strict_mode=payload.strict_mode,
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return {
        "id": proj.id,
        "name": proj.name,
        "scope_description": proj.scope_description,
        "out_of_scope": proj.out_of_scope,
        "lsa_threshold": proj.lsa_threshold,
        "strict_mode": proj.strict_mode,
    }


@app.get("/projects")
def list_projects(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    projects = db.query(DomainProject).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "scope_description": p.scope_description,
            "out_of_scope": p.out_of_scope,
            "lsa_threshold": p.lsa_threshold,
            "strict_mode": p.strict_mode,
        }
        for p in projects
    ]


@app.patch("/projects/{project_id}")
def update_project(
    project_id: int,
    payload: ProjectUpdateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_require_admin_role),
) -> Dict[str, Any]:
    proj = db.query(DomainProject).filter(DomainProject.id == project_id).first()
    if proj is None:
        raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")
    if payload.name is not None:
        proj.name = payload.name.strip()
    if payload.scope_description is not None:
        proj.scope_description = payload.scope_description
    if payload.out_of_scope is not None:
        proj.out_of_scope = payload.out_of_scope
    if payload.lsa_threshold is not None:
        proj.lsa_threshold = payload.lsa_threshold
    if payload.strict_mode is not None:
        proj.strict_mode = payload.strict_mode
    db.commit()
    db.refresh(proj)
    return {
        "id": proj.id,
        "name": proj.name,
        "scope_description": proj.scope_description,
        "out_of_scope": proj.out_of_scope,
        "lsa_threshold": proj.lsa_threshold,
        "strict_mode": proj.strict_mode,
    }


@app.post("/users", status_code=201)
def create_user(payload: UserCreateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    existing = db.query(User).filter(User.username == payload.username.strip().lower()).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="El nombre de usuario ya existe.")
    user = User(
        username=payload.username.strip().lower(),
        display_name=payload.display_name.strip(),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role.value,
    }


@app.get("/users")
def list_users(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    users = db.query(User).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "display_name": u.display_name,
            "role": u.role.value,
        }
        for u in users
    ]


# --- Endpoints de Oraciones Nucleares y Filtro NLP (Paso 0 y Paso 1) ---

@app.post("/kernel-sentences/validate")
def api_validate_kernel_sentence(payload: ValidateKSRequest) -> Dict[str, Any]:
    """Valida sintácticamente una Kernel Sentence candidata mediante spaCy (Reglas NLP 1–5)."""
    return validate_kernel_sentence(payload.sentence)


@app.post("/requirements/prompt-preview")
def api_preview_extraction_prompt(payload: RequirementCreateRequest) -> Dict[str, Any]:
    """Devuelve el prompt exacto y el payload JSON que se envía a Ollama para extraer Kernel Sentences."""
    prompt = build_extraction_prompt(payload.original_text)
    return {
        "ollama_url": OLLAMA_URL,
        "model": payload.model,
        "prompt": prompt,
        "ollama_payload": {
            "model": payload.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        },
    }


@app.post("/requirements", status_code=201)
def create_requirement_and_extract_ks(
    payload: RequirementCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Paso 0 -> Paso 1: Registra el requerimiento en lenguaje natural, extrae Kernel Sentences
    candidatas (vía Ollama o extractor de respaldo) y las valida sintácticamente con spaCy.
    """
    allow_auto_approve = payload.auto_approve_valid
    if payload.project_id is not None:
        proj = db.query(DomainProject).filter(DomainProject.id == payload.project_id).first()
        if proj is None:
            raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")
        if proj.strict_mode:
            allow_auto_approve = False

    req = RawRequirement(
        project_id=payload.project_id,
        source=payload.source,
        original_text=payload.original_text,
    )
    db.add(req)
    db.flush()

    extracted = extract_and_validate_kernel_sentences(
        raw_text=payload.original_text,
        model=payload.model,
        use_fallback_on_error=True,
    )

    ks_records: List[KernelSentence] = []
    for item in extracted:
        is_valid = item["is_valid_nlp"]
        approved = is_valid and allow_auto_approve
        status_val = "approved" if approved else ("draft" if is_valid else "nlp_blocked")
        ks = KernelSentence(
            requirement_id=req.id,
            sentence_text=item["sentence_text"],
            is_valid_nlp=is_valid,
            nlp_errors=json.dumps(item["nlp_errors"]) if item["nlp_errors"] else None,
            is_approved_analyst=approved,
            review_status=status_val,
        )
        db.add(ks)
        ks_records.append(ks)

    db.commit()
    db.refresh(req)

    return {
        "id": req.id,
        "project_id": req.project_id,
        "source": req.source,
        "original_text": req.original_text,
        "llm_model": payload.model,
        "llm_prompt": build_extraction_prompt(payload.original_text),
        "kernel_sentences": [_serialize_ks(k) for k in ks_records],
    }


@app.get("/requirements")
def list_requirements(
    project_id: Optional[int] = None,
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    query = db.query(RawRequirement)
    if project_id is not None:
        query = query.filter(RawRequirement.project_id == project_id)
    reqs = query.all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "source": r.source,
            "original_text": r.original_text,
            "kernel_sentences": [_serialize_ks(k) for k in r.kernel_sentences],
        }
        for r in reqs
    ]


@app.patch("/kernel-sentences/{ks_id}")
def update_and_revalidate_kernel_sentence(
    ks_id: int,
    payload: UpdateKSRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Sección 1.3 (Reescritura Iterativa): Permite al analista corregir una Kernel Sentence
    rechazada o en borrador y re-ejecuta automáticamente el filtro sintáctico NLP.
    """
    ks = db.query(KernelSentence).filter(KernelSentence.id == ks_id).first()
    if ks is None:
        raise HTTPException(status_code=404, detail="Kernel Sentence no encontrada.")

    validation = validate_kernel_sentence(payload.sentence_text)
    ks.sentence_text = payload.sentence_text.strip()
    ks.is_valid_nlp = validation["is_valid"]
    ks.nlp_errors = json.dumps(validation["errors"]) if validation["errors"] else None
    ks.is_approved_analyst = False
    ks.review_status = "in_review" if validation["is_valid"] else "nlp_blocked"

    db.commit()
    db.refresh(ks)
    return _serialize_ks(ks)


@app.post("/kernel-sentences/{ks_id}/approve")
def approve_kernel_sentence(
    ks_id: int,
    x_user_id: Optional[int] = Header(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Permite al analista aprobar una Kernel Sentence previamente validada por NLP."""
    ks = db.query(KernelSentence).filter(KernelSentence.id == ks_id).first()
    if ks is None:
        raise HTTPException(status_code=404, detail="Kernel Sentence no encontrada.")
    if not ks.is_valid_nlp:
        raise HTTPException(
            status_code=400,
            detail="No se puede aprobar una Kernel Sentence que no ha superado la validación NLP.",
        )

    ks.is_approved_analyst = True
    ks.review_status = "approved"
    if x_user_id is not None:
        ks.approved_by_id = x_user_id
    db.commit()
    db.refresh(ks)
    return _serialize_ks(ks)


@app.post("/kernel-sentences/{ks_id}/reviews", status_code=201)
def add_kernel_sentence_review(
    ks_id: int,
    payload: ReviewCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Sección 4.1 (Peer Review): Registra comentario, solicitud de cambios o aprobación de par."""
    ks = db.query(KernelSentence).filter(KernelSentence.id == ks_id).first()
    if ks is None:
        raise HTTPException(status_code=404, detail="Kernel Sentence no encontrada.")

    decision = payload.decision.strip().lower()
    if decision not in ("comment", "request_changes", "approve"):
        raise HTTPException(
            status_code=400,
            detail="Decisión inválida. Use 'comment', 'request_changes' o 'approve'.",
        )
    if decision == "approve" and not ks.is_valid_nlp:
        raise HTTPException(
            status_code=400,
            detail="El filtro NLP bloquea la aprobación: corrige la oración antes de aprobar.",
        )

    author_name = payload.author_name.strip()
    if payload.author_id is not None:
        user = db.query(User).filter(User.id == payload.author_id).first()
        if user is not None:
            author_name = user.display_name

    review = ReviewComment(
        target_type="ks",
        target_id=ks.id,
        author_id=payload.author_id,
        author_name=author_name,
        decision=decision,
        comment_text=payload.comment_text.strip(),
    )
    db.add(review)

    if decision == "request_changes":
        ks.is_approved_analyst = False
        ks.review_status = "changes_requested"
    elif decision == "approve":
        ks.is_approved_analyst = True
        ks.review_status = "approved"
        ks.approved_by_id = payload.author_id

    db.commit()
    db.refresh(review)
    db.refresh(ks)
    return {
        "review": {
            "id": review.id,
            "target_type": review.target_type,
            "target_id": review.target_id,
            "author_name": review.author_name,
            "decision": review.decision,
            "comment_text": review.comment_text,
        },
        "kernel_sentence": _serialize_ks(ks),
    }


@app.get("/kernel-sentences/{ks_id}/reviews")
def list_kernel_sentence_reviews(
    ks_id: int,
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    reviews = (
        db.query(ReviewComment)
        .filter(ReviewComment.target_type == "ks", ReviewComment.target_id == ks_id)
        .order_by(ReviewComment.id.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "author_id": r.author_id,
            "author_name": r.author_name,
            "decision": r.decision,
            "comment_text": r.comment_text,
        }
        for r in reviews
    ]


# --- Endpoints del Léxico Extendido del Lenguaje — LEL (Paso 2) ---

@app.get("/lel/guiding-questions")
def api_get_lel_guiding_questions() -> Dict[str, Dict[str, str]]:
    """Devuelve las preguntas guía estandarizadas de la Tabla 2.2 por categoría del LEL."""
    return LEL_GUIDING_QUESTIONS


@app.post("/lel/build")
def api_build_lel(
    payload: BuildLELRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Paso 1 -> Paso 2: Construye los símbolos del LEL exclusivamente a partir de
    Kernel Sentences validadas y aprobadas, aislados por proyecto cuando se indica project_id.
    """
    if payload.project_id is not None:
        proj = db.query(DomainProject).filter(DomainProject.id == payload.project_id).first()
        if proj is None:
            raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")

    try:
        symbols = build_lel_from_validated_ks(
            db=db,
            requirement_id=payload.requirement_id,
            require_analyst_approval=payload.require_analyst_approval,
            project_id=payload.project_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "built_symbols_count": len(symbols),
        "project_id": payload.project_id,
        "symbols": [_serialize_lel_symbol(s) for s in symbols],
    }


@app.get("/lel")
def list_lel_symbols(
    project_id: Optional[int] = None,
    lsa_threshold: Optional[float] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    effective_threshold = lsa_threshold if lsa_threshold is not None else 0.75
    query = db.query(LELSymbol)
    if project_id is not None:
        proj = db.query(DomainProject).filter(DomainProject.id == project_id).first()
        if proj is None:
            raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")
        query = query.filter(LELSymbol.project_id == project_id)
        if lsa_threshold is None and proj.lsa_threshold is not None:
            effective_threshold = proj.lsa_threshold

    symbols = query.all()
    similar_pairs = find_similar_symbols_lsa(symbols, threshold=effective_threshold)
    lsa_mode = "lsi" if len(symbols) >= 5 else "bow_small_glossary"
    return {
        "project_id": project_id,
        "lsa_threshold": effective_threshold,
        "lsa_mode": lsa_mode,
        "lsa_low_sample_warning": 0 < len(symbols) < 5,
        "symbols": [_serialize_lel_symbol(s) for s in symbols],
        "lsa_similar_pairs": similar_pairs,
        "guiding_questions": LEL_GUIDING_QUESTIONS,
    }


@app.post("/lel/symbols", status_code=201)
def create_lel_symbol_manual(
    payload: CreateLELSymbolRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Sección 2.2: Crea manualmente un símbolo curado del LEL.
    Toda respuesta comportamental provista DEBE pasar validate_kernel_sentence (Guideline 1).
    """
    if payload.project_id is not None:
        proj = db.query(DomainProject).filter(DomainProject.id == payload.project_id).first()
        if proj is None:
            raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")

    lemma = payload.lemma_name.strip().lower()
    existing_query = db.query(LELSymbol).filter(LELSymbol.lemma_name == lemma)
    if payload.project_id is not None:
        existing_query = existing_query.filter(LELSymbol.project_id == payload.project_id)
    else:
        existing_query = existing_query.filter(LELSymbol.project_id.is_(None))
    existing = existing_query.first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"El símbolo '{lemma}' ya existe en el LEL.")

    # Validar todas las respuestas comportamentales contra el árbitro NLP (Guideline 1)
    validated_texts: List[str] = []
    for resp_text in payload.behavioral_responses:
        clean_text = resp_text.strip()
        if not clean_text:
            continue
        val = validate_kernel_sentence(clean_text)
        if not val["is_valid"]:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Violación de Guideline 1 en '{clean_text}': "
                    f"{', '.join(val['errors'])}"
                ),
            )
        validated_texts.append(clean_text)

    notion_val = payload.notion.strip() if payload.notion else get_wordnet_notion(lemma, payload.category)
    symbol = LELSymbol(
        project_id=payload.project_id,
        lemma_name=lemma,
        category=payload.category,
        notion=notion_val,
        is_disambiguated=payload.is_disambiguated or bool(payload.notion),
        selected_sense=payload.selected_sense,
        review_status="approved",
    )
    db.add(symbol)
    db.flush()

    if validated_texts:
        req_query = db.query(RawRequirement)
        if payload.project_id is not None:
            req_query = req_query.filter(RawRequirement.project_id == payload.project_id)
        else:
            req_query = req_query.filter(RawRequirement.project_id.is_(None))
        req = req_query.first()
        if req is None:
            req = RawRequirement(
                project_id=payload.project_id,
                source="Curación LEL Manual",
                original_text=" ".join(validated_texts),
            )
            db.add(req)
            db.flush()
        for sent in validated_texts:
            ks_query = (
                db.query(KernelSentence)
                .join(RawRequirement, KernelSentence.requirement_id == RawRequirement.id)
                .filter(KernelSentence.sentence_text == sent)
            )
            if payload.project_id is not None:
                ks_query = ks_query.filter(RawRequirement.project_id == payload.project_id)
            else:
                ks_query = ks_query.filter(RawRequirement.project_id.is_(None))
            ks = ks_query.first()
            if ks is None:
                ks = KernelSentence(
                    requirement_id=req.id,
                    sentence_text=sent,
                    is_valid_nlp=True,
                    is_approved_analyst=True,
                    review_status="approved",
                )
                db.add(ks)
                db.flush()
            db.add(LELBehavioralResponse(symbol_id=symbol.id, kernel_sentence_id=ks.id))

    db.commit()
    db.refresh(symbol)
    return _serialize_lel_symbol(symbol)


@app.patch("/lel/symbols/{symbol_id}")
def update_lel_symbol(
    symbol_id: int,
    payload: UpdateLELSymbolRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Permite editar la Noción, categoría y confirmar desambiguación WSD (Regla NLP 6) de un símbolo."""
    sym = db.query(LELSymbol).filter(LELSymbol.id == symbol_id).first()
    if sym is None:
        raise HTTPException(status_code=404, detail="Símbolo LEL no encontrado.")

    if payload.category is not None:
        sym.category = payload.category
    if payload.notion is not None:
        sym.notion = payload.notion.strip()
    if payload.is_disambiguated is not None:
        sym.is_disambiguated = payload.is_disambiguated
    if payload.selected_sense is not None:
        sym.selected_sense = payload.selected_sense
        sym.is_disambiguated = True
    if payload.review_status is not None:
        sym.review_status = payload.review_status

    db.commit()
    db.refresh(sym)
    return _serialize_lel_symbol(sym)


@app.post("/lel/symbols/{symbol_id}/responses", status_code=201)
def add_lel_behavioral_response(
    symbol_id: int,
    payload: AddLELResponseRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Vincula una Kernel Sentence validada como Respuesta Comportamental de un símbolo LEL (Guideline 1)."""
    sym = db.query(LELSymbol).filter(LELSymbol.id == symbol_id).first()
    if sym is None:
        raise HTTPException(status_code=404, detail="Símbolo LEL no encontrado.")

    if payload.kernel_sentence_id is not None:
        ks = db.query(KernelSentence).filter(KernelSentence.id == payload.kernel_sentence_id).first()
        if ks is None:
            raise HTTPException(status_code=404, detail="Kernel Sentence no encontrada.")
        if not ks.is_valid_nlp:
            raise HTTPException(
                status_code=400,
                detail="Violación de Guideline 1: La Kernel Sentence no superó la validación NLP.",
            )
    elif payload.sentence_text and payload.sentence_text.strip():
        clean_text = payload.sentence_text.strip()
        val = validate_kernel_sentence(clean_text)
        if not val["is_valid"]:
            raise HTTPException(
                status_code=400,
                detail=f"Violación de Guideline 1: {', '.join(val['errors'])}",
            )
        ks_query = (
            db.query(KernelSentence)
            .join(RawRequirement, KernelSentence.requirement_id == RawRequirement.id)
            .filter(KernelSentence.sentence_text == clean_text)
        )
        if sym.project_id is not None:
            ks_query = ks_query.filter(RawRequirement.project_id == sym.project_id)
        else:
            ks_query = ks_query.filter(RawRequirement.project_id.is_(None))
        ks = ks_query.first()
        if ks is None:
            req_query = db.query(RawRequirement)
            if sym.project_id is not None:
                req_query = req_query.filter(RawRequirement.project_id == sym.project_id)
            else:
                req_query = req_query.filter(RawRequirement.project_id.is_(None))
            req = req_query.first()
            if req is None:
                req = RawRequirement(
                    project_id=sym.project_id,
                    source="Curación LEL Manual",
                    original_text=clean_text,
                )
                db.add(req)
                db.flush()
            ks = KernelSentence(
                requirement_id=req.id,
                sentence_text=clean_text,
                is_valid_nlp=True,
                is_approved_analyst=True,
                review_status="approved",
            )
            db.add(ks)
            db.flush()
    else:
        raise HTTPException(
            status_code=400,
            detail="Debes proporcionar 'kernel_sentence_id' o 'sentence_text'.",
        )

    existing_link = (
        db.query(LELBehavioralResponse)
        .filter(
            LELBehavioralResponse.symbol_id == sym.id,
            LELBehavioralResponse.kernel_sentence_id == ks.id,
        )
        .first()
    )
    if existing_link is None:
        db.add(LELBehavioralResponse(symbol_id=sym.id, kernel_sentence_id=ks.id))
        db.commit()
    db.refresh(sym)
    return _serialize_lel_symbol(sym)


@app.post("/lel/symbols/{symbol_id}/reviews", status_code=201)
def add_lel_symbol_review(
    symbol_id: int,
    payload: ReviewCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Sección 4.1 (Peer Review en LEL): Registra comentario, solicitud de cambios o aprobación de par."""
    sym = db.query(LELSymbol).filter(LELSymbol.id == symbol_id).first()
    if sym is None:
        raise HTTPException(status_code=404, detail="Símbolo LEL no encontrado.")

    decision = payload.decision.strip().lower()
    if decision not in ("comment", "request_changes", "approve"):
        raise HTTPException(
            status_code=400,
            detail="Decisión inválida. Use 'comment', 'request_changes' o 'approve'.",
        )

    author_name = payload.author_name.strip()
    if payload.author_id is not None:
        user = db.query(User).filter(User.id == payload.author_id).first()
        if user is not None:
            author_name = user.display_name

    review = ReviewComment(
        target_type="lel",
        target_id=sym.id,
        author_id=payload.author_id,
        author_name=author_name,
        decision=decision,
        comment_text=payload.comment_text.strip(),
    )
    db.add(review)

    if decision == "request_changes":
        sym.review_status = "changes_requested"
    elif decision == "approve":
        sym.review_status = "approved"

    db.commit()
    db.refresh(review)
    db.refresh(sym)
    return {
        "review": {
            "id": review.id,
            "target_type": review.target_type,
            "target_id": review.target_id,
            "author_id": review.author_id,
            "author_name": review.author_name,
            "decision": review.decision,
            "comment_text": review.comment_text,
        },
        "symbol": _serialize_lel_symbol(sym),
    }


@app.get("/lel/symbols/{symbol_id}/reviews")
def list_lel_symbol_reviews(
    symbol_id: int,
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    reviews = (
        db.query(ReviewComment)
        .filter(ReviewComment.target_type == "lel", ReviewComment.target_id == symbol_id)
        .order_by(ReviewComment.id.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "author_id": r.author_id,
            "author_name": r.author_name,
            "decision": r.decision,
            "comment_text": r.comment_text,
        }
        for r in reviews
    ]


@app.delete("/lel/symbols/{symbol_id}")
def delete_lel_symbol(symbol_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    sym = db.query(LELSymbol).filter(LELSymbol.id == symbol_id).first()
    if sym is None:
        raise HTTPException(status_code=404, detail="Símbolo LEL no encontrado.")
    lemma = sym.lemma_name
    db.delete(sym)
    db.commit()
    return {"deleted": True, "id": symbol_id, "lemma_name": lemma}


# --- Endpoints de Base de Conocimiento Formal, Auditoría y PlantUML (Paso 3) ---

@app.get("/formal/knowledge-base")
def api_get_formal_knowledge_base(
    project_id: Optional[int] = None,
    enforce_strict: Optional[bool] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Paso 2 -> Paso 3: Genera la Base de Conocimiento Formal (Reglas 1-4: C, R, P y tuplas restringidas),
    auditoría de directrices del LEL (Guidelines 1-6 + WSD) y diagrama PlantUML.
    Bajo strict_mode bloquea con HTTP 409 si hay violaciones de Guidelines o polisemia WSD pendiente.
    """
    is_strict = _resolve_project_strict_mode(db, project_id, enforce_strict)
    try:
        return generate_formal_knowledge_base(
            db,
            project_id=project_id,
            enforce_strict=is_strict,
        )
    except StrictModeBlockedError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "guidelines_audit": exc.guidelines_audit,
                "wsd_warnings": exc.guidelines_audit.get("wsd_warnings", []),
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/formal/plantuml")
def api_get_plantuml(
    project_id: Optional[int] = None,
    enforce_strict: Optional[bool] = None,
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    is_strict = _resolve_project_strict_mode(db, project_id, enforce_strict)
    try:
        diagram = generate_plantuml_diagram(
            db,
            project_id=project_id,
            enforce_strict=is_strict,
        )
        return {"plantuml": diagram}
    except StrictModeBlockedError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "guidelines_audit": exc.guidelines_audit,
                "wsd_warnings": exc.guidelines_audit.get("wsd_warnings", []),
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/formal/audit")
def api_audit_lel(
    project_id: Optional[int] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if project_id is not None:
        proj = db.query(DomainProject).filter(DomainProject.id == project_id).first()
        if proj is None:
            raise HTTPException(status_code=404, detail="Proyecto de dominio no encontrado.")
    return verify_lel_guidelines(db, project_id=project_id)


# --- Endpoints de Evaluación de Usabilidad SUS (Sección 4.2) ---

@app.get("/sus/questions")
def api_get_sus_questions() -> Dict[str, Any]:
    """Devuelve los 10 ítems estandarizados SUS (Brooke, 1996) y el benchmark empírico."""
    return {
        "questions": SUS_QUESTIONS,
        "scale": {"min": 1, "max": 5, "min_label": "Totalmente en desacuerdo", "max_label": "Totalmente de acuerdo"},
        "empirical_benchmark": SUS_EMPIRICAL_BENCHMARK,
    }


@app.post("/sus", status_code=201)
def api_submit_sus_evaluation(
    payload: SUSCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        score = compute_sus_score(payload.responses)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    grade = classify_sus_grade(score)
    record = SUSEvaluation(
        project_id=payload.project_id,
        participant_name=payload.participant_name.strip(),
        participant_role=payload.participant_role.strip(),
        q1=payload.responses[0],
        q2=payload.responses[1],
        q3=payload.responses[2],
        q4=payload.responses[3],
        q5=payload.responses[4],
        q6=payload.responses[5],
        q7=payload.responses[6],
        q8=payload.responses[7],
        q9=payload.responses[8],
        q10=payload.responses[9],
        sus_score=score,
        usability_grade=grade,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "participant_name": record.participant_name,
        "participant_role": record.participant_role,
        "responses": payload.responses,
        "sus_score": record.sus_score,
        "usability_grade": record.usability_grade,
    }


@app.get("/sus/summary")
def api_get_sus_summary(
    project_id: Optional[int] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    query = db.query(SUSEvaluation)
    if project_id is not None:
        query = query.filter(SUSEvaluation.project_id == project_id)
    records = query.order_by(SUSEvaluation.id.asc()).all()
    count = len(records)
    mean_score = round(sum(r.sus_score for r in records) / count, 2) if count > 0 else None
    overall_grade = classify_sus_grade(mean_score) if mean_score is not None else None
    return {
        "project_id": project_id,
        "count": count,
        "mean_score": mean_score,
        "overall_grade": overall_grade,
        "empirical_benchmark": SUS_EMPIRICAL_BENCHMARK,
        "evaluations": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "participant_name": r.participant_name,
                "participant_role": r.participant_role,
                "sus_score": r.sus_score,
                "usability_grade": r.usability_grade,
            }
            for r in records
        ],
    }
