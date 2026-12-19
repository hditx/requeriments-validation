import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Base, RawRequirement, KernelSentence, LELSymbol, LELCategory, LELBehavioralResponse

# Base de datos en memoria aislada para testing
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

# --- 1. PRUEBAS DE ESTRUCTURA Y FLUJO (Conocimiento -> KS -> LEL) ---

def test_end_to_end_banking_data_flow(db_session):
    """Verifica el flujo completo usando el caso de estudio bancario del documento."""
    # Paso 0: Conocimiento del dominio
    req = RawRequirement(
        source="Manual Bancario",
        original_text="El cliente abre una cuenta y retira dinero si tiene saldo positivo."
    )
    db_session.add(req)
    db_session.commit()

    # Paso 1: Kernel Sentences atomizadas y validadas
    ks1 = KernelSentence(
        requirement_id=req.id,
        sentence_text="El cliente abre una cuenta.",
        is_valid_nlp=True,
        is_approved_analyst=True
    )
    ks2 = KernelSentence(
        requirement_id=req.id,
        sentence_text="Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
        is_valid_nlp=True,
        is_approved_analyst=True
    )
    db_session.add_all([ks1, ks2])
    db_session.commit()

    # Paso 2: Creación de Símbolos LEL a partir de las KS aprobadas
    sym_cliente = LELSymbol(
        lemma_name="cliente",
        category=LELCategory.SUJETO,
        notion="Persona que ahorra dinero en el banco."
    )
    sym_retirar = LELSymbol(
        lemma_name="retirar",
        category=LELCategory.VERBO,
        notion="Acto de extraer dinero de una cuenta."
    )
    sym_estado = LELSymbol(
        lemma_name="saldo positivo",
        category=LELCategory.ESTADO,
        notion="Situación donde la cuenta tiene dinero."
    )
    db_session.add_all([sym_cliente, sym_retirar, sym_estado])
    db_session.commit()

    # Vinculación Guideline 1 (Respuesta Comportamental = KS validada)
    resp1 = LELBehavioralResponse(symbol_id=sym_cliente.id, kernel_sentence_id=ks1.id)
    resp2 = LELBehavioralResponse(symbol_id=sym_retirar.id, kernel_sentence_id=ks2.id)
    db_session.add_all([resp1, resp2])
    db_session.commit()

    assert len(sym_cliente.behavioral_responses) == 1
    assert sym_retirar.behavioral_responses[0].kernel_sentence.sentence_text == ks2.sentence_text

# --- 2. CASOS DE PRUEBA PARA EL VALIDADOR NLP (app/services/nlp_validator.py) ---

@pytest.mark.parametrize("sentence,expected_valid,expected_reason", [
    # Casos válidos (Ejemplos Agricultor y Banco)
    ("El agricultor riega los tomates.", True, None),
    ("El agricultor evalúa la temperatura.", True, None),
    ("El cliente abre una cuenta.", True, None),
    ("Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.", True, None),
    
    # Casos inválidos según reglas del documento
    ("El cliente deposita dinero y calcula intereses para la cuenta.", False, "multiple_verbs"),
    ("La cuenta es abierta.", False, "passive_voice"),
    ("El cliente podría retirar dinero.", False, "modal_verb"),
    ("Se riega los tomates.", False, "missing_explicit_subject"),
])
def test_nlp_validator_rules(sentence, expected_valid, expected_reason):
    """
    Prueba unitaria preparada para app/services/nlp_validator.py.
    Antigravity debe conectar aquí la función `validate_kernel_sentence(sentence)`.
    """
    from app.services.nlp_validator import validate_kernel_sentence
    result = validate_kernel_sentence(sentence)
    
    assert result["is_valid"] is expected_valid
    if not expected_valid:
        assert expected_reason in result["errors"]