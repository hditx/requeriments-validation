import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, KernelSentence, LELCategory, LELSymbol, RawRequirement
from app.services.lel_builder import (
    build_lel_from_validated_ks,
    compute_lsa_similarity,
    extract_lel_candidates_from_sentence,
    find_similar_symbols_lsa,
    get_wordnet_notion,
)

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


def test_extract_lel_candidates_from_simple_and_conditional_ks():
    cands_simple = extract_lel_candidates_from_sentence("El agricultor riega los tomates.")
    by_lemma = {c["lemma_name"]: c["category"] for c in cands_simple}
    assert by_lemma["agricultor"] == LELCategory.SUJETO
    assert by_lemma["regar"] == LELCategory.VERBO
    assert by_lemma["tomate"] == LELCategory.OBJETO

    cands_cond = extract_lel_candidates_from_sentence(
        "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente."
    )
    by_lemma_cond = {c["lemma_name"]: c["category"] for c in cands_cond}
    assert by_lemma_cond["banco"] == LELCategory.SUJETO
    assert by_lemma_cond["proveer"] == LELCategory.VERBO
    assert by_lemma_cond["dinero"] == LELCategory.OBJETO
    assert by_lemma_cond["cuenta"] == LELCategory.OBJETO
    assert by_lemma_cond["saldo positivo"] == LELCategory.ESTADO


def test_build_lel_enforces_strict_pipeline(db_session):
    req = RawRequirement(source="Test", original_text="La cuenta es abierta.")
    db_session.add(req)
    db_session.commit()

    invalid_ks = KernelSentence(
        requirement_id=req.id,
        sentence_text="La cuenta es abierta.",
        is_valid_nlp=False,
        is_approved_analyst=False,
    )
    db_session.add(invalid_ks)
    db_session.commit()

    # No debe permitir construir el LEL si no hay KS validadas
    with pytest.raises(ValueError, match="No existen Kernel Sentences validadas"):
        build_lel_from_validated_ks(db_session)

    # No debe permitir construir el LEL pasando explícitamente una KS inválida
    with pytest.raises(ValueError, match="Violación de Guideline 1"):
        build_lel_from_validated_ks(db_session, kernel_sentences=[invalid_ks])

    # Tampoco debe permitir pasar objetos que no sean KernelSentence (ej. RawRequirement directo)
    with pytest.raises(ValueError, match="Violación de pipeline estricto"):
        build_lel_from_validated_ks(db_session, kernel_sentences=[req])  # type: ignore


def test_build_lel_creates_symbols_and_behavioral_links(db_session):
    req = RawRequirement(
        source="Manual Agrícola y Bancario",
        original_text="El agricultor riega los tomates. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
    )
    db_session.add(req)
    db_session.commit()

    ks1 = KernelSentence(
        requirement_id=req.id,
        sentence_text="El agricultor riega los tomates.",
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

    symbols = build_lel_from_validated_ks(db_session, requirement_id=req.id)
    lemmas = {s.lemma_name: s for s in symbols}

    assert "agricultor" in lemmas
    assert "regar" in lemmas
    assert "tomate" in lemmas
    assert "saldo positivo" in lemmas
    assert lemmas["saldo positivo"].category == LELCategory.ESTADO

    # Guideline 1: Cada símbolo tiene su Respuesta Comportamental apuntando a una KS validada
    for sym in symbols:
        assert len(sym.behavioral_responses) >= 1
        assert all(br.kernel_sentence.is_valid_nlp for br in sym.behavioral_responses)


def test_wordnet_notion_and_lsa_similarity(db_session):
    notion = get_wordnet_notion("cliente", LELCategory.SUJETO)
    assert isinstance(notion, str) and len(notion) > 0

    docs = [
        "cliente cuenta ahorro dinero banco",
        "cliente cuenta bancaria ahorro dinero banco",
        "agricultor tomate riego temperatura cultivo",
    ]
    matrix = compute_lsa_similarity(docs, num_topics=2)
    assert len(matrix) == 3
    assert matrix[0][1] > matrix[0][2]

    s1 = LELSymbol(
        lemma_name="cliente",
        category=LELCategory.SUJETO,
        notion="Persona titular de cuenta bancaria que deposita dinero en el banco.",
    )
    s2 = LELSymbol(
        lemma_name="ahorrista",
        category=LELCategory.SUJETO,
        notion="Persona titular de cuenta bancaria que ahorra dinero en el banco.",
    )
    s3 = LELSymbol(
        lemma_name="tomate",
        category=LELCategory.OBJETO,
        notion="Planta agrícola cultivada en invernadero.",
    )
    db_session.add_all([s1, s2, s3])
    db_session.commit()

    similar = find_similar_symbols_lsa([s1, s2, s3], threshold=0.7)
    assert any(
        pair["symbol_a"] == "cliente" and pair["symbol_b"] == "ahorrista"
        for pair in similar
    )

