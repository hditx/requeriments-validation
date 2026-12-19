import re
from typing import Any, Dict, List, Optional
import spacy
from spacy.language import Language

_NLP_MODEL: Optional[Language] = None
_NLP_MODEL_NAME: str = "blank:es"

MODAL_SURFACE_FORMS = {
    "podría", "podrían", "podria", "podrian",
    "debería", "deberían", "deberia", "deberian",
    "puede", "pueden", "pueda", "puedan", "podrá", "podrán", "podra", "podran",
    "debe", "deben", "deba", "deban", "deberá", "deberán", "debera", "deberan",
    "parece", "parecen", "pareciera", "parecería", "pareceria",
    "tendría", "tendrían", "tendria", "tendrian",
}
MODAL_LEMMAS = {"poder", "deber", "parecer"}

SER_FORMS = {
    "es", "son", "fue", "fueron", "era", "eran", "será", "serán", "sea", "sean", "sido"
}

KNOWN_FINITE_VERBS = {
    "abre", "abren", "abrió", "riega", "riegan", "regó",
    "evalúa", "evalua", "evalúan", "provee", "proveen",
    "retira", "retiran", "deposita", "depositan",
    "calcula", "calculan", "tiene", "tienen",
    "cosecha", "registra", "solicita", "aprueba",
    "transfiere", "cierra", "consulta", "verifica",
    "envía", "recibe", "procesa", "está", "están",
    "bloquea", "permite", "reduce", "firma", "firman",
}

VAGUE_NEGATION_HEDGES = {
    "siempre", "generalmente", "normalmente", "necesariamente",
    "suele", "suelen", "solía", "solian", "casi", "habitualmente",
    "frecuentemente", "usualmente",
}

NON_CANONICAL_CONDITIONALS = re.compile(
    r"\b(?:cuando|siempre\s+que|en\s+caso\s+de\s+que|mientras\s+que|salvo\s+que)\b",
    re.IGNORECASE,
)

PARTICIPLE_PATTERN = re.compile(
    r"^(?:.+ad[oa]s?|.+id[oa]s?|abiert[oa]s?|escrit[oa]s?|hech[oa]s?|dich[oa]s?|"
    r"vist[oa]s?|puest[oa]s?|vuelt[oa]s?|resuelt[oa]s?|cubiert[oa]s?|"
    r"impres[oa]s?|rot[oa]s?|muert[oa]s?|absuelt[oa]s?|descrit[oa]s?)$",
    re.IGNORECASE,
)

DETERMINERS_AND_PRONOUNS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas",
    "este", "esta", "estos", "estas", "ese", "esa", "esos", "esas",
    "aquel", "aquella", "aquellos", "aquellas", "mi", "tu", "su",
    "nuestro", "nuestra", "yo", "tú", "él", "ella", "nosotros", "ellos", "ellas",
}

REWRITING_HINTS_BY_ERROR: Dict[str, str] = {
    "multiple_verbs": (
        "Paso 1 (Descomposición de Coordinaciones): Divide la oración en N oraciones nucleares "
        "independientes con un único verbo principal por cláusula (propagando sujeto/objeto)."
    ),
    "missing_verb": (
        "Característica 2 (Verbo Único): Incluye exactamente un verbo principal conjugado en voz activa."
    ),
    "passive_voice": (
        "Paso 2 (Pasiva → Activa): Recupera el agente ejecutor (consultando al experto del dominio si "
        "está elidido) y colócalo como sujeto explícito al inicio (Sujeto + Verbo + Objeto)."
    ),
    "missing_explicit_subject": (
        "Característica 1 (Sujeto Explícito): Elimina construcciones impersonales ('Se...') y especifica "
        "explícitamente el agente ejecutor al inicio de la cláusula."
    ),
    "missing_object": (
        "Característica 1 (Estructura S+V+O): Especifica explícitamente la entidad objeto o complemento "
        "que recibe la acción del verbo."
    ),
    "modal_verb": (
        "Paso 3 / Regla NLP 4 (Modales): Elimina verbos modales de incertidumbre ('podría', 'debería', "
        "'debe', 'puede', 'parece') y reformula como 'Si [condición] entonces [acción]'."
    ),
    "non_declarative": (
        "Característica 4 (Declarativa): Reescribe la oración como enunciado declarativo afirmativo "
        "(sin signos de interrogación, exclamación ni modo imperativo)."
    ),
    "vague_negation": (
        "Paso 4 / Guideline 5 (Negaciones): Reemplaza negaciones vagas o dobles negaciones por una "
        "condicional explícita ('Si [sujeto] no [estado] entonces [acción]') o una prohibición categórica."
    ),
    "non_canonical_conditional": (
        "Paso 3 / Guideline 3 (Condicionales): Normaliza conectores como 'cuando' o 'siempre que' "
        "a la estructura canónica 'Si [condición] entonces [acción]'."
    ),
}


def get_nlp() -> Language:
    """Carga y cachea el modelo de spaCy en español (es_core_news_lg con fallback)."""
    global _NLP_MODEL, _NLP_MODEL_NAME
    if _NLP_MODEL is not None:
        return _NLP_MODEL

    for model_name in ("es_core_news_lg", "es_core_news_md", "es_core_news_sm"):
        try:
            _NLP_MODEL = spacy.load(model_name)
            _NLP_MODEL_NAME = model_name
            return _NLP_MODEL
        except OSError:
            continue

    _NLP_MODEL = spacy.blank("es")
    _NLP_MODEL_NAME = "blank:es"
    return _NLP_MODEL


def check_wordnet_spa_available() -> bool:
    """Verifica si NLTK WordNet y OMW en español (omw-1.4) están disponibles localmente."""
    try:
        from nltk.corpus import wordnet as wn

        return len(wn.synsets("banco", lang="spa")) > 0
    except Exception:
        return False


def get_nlp_capabilities() -> Dict[str, Any]:
    """Reporta el estado real del motor lingüístico (modo completo vs. modo degradado)."""
    nlp = get_nlp()
    has_pos_and_dep = "parser" in nlp.pipe_names and (
        "morphologizer" in nlp.pipe_names or "tagger" in nlp.pipe_names
    )
    wordnet_available = check_wordnet_spa_available()
    nlp_mode = "full" if (has_pos_and_dep and wordnet_available) else "degraded"
    return {
        "spacy_model": _NLP_MODEL_NAME,
        "spacy_pipes": list(nlp.pipe_names),
        "has_pos_and_dep": has_pos_and_dep,
        "wordnet_spa_available": wordnet_available,
        "nlp_mode": nlp_mode,
    }


def _is_conditional_sentence(sentence: str) -> Optional[tuple[str, str]]:
    """
    Si la oración sigue el patrón condicional 'Si <condición> entonces <acción>',
    devuelve (condición, acción). De lo contrario devuelve None.
    """
    match = re.match(
        r"^\s*si\s+(.+?)\s+entonces\s+(.+?)\s*\.?\s*$",
        sentence.strip(),
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return None


def _is_finite_verb(token) -> bool:
    """Determina si un token de spaCy con anotación POS es un verbo conjugado (finito)."""
    text_lower = token.text.lower()
    if text_lower in KNOWN_FINITE_VERBS:
        return True
    if token.pos_ not in ("VERB", "AUX"):
        return False
    verb_form = token.morph.get("VerbForm")
    if verb_form:
        return "Fin" in verb_form
    if text_lower.endswith(("ar", "er", "ir", "ando", "iendo", "yendo")):
        return False
    return token.pos_ == "VERB"


def _has_copular_predicate(doc) -> bool:
    """Detecta predicados copulativos válidos para estados (ej. 'El saldo es mayor o igual a cero.')."""
    if not (doc.has_annotation("DEP") and doc.has_annotation("POS")):
        return False
    return any(t.dep_ == "cop" and t.pos_ == "AUX" for t in doc)


def _count_conjugated_main_verbs(doc) -> int:
    """
    Cuenta los verbos principales conjugados (VERB finitos o cláusula copulativa con AUX 'cop').
    Cumple Guideline 6: no penaliza coordinaciones 'y' entre sustantivos/sujetos/objetos.
    """
    if doc.has_annotation("POS"):
        conjugated_verbs = [
            token
            for token in doc
            if (token.pos_ == "VERB" and _is_finite_verb(token))
            or (token.pos_ not in ("NOUN", "PROPN", "ADJ", "DET") and token.text.lower() in KNOWN_FINITE_VERBS)
        ]
        if len(conjugated_verbs) > 1:
            return len(conjugated_verbs)
        if len(conjugated_verbs) == 1:
            return 1
        # Soportar predicados copulativos de estado ("El saldo es mayor o igual a cero", "el cliente está autorizado")
        cop_aux = [t for t in doc if t.pos_ == "AUX" and _is_finite_verb(t)]
        if cop_aux:
            return len(cop_aux)
        return 0

    # Fallback sin modelo estadístico
    non_punct = [t.text.lower() for t in doc if not t.is_punct and not t.is_space]
    if not non_punct:
        return 0

    known_count = sum(1 for w in non_punct if w in KNOWN_FINITE_VERBS or w in SER_FORMS)
    if known_count > 1:
        return known_count

    # Solo contar coordinación como múltiples verbos si después de 'y'/'o' viene un verbo conocido
    for idx, word in enumerate(non_punct):
        if word in ("y", "e", "o", "u", "pero", "aunque") and 0 < idx < len(non_punct) - 1:
            next_word = non_punct[idx + 1]
            if next_word in KNOWN_FINITE_VERBS:
                return 2
    return 1 if known_count == 1 else 0


def _has_passive_voice(doc) -> bool:
    """
    Regla 1/2: Rechazar si existe dependencia de voz pasiva (auxpass / aux:pass / expl:pass),
    construcción pasiva perifrástica ('ser' + participio, ej. 'La cuenta es abierta.'),
    o pasiva refleja interna ('La cuenta se abre.').
    """
    for token in doc:
        if token.dep_.lower() in ("auxpass", "aux:pass", "nsubjpass", "nsubj:pass", "expl:pass"):
            return True

    # Pasiva refleja interna: '<sujeto> se <verbo>' sin objeto directo propio (ej. 'La cuenta se abre.')
    if doc.has_annotation("DEP") and doc.has_annotation("POS"):
        has_direct_obj = any(t.dep_ == "obj" for t in doc)
        for token in doc:
            if (
                token.text.lower() == "se"
                and token.dep_.lower() in ("expl:pv", "expl:pass", "iobj", "obj")
                and token.head.pos_ == "VERB"
                and not has_direct_obj
            ):
                return True
    else:
        words = [t.text.lower() for t in doc if not t.is_punct and not t.is_space]
        if "se" in words[1:]:
            return True

    for i, token in enumerate(doc):
        lemma = (token.lemma_ or "").lower()
        text_lower = token.text.lower()
        is_ser = lemma == "ser" or text_lower in SER_FORMS
        if is_ser:
            for candidate in doc[i + 1 : i + 3]:
                if candidate.is_punct:
                    break
                verb_form = candidate.morph.get("VerbForm") if doc.has_annotation("MORPH") else []
                if "Part" in verb_form or PARTICIPLE_PATTERN.match(candidate.text):
                    return True
            if doc.has_annotation("DEP") and token.head != token:
                head = token.head
                verb_form = head.morph.get("VerbForm")
                if "Part" in verb_form or PARTICIPLE_PATTERN.match(head.text):
                    return True

    return False


def _has_modal_uncertainty(doc) -> bool:
    """
    Regla NLP 4: Rechazar verbos modales de incertidumbre
    (podría, debería, puede, debe, debe ser capaz de, parece).
    """
    for token in doc:
        text_lower = token.text.lower()
        lemma_lower = (token.lemma_ or "").lower()
        if text_lower in MODAL_SURFACE_FORMS or lemma_lower in MODAL_LEMMAS:
            return True
    return False


def _is_non_declarative(sentence: str, doc) -> bool:
    """
    Característica 4: Rechazar oraciones interrogativas, exclamativas o imperativas.
    """
    stripped = sentence.strip()
    if any(ch in stripped for ch in ("¿", "?", "¡", "!")):
        return True
    if doc.has_annotation("MORPH") and doc.has_annotation("DEP"):
        for token in doc:
            if token.dep_ == "ROOT" and "Imp" in token.morph.get("Mood"):
                return True
    return False


def _has_explicit_subject_on_root(doc) -> bool:
    """
    Característica 1: Rechazar si no existe sujeto nominal explícito (nsubj) ligado al verbo ROOT.
    Rechaza también oraciones impersonales o pasivas reflejas con 'Se' al inicio.
    """
    non_punct = [t for t in doc if not t.is_punct and not t.is_space]
    if not non_punct:
        return False

    if non_punct[0].text.lower() == "se":
        return False

    if doc.has_annotation("DEP"):
        roots = [t for t in doc if t.dep_ == "ROOT"]
        if not roots:
            return False
        root = roots[0]

        subjects = [
            child
            for child in root.children
            if child.dep_ in ("nsubj", "csubj") and child.text.lower() != "se"
        ]
        if subjects:
            return True

        all_nsubjs = [
            t for t in doc if t.dep_ in ("nsubj", "csubj") and t.text.lower() != "se"
        ]
        if all_nsubjs:
            return True
        return False

    first_word = non_punct[0].text.lower()
    if first_word in DETERMINERS_AND_PRONOUNS and len(non_punct) >= 3:
        return True
    if non_punct[0].text[0].isupper() and first_word not in ("se", "no", "nunca") and len(non_punct) >= 2:
        return True
    return False


def _has_object_or_complement(doc) -> bool:
    """
    Característica 1 (S + V + O): Verifica que la cláusula tenga un objeto/complemento
    explícito (obj, iobj, obl, xcomp, ccomp) o sea un predicado copulativo de estado.
    """
    if _has_copular_predicate(doc):
        return True

    if doc.has_annotation("DEP") and doc.has_annotation("POS"):
        for token in doc:
            if token.dep_ in ("obj", "iobj", "obl", "xcomp", "ccomp") and token.text.lower() != "se":
                return True
        return False

    # Fallback posicional: S + V + O requiere al menos 3 tokens no puntuacionales
    non_punct = [t for t in doc if not t.is_punct and not t.is_space]
    return len(non_punct) >= 3


def _has_vague_negation(doc, is_conditional_antecedent: bool = False) -> bool:
    """
    Regla NLP 5 / Guideline 5: La negación ('no', 'nunca') se restringe únicamente a:
    - Inversión de una condición en la cláusula antecedente ('Si ... no ... entonces ...')
    - Prohibición funcional categórica explícita sobre el verbo principal ('El sistema no permite el retiro.').
    Rechaza dobles negaciones, modificadores negativos vagos sobre sustantivos ('El cliente no autorizado...')
    y negaciones con adverbios difusos ('siempre', 'suele', 'normalmente').
    """
    neg_tokens = [
        t
        for t in doc
        if t.dep_ == "neg"
        or "Neg" in (t.morph.get("Polarity") if doc.has_annotation("MORPH") else [])
        or t.text.lower() in ("no", "nunca", "jamás", "jamas")
    ]
    if not neg_tokens:
        return False

    # Doble negación en la misma cláusula
    if len(neg_tokens) >= 2:
        return True

    # Negación acompañada de adverbios vagos/hedging
    words_lower = {t.text.lower() for t in doc if not t.is_punct}
    if words_lower & VAGUE_NEGATION_HEDGES:
        return True

    if doc.has_annotation("DEP") and doc.has_annotation("POS"):
        neg = neg_tokens[0]
        head = neg.head
        # Si niega un adjetivo/modificador nominal (ej. 'El cliente no autorizado opera'), es vago
        if head.dep_ in ("amod", "acl", "nsubj") and head.dep_ != "ROOT":
            return True
        # En antecedente condicional se permite negar el verbo/estado ROOT
        if is_conditional_antecedent:
            return False
        # Fuera de condicional, solo se permite prohibición categórica directa sobre el verbo/predicado ROOT
        if head.dep_ != "ROOT" and head.pos_ not in ("VERB", "AUX"):
            return True

    return False


def _validate_single_clause(
    clause_doc,
    errors: List[str],
    is_conditional_antecedent: bool = False,
) -> None:
    """Aplica las reglas de cláusula nuclear atómica (verbo único, sujeto, objeto, negación)."""
    verb_count = _count_conjugated_main_verbs(clause_doc)
    if verb_count > 1:
        if "multiple_verbs" not in errors:
            errors.append("multiple_verbs")
    elif verb_count == 0:
        if "missing_verb" not in errors:
            errors.append("missing_verb")

    if not _has_explicit_subject_on_root(clause_doc):
        if "missing_explicit_subject" not in errors:
            errors.append("missing_explicit_subject")

    # Solo exigir objeto si hay verbo y no es pasiva/impersonal
    if verb_count >= 1 and "passive_voice" not in errors and "missing_explicit_subject" not in errors:
        if not _has_object_or_complement(clause_doc):
            if "missing_object" not in errors:
                errors.append("missing_object")

    if _has_vague_negation(clause_doc, is_conditional_antecedent=is_conditional_antecedent):
        if "vague_negation" not in errors:
            errors.append("vague_negation")


def validate_kernel_sentence(sentence: str) -> Dict[str, Any]:
    """
    Valida una Kernel Sentence candidata con spaCy cubriendo las 4 características gramaticales,
    Guidelines 1, 3, 5, 6 y las reglas sintácticas del filtro NLP:
    - Verbo único (multiple_verbs / missing_verb)
    - Voz activa estricta (passive_voice)
    - Sujeto explícito (missing_explicit_subject) y estructura S+V+O (missing_object)
    - Declarativa y afirmativa (non_declarative, modal_verb, vague_negation)
    - Condicional canónica 'Si [condición] entonces [acción]' (non_canonical_conditional)
    """
    errors: List[str] = []
    if not sentence or not sentence.strip():
        return {
            "is_valid": False,
            "errors": ["missing_explicit_subject"],
            "rewriting_hints": [REWRITING_HINTS_BY_ERROR["missing_explicit_subject"]],
            "tokens": [],
        }

    clean_sentence = sentence.strip()
    nlp = get_nlp()
    doc = nlp(clean_sentence)

    # Característica 4: Oración declarativa
    if _is_non_declarative(clean_sentence, doc):
        errors.append("non_declarative")

    # Regla NLP 4: Verbos modales de incertidumbre
    if _has_modal_uncertainty(doc):
        errors.append("modal_verb")

    # Regla NLP 1: Voz pasiva (perifrástica o refleja)
    if _has_passive_voice(doc):
        errors.append("passive_voice")

    # Regla NLP 3 / Guideline 3: Condicionales canónicas vs conectores no canónicos
    cond_parts = _is_conditional_sentence(clean_sentence)
    if cond_parts is not None:
        cond_text, action_text = cond_parts
        cond_doc = nlp(cond_text)
        action_doc = nlp(action_text)
        _validate_single_clause(cond_doc, errors, is_conditional_antecedent=True)
        _validate_single_clause(action_doc, errors, is_conditional_antecedent=False)
    else:
        if NON_CANONICAL_CONDITIONALS.search(clean_sentence):
            errors.append("non_canonical_conditional")
        _validate_single_clause(doc, errors, is_conditional_antecedent=False)

    tokens_info = [
        {
            "text": t.text,
            "lemma": t.lemma_,
            "pos": t.pos_,
            "dep": t.dep_,
            "head": t.head.text if doc.has_annotation("DEP") else t.text,
        }
        for t in doc
    ]

    rewriting_hints = [
        REWRITING_HINTS_BY_ERROR[err]
        for err in errors
        if err in REWRITING_HINTS_BY_ERROR
    ]

    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "rewriting_hints": rewriting_hints,
        "tokens": tokens_info,
    }
