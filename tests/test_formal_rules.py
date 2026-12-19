import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import (
    Base,
    FormalKnowledgeSnapshot,
    FormalRuleRecord,
    KernelSentence,
    LELBehavioralResponse,
    LELCategory,
    LELSymbol,
    RawRequirement,
)
from app.services.formal_rules import (
    generate_formal_knowledge_base,
    generate_plantuml_diagram,
    verify_lel_guidelines,
)
from app.services.lel_builder import build_lel_from_validated_ks

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_formal_kb_rejects_empty_lel(db_session):
    with pytest.raises(ValueError, match="Violación de pipeline estricto"):
        generate_formal_knowledge_base(db_session)

    with pytest.raises(ValueError, match="Violación de pipeline estricto"):
        generate_plantuml_diagram(db_session)


def test_verify_lel_guidelines_and_generate_formal_kb(db_session):
    req = RawRequirement(
        source="Manual Bancario",
        original_text="El cliente abre una cuenta. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
    )
    db_session.add(req)
    db_session.commit()

    ks1 = KernelSentence(
        requirement_id=req.id,
        sentence_text="El cliente abre una cuenta.",
        is_valid_nlp=True,
        is_approved_analyst=True,
    )
    ks2 = KernelSentence(
        requirement_id=req.id,
        sentence_text="Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
        is_valid_nlp=True,
        is_approved_analyst=True,
    )
    db_session.add_all([ks1, ks2])
    db_session.commit()

    build_lel_from_validated_ks(db_session, requirement_id=req.id)

    audit = verify_lel_guidelines(db_session)
    assert audit["is_valid"] is True
    assert audit["violations"] == []

    kb = generate_formal_knowledge_base(db_session)
    assert "sujeto(cliente)." in kb["facts"]
    assert "verbo(abrir)." in kb["facts"]
    assert "objeto(cuenta)." in kb["facts"]
    assert "estado(saldo_positivo)." in kb["facts"]

    expressions = [r["formal_expression"] for r in kb["rules"]]
    assert "abrir(cliente, cuenta)" in expressions
    assert "SI estado(saldo_positivo) ENTONCES proveer(banco, dinero)" in expressions

    plantuml = kb["plantuml"]
    assert plantuml.startswith("@startuml")
    assert plantuml.endswith("@enduml")
    assert "<<Sujeto>>" in plantuml
    assert "<<Estado>>" in plantuml
    assert "cliente --> cuenta : abrir" in plantuml

    # Verificar que las reglas formales y el snapshot quedaron persistidos en la base de datos
    assert kb["snapshot_id"] is not None
    assert db_session.query(FormalRuleRecord).count() == 2
    assert db_session.query(FormalKnowledgeSnapshot).count() == 1


def test_verify_lel_guidelines_detects_violations(db_session):
    req = RawRequirement(source="Test", original_text="Texto")
    db_session.add(req)
    db_session.commit()

    # KS inválida y condicional sin Estado en LEL
    ks_bad = KernelSentence(
        requirement_id=req.id,
        sentence_text="Si la cuenta tiene fondos entonces el banco transfiere dinero.",
        is_valid_nlp=False,
        is_approved_analyst=False,
    )
    sym = LELSymbol(
        lemma_name="banco",
        category=LELCategory.SUJETO,
        notion="Entidad financiera.",
    )
    db_session.add_all([ks_bad, sym])
    db_session.commit()

    link = LELBehavioralResponse(symbol_id=sym.id, kernel_sentence_id=ks_bad.id)
    db_session.add(link)
    db_session.commit()

    audit = verify_lel_guidelines(db_session)
    assert audit["is_valid"] is False
    guidelines_failed = {v["guideline"] for v in audit["violations"]}
    assert "Guideline 1" in guidelines_failed
    assert "Guideline 2" in guidelines_failed
    assert "Guideline 4" in guidelines_failed

