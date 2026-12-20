from datetime import datetime, timezone
import enum
import os
from sqlalchemy import (
    Column, Integer, Float, String, Text, Boolean, DateTime, ForeignKey, Enum, UniqueConstraint, create_engine, inspect, text
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()


class LELCategory(str, enum.Enum):
    SUJETO = "Sujeto"
    OBJETO = "Objeto"
    VERBO = "Verbo"
    ESTADO = "Estado"


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    ANALYST = "analyst"


class DomainProject(Base):
    """Alcance del dominio y parámetros de validación configurados por el Administrador."""
    __tablename__ = "domain_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    scope_description = Column(Text, nullable=True)
    out_of_scope = Column(Text, nullable=True)
    lsa_threshold = Column(Float, default=0.75)
    strict_mode = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    requirements = relationship("RawRequirement", back_populates="project")
    lel_symbols = relationship("LELSymbol", back_populates="project")
    formal_snapshots = relationship("FormalKnowledgeSnapshot", back_populates="project")
    sus_evaluations = relationship("SUSEvaluation", back_populates="project")


class User(Base):
    """Participantes del marco de validación colaborativa (Administrador vs. Experto/Analista)."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    display_name = Column(String(120), nullable=False)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.ANALYST)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class RawRequirement(Base):
    """Paso 0: Conocimiento del dominio en lenguaje natural sin procesar."""
    __tablename__ = "raw_requirements"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("domain_projects.id"), nullable=True)
    source = Column(String(100), default="Entrevista / Documento")
    original_text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    project = relationship("DomainProject", back_populates="requirements")
    kernel_sentences = relationship("KernelSentence", back_populates="requirement", cascade="all, delete-orphan")


class KernelSentence(Base):
    """Paso 1: Oraciones nucleares atómicas extraídas y validadas sintácticamente."""
    __tablename__ = "kernel_sentences"

    id = Column(Integer, primary_key=True, index=True)
    requirement_id = Column(Integer, ForeignKey("raw_requirements.id"), nullable=False)
    sentence_text = Column(String(500), nullable=False)

    # Resultados del filtro automático NLP (spaCy)
    is_valid_nlp = Column(Boolean, default=False)
    nlp_errors = Column(Text, nullable=True)  # JSON string con motivos de rechazo

    # Validación colaborativa del analista y Peer Review
    is_approved_analyst = Column(Boolean, default=False)
    review_status = Column(String(30), default="draft")  # draft | nlp_blocked | in_review | changes_requested | approved
    author_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    requirement = relationship("RawRequirement", back_populates="kernel_sentences")
    behavioral_links = relationship("LELBehavioralResponse", back_populates="kernel_sentence", cascade="all, delete-orphan")
    formal_rules = relationship("FormalRuleRecord", back_populates="kernel_sentence", cascade="all, delete-orphan")


class LELSymbol(Base):
    """Paso 2: Símbolos del Léxico Extendido del Lenguaje derivados de KS aprobadas o curados."""
    __tablename__ = "lel_symbols"
    __table_args__ = (
        UniqueConstraint("project_id", "lemma_name", name="uq_lel_project_lemma"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("domain_projects.id"), nullable=True, index=True)
    lemma_name = Column(String(150), nullable=False, index=True)
    category = Column(Enum(LELCategory), nullable=False)
    notion = Column(Text, nullable=True)  # Denotación estática (qué es)
    is_disambiguated = Column(Boolean, default=False)  # Regla NLP 6 (WSD)
    selected_sense = Column(String(255), nullable=True)
    review_status = Column(String(30), default="draft")

    project = relationship("DomainProject", back_populates="lel_symbols")
    behavioral_responses = relationship("LELBehavioralResponse", back_populates="symbol", cascade="all, delete-orphan")


class LELBehavioralResponse(Base):
    """Guideline 1: Toda respuesta comportamental debe ser una Kernel Sentence validada."""
    __tablename__ = "lel_behavioral_responses"

    id = Column(Integer, primary_key=True, index=True)
    symbol_id = Column(Integer, ForeignKey("lel_symbols.id"), nullable=False)
    kernel_sentence_id = Column(Integer, ForeignKey("kernel_sentences.id"), nullable=False)

    symbol = relationship("LELSymbol", back_populates="behavioral_responses")
    kernel_sentence = relationship("KernelSentence", back_populates="behavioral_links")


class FormalRuleRecord(Base):
    """Paso 3: Reglas formales e inferencias derivadas del LEL y sus Kernel Sentences."""
    __tablename__ = "formal_rules"

    id = Column(Integer, primary_key=True, index=True)
    kernel_sentence_id = Column(Integer, ForeignKey("kernel_sentences.id"), nullable=False)
    rule_type = Column(String(50), nullable=False)  # declarative_assertion | conditional_rule | restricted_tuple
    condition_expr = Column(String(255), nullable=True)
    consequence_expr = Column(String(255), nullable=False)
    formal_expression = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    kernel_sentence = relationship("KernelSentence", back_populates="formal_rules")


class FormalKnowledgeSnapshot(Base):
    """Paso 3: Registro persistente de la Base de Conocimiento Formal (C, R, P, tuplas), auditoría y PlantUML."""
    __tablename__ = "formal_knowledge_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("domain_projects.id"), nullable=True, index=True)
    facts_json = Column(Text, nullable=False)
    formal_model_json = Column(Text, nullable=True)  # Conjuntos C, R, P y tuplas restringidas (Reglas 1-4)
    guidelines_valid = Column(Boolean, default=True)
    guidelines_audit_json = Column(Text, nullable=False)
    plantuml_code = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    project = relationship("DomainProject", back_populates="formal_snapshots")


class ReviewComment(Base):
    """Sección 4.1: Registro trazable de revisiones entre pares (Peer Review)."""
    __tablename__ = "review_comments"

    id = Column(Integer, primary_key=True, index=True)
    target_type = Column(String(20), nullable=False)  # ks | lel
    target_id = Column(Integer, nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    author_name = Column(String(120), default="Analista")
    decision = Column(String(30), nullable=False, default="comment")  # comment | request_changes | approve
    comment_text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class SUSEvaluation(Base):
    """Sección 4.2: Evaluación psicométrica de usabilidad System Usability Scale (SUS)."""
    __tablename__ = "sus_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("domain_projects.id"), nullable=True)
    participant_name = Column(String(120), nullable=False)
    participant_role = Column(String(80), default="Analista / Experto del Dominio")
    q1 = Column(Integer, nullable=False)
    q2 = Column(Integer, nullable=False)
    q3 = Column(Integer, nullable=False)
    q4 = Column(Integer, nullable=False)
    q5 = Column(Integer, nullable=False)
    q6 = Column(Integer, nullable=False)
    q7 = Column(Integer, nullable=False)
    q8 = Column(Integer, nullable=False)
    q9 = Column(Integer, nullable=False)
    q10 = Column(Integer, nullable=False)
    sus_score = Column(Float, nullable=False)
    usability_grade = Column(String(40), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    project = relationship("DomainProject", back_populates="sus_evaluations")


# Configuración híbrida: PostgreSQL en producción/Docker o SQLite por defecto en local
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./req_validation.db")
_engine_kwargs = (
    {"connect_args": {"check_same_thread": False}}
    if DATABASE_URL.startswith("sqlite")
    else {"pool_pre_ping": True}
)
engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _ensure_schema_columns():
    """
    Migración incremental segura e idempotente para bases de datos existentes
    (p. ej. volúmenes persistentes de PostgreSQL creados con versiones previas).
    """
    inspector = inspect(engine)
    expected_additions = {
        "raw_requirements": [
            ("project_id", "INTEGER"),
        ],
        "kernel_sentences": [
            ("review_status", "VARCHAR(30) DEFAULT 'draft'"),
            ("author_id", "INTEGER"),
            ("approved_by_id", "INTEGER"),
        ],
        "lel_symbols": [
            ("project_id", "INTEGER"),
            ("is_disambiguated", "BOOLEAN DEFAULT FALSE"),
            ("selected_sense", "VARCHAR(255)"),
            ("review_status", "VARCHAR(30) DEFAULT 'draft'"),
        ],
        "formal_knowledge_snapshots": [
            ("project_id", "INTEGER"),
            ("formal_model_json", "TEXT"),
        ],
    }

    with engine.begin() as conn:
        existing_tables = set(inspector.get_table_names())
        for table_name, cols in expected_additions.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_ddl in cols:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}"))

        # Migrar unicidad de lel_symbols en PostgreSQL si existía restricción legacy solo sobre lemma_name
        if engine.dialect.name == "postgresql" and "lel_symbols" in existing_tables:
            conn.execute(text("ALTER TABLE lel_symbols DROP CONSTRAINT IF EXISTS lel_symbols_lemma_name_key"))
            conn.execute(text("DROP INDEX IF EXISTS ix_lel_symbols_lemma_name"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_lel_symbols_lemma_name ON lel_symbols (lemma_name)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_lel_project_lemma ON lel_symbols (project_id, lemma_name)"))


def init_db():
    Base.metadata.create_all(bind=engine)
    _ensure_schema_columns()
