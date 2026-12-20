import re
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from gensim import corpora, models, similarities

from app.models import KernelSentence, LELBehavioralResponse, LELCategory, LELSymbol, RawRequirement
from app.services.nlp_validator import get_nlp

STOPWORDS_ES = {
    "el", "la", "los", "las", "un", "una", "unos", "unas",
    "de", "del", "al", "a", "en", "con", "por", "para", "sin", "sobre",
    "si", "entonces", "que", "su", "sus", "mi", "tu", "se", "lo", "le", "les",
    "y", "e", "o", "u", "no", "ni",
}

COPULAR_SUPPORT_VERBS = {"ser", "estar", "haber"}
NUMERIC_LITERAL_WORDS = {"cero", "uno", "dos", "tres", "cuatro", "cinco", "diez", "cien"}

# Tabla 2.2 del documento: Preguntas guía estandarizadas por categoría del LEL
LEL_GUIDING_QUESTIONS: Dict[str, Dict[str, str]] = {
    LELCategory.SUJETO.value: {
        "notion": "¿Quién es el agente o actor activo del dominio?",
        "behavioral_responses": "¿Qué acciones realiza activamente dentro del sistema?",
    },
    LELCategory.OBJETO.value: {
        "notion": "¿Qué es el elemento pasivo o instrumento operado?",
        "behavioral_responses": "¿Qué acciones o transformaciones recibe de otros símbolos?",
    },
    LELCategory.VERBO.value: {
        "notion": "¿Qué objetivo o meta funcional persigue la acción?",
        "behavioral_responses": "¿Cómo se alcanza empíricamente dicho objetivo o qué pasos se ejecutan?",
    },
    LELCategory.ESTADO.value: {
        "notion": "¿Qué situación o condición representa en el sistema?",
        "behavioral_responses": "¿Cómo se verifica, comprueba o valida cuantitativamente dicha situación?",
    },
}

SPANISH_VERB_LEMMAS = {
    "abre": "abrir",
    "abren": "abrir",
    "abrió": "abrir",
    "riega": "regar",
    "riegan": "regar",
    "regó": "regar",
    "evalúa": "evaluar",
    "evalua": "evaluar",
    "evalúan": "evaluar",
    "provee": "proveer",
    "proveen": "proveer",
    "retira": "retirar",
    "retiran": "retirar",
    "deposita": "depositar",
    "depositan": "depositar",
    "calcula": "calcular",
    "calculan": "calcular",
    "tiene": "tener",
    "tienen": "tener",
    "cosecha": "cosechar",
    "registra": "registrar",
    "solicita": "solicitar",
    "aprueba": "aprobar",
    "transfiere": "transferir",
    "cierra": "cerrar",
    "consulta": "consultar",
    "verifica": "verificar",
    "envía": "enviar",
    "recibe": "recibir",
    "procesa": "procesar",
    "bloquea": "bloquear",
    "permite": "permitir",
    "reduce": "reducir",
    "firma": "firmar",
    "firman": "firmar",
}

SPANISH_NOUN_PLURAL_EXCEPTIONS = {
    "tomates": "tomate",
    "intereses": "interés",
    "clientes": "cliente",
    "cuentas": "cuenta",
    "agricultores": "agricultor",
    "bancos": "banco",
    "temperaturas": "temperatura",
    "cultivos": "cultivo",
    "sensores": "sensor",
    "cheques": "cheque",
    "fondos": "fondo",
}


def normalize_noun_lemma(word: str) -> str:
    """Normaliza un sustantivo en español a su forma singular lematizada."""
    w = word.strip().lower()
    if w in SPANISH_NOUN_PLURAL_EXCEPTIONS:
        return SPANISH_NOUN_PLURAL_EXCEPTIONS[w]
    if w.endswith(("ás", "és", "ís", "ós", "ús", "ss", "is", "us")):
        return w
    if w.endswith("es") and len(w) > 4 and w[-3] in "rlnzds":
        return w[:-2]
    if w.endswith("s") and len(w) > 3:
        return w[:-1]
    return w


def normalize_verb_lemma(word: str, spacy_lemma: str = "") -> str:
    """Obtiene el lema en infinitivo de un verbo conjugado en español."""
    w = word.strip().lower()
    if w in SPANISH_VERB_LEMMAS:
        return SPANISH_VERB_LEMMAS[w]
    if spacy_lemma and spacy_lemma.lower().endswith(("ar", "er", "ir")):
        return spacy_lemma.lower()
    if w.endswith(("ar", "er", "ir")):
        return w
    if w.endswith("a") and len(w) > 3:
        return w[:-1] + "ar"
    if w.endswith("e") and len(w) > 3:
        return w[:-1] + "er"
    return spacy_lemma.lower() if spacy_lemma else w


def _wordnet_pos_for_category(category: LELCategory) -> Optional[str]:
    try:
        from nltk.corpus import wordnet as wn

        if category in (LELCategory.SUJETO, LELCategory.OBJETO):
            return wn.NOUN
        if category == LELCategory.VERBO:
            return wn.VERB
        return None
    except Exception:
        return None


def analyze_notion_wsd(
    lemma: str,
    category: LELCategory,
    notion: Optional[str] = None,
    is_disambiguated: bool = False,
) -> Dict[str, Any]:
    """
    Regla NLP 6 (Desambiguación Lexical / WSD con WordNet/NLTK):
    Inspecciona si el término posee múltiples acepciones (synsets) en español
    y alerta al analista cuando se requiere clarificar el contexto semántico.
    """
    candidate_senses: List[Dict[str, Any]] = []
    try:
        from nltk.corpus import wordnet as wn

        wn_pos = _wordnet_pos_for_category(category)
        query_term = lemma.strip().lower().replace(" ", "_")
        synsets = wn.synsets(query_term, pos=wn_pos, lang="spa") if wn_pos else wn.synsets(query_term, lang="spa")
        if not synsets:
            synsets = wn.synsets(query_term, lang="spa")

        for syn in synsets[:6]:
            candidate_senses.append(
                {
                    "synset": syn.name(),
                    "definition": syn.definition(),
                    "lemmas_spa": syn.lemma_names("spa")[:4],
                }
            )
    except Exception:
        pass

    sense_count = len(candidate_senses)
    is_polysemous = sense_count > 1
    needs_disambiguation = is_polysemous and not is_disambiguated
    warning = (
        f"El término '{lemma}' presenta {sense_count} acepciones en WordNet; "
        "confirma o precisa la Noción del dominio para evitar polisemia (Regla NLP 6)."
        if needs_disambiguation
        else None
    )

    return {
        "lemma": lemma,
        "category": category.value,
        "sense_count": sense_count,
        "is_polysemous": is_polysemous,
        "needs_disambiguation": needs_disambiguation,
        "warning": warning,
        "candidate_senses": candidate_senses,
    }


def get_wordnet_notion(lemma: str, category: LELCategory) -> str:
    """
    Enriquece la Noción (denotación estática) del símbolo usando NLTK WordNet filtrado por categoría POS.
    Si el término es unívoco (1 acepción en WordNet), emplea su definición; si es polisémico (>1 acepción),
    conserva la plantilla limpia en español con alerta de desambiguación (Regla NLP 6) para evitar
    inyectar definiciones erróneas fuera de dominio.
    """
    sense_count = 0
    try:
        from nltk.corpus import wordnet as wn

        wn_pos = _wordnet_pos_for_category(category)
        query = lemma.replace(" ", "_")
        synsets = wn.synsets(query, pos=wn_pos, lang="spa") if wn_pos else wn.synsets(query, lang="spa")
        if not synsets:
            synsets = wn.synsets(query, lang="spa")
        sense_count = len(synsets)
        if sense_count == 1:
            definition = synsets[0].definition()
            if definition:
                return f"[{category.value}] {definition}"
    except Exception:
        pass

    default_templates = {
        LELCategory.SUJETO: f"Actor o entidad activa del dominio: '{lemma}'.",
        LELCategory.OBJETO: f"Entidad pasiva o recurso del dominio: '{lemma}'.",
        LELCategory.VERBO: f"Acción o proceso ejecutado en el dominio: '{lemma}'.",
        LELCategory.ESTADO: f"Condición o situación observable en el dominio: '{lemma}'.",
    }
    base = default_templates.get(category, f"Símbolo del dominio: '{lemma}'.")
    if sense_count > 1:
        return f"{base} (Requiere desambiguación WSD: {sense_count} acepciones en WordNet)."
    return base


def _extract_svo_all(clause: str) -> Tuple[List[str], Optional[str], List[str]]:
    """
    Extrae ([sujetos_lemas], verbo_lema, [objetos_lemas]) de una cláusula declarativa simple
    Sujeto + Verbo + Objeto en voz activa, soportando Guideline 6 (sujetos y objetos coordinados
    con 'y') y complementos nominales/oblicuos ('dinero de la cuenta').
    """
    nlp = get_nlp()
    clean_clause = clause.strip().rstrip(".")
    doc = nlp(clean_clause)

    if doc.has_annotation("DEP") and doc.has_annotation("POS"):
        roots = [t for t in doc if t.dep_ == "ROOT"]
        if roots:
            root = roots[0]
            verb_lemma = (
                normalize_verb_lemma(root.text, root.lemma_)
                if root.pos_ in ("VERB", "AUX")
                else None
            )
            # Si es copulativa (ej. "El saldo es mayor o igual a cero"), tomar el verbo auxiliar copulativo
            if verb_lemma is None:
                cop_tokens = [c for c in root.children if c.dep_ == "cop" and c.pos_ == "AUX"]
                if cop_tokens:
                    verb_lemma = normalize_verb_lemma(cop_tokens[0].text, cop_tokens[0].lemma_)

            subjects: List[str] = []
            subj_tokens = [
                c for c in root.children if c.dep_ in ("nsubj", "csubj") and c.text.lower() != "se"
            ]
            for st in subj_tokens:
                s_lemma = normalize_noun_lemma(st.lemma_ or st.text)
                if s_lemma not in STOPWORDS_ES and s_lemma not in subjects:
                    subjects.append(s_lemma)
                # Guideline 6: sujetos coordinados ('El cliente y el banco firman el contrato')
                for conj_child in st.children:
                    if conj_child.dep_ == "conj" and conj_child.pos_ in ("NOUN", "PROPN"):
                        cs_lemma = normalize_noun_lemma(conj_child.lemma_ or conj_child.text)
                        if cs_lemma not in STOPWORDS_ES and cs_lemma not in subjects:
                            subjects.append(cs_lemma)

            obj_lemmas: List[str] = []
            for token in doc:
                if token.pos_ not in ("NOUN", "PROPN"):
                    continue
                is_obj_role = token.dep_ in ("obj", "iobj", "obl")
                # Complemento nominal preposicional (ej. 'de la cuenta' -> nmod de 'dinero')
                is_prep_nmod = token.dep_ == "nmod" and any(c.dep_ == "case" for c in token.children)
                # Guideline 6: objeto coordinado ('dinero y cheques' -> conj de obj/iobj/obl/nmod)
                is_coord_obj = token.dep_ == "conj" and token.head.dep_ in ("obj", "iobj", "obl", "nmod")
                if is_obj_role or is_prep_nmod or is_coord_obj:
                    lemma = normalize_noun_lemma(token.lemma_ or token.text)
                    if lemma not in STOPWORDS_ES and lemma not in subjects and lemma not in obj_lemmas:
                        obj_lemmas.append(lemma)

            if subjects and verb_lemma:
                return subjects, verb_lemma, obj_lemmas

    # Análisis posicional estructurado (fallback sin modelo estadístico)
    tokens = [t.text for t in doc if not t.is_punct and not t.is_space]
    if not tokens:
        return [], None, []

    idx = 0
    if tokens[idx].lower() in STOPWORDS_ES:
        idx += 1
    if idx >= len(tokens):
        return [], None, []

    subject_lemma = normalize_noun_lemma(tokens[idx])
    idx += 1
    if idx >= len(tokens):
        return [subject_lemma], None, []

    verb_token = tokens[idx]
    verb_lemma = normalize_verb_lemma(verb_token)
    idx += 1

    objects: List[str] = []
    while idx < len(tokens):
        word_low = tokens[idx].lower()
        if word_low not in STOPWORDS_ES and word_low not in SPANISH_VERB_LEMMAS:
            obj_lemma = normalize_noun_lemma(word_low)
            if obj_lemma != subject_lemma and obj_lemma not in objects:
                objects.append(obj_lemma)
        idx += 1

    return [subject_lemma], verb_lemma, objects


def _extract_svo_from_simple_clause(clause: str) -> Tuple[Optional[str], Optional[str], List[str]]:
    """
    Extrae (sujeto_lema, verbo_lema, [objetos_lemas]) de una cláusula declarativa simple
    Sujeto + Verbo + Objeto en voz activa.
    """
    subjects, verb_lemma, obj_lemmas = _extract_svo_all(clause)
    return (subjects[0] if subjects else None), verb_lemma, obj_lemmas


def extract_lel_candidates_from_sentence(sentence: str) -> List[Dict[str, Any]]:
    """
    Extrae símbolos candidatos del LEL ({lemma_name, category, notion}) desde una única
    Kernel Sentence validada, respetando las Guidelines 2, 3, 4 y 6.
    """
    candidates: List[Dict[str, Any]] = []
    seen = set()

    def _add(lemma: Optional[str], category: LELCategory):
        if not lemma:
            return
        clean = lemma.strip().lower()
        if not clean or clean in STOPWORDS_ES:
            return
        if clean not in seen:
            seen.add(clean)
            candidates.append(
                {
                    "lemma_name": clean,
                    "category": category,
                    "notion": get_wordnet_notion(clean, category),
                }
            )

    cond_match = re.match(
        r"^\s*si\s+(.+?)\s+entonces\s+(.+?)\s*\.?\s*$",
        sentence.strip(),
        flags=re.IGNORECASE,
    )

    if cond_match:
        cond_clause = cond_match.group(1).strip()
        action_clause = cond_match.group(2).strip()

        # Guideline 3 y 4: Extraer el Estado desde la condición ("Si [condición] entonces [acción]")
        cond_subjs, _, _ = _extract_svo_all(cond_clause)
        cond_tokens = [
            w.lower()
            for w in re.findall(r"[a-záéíóúñü]+", cond_clause, flags=re.IGNORECASE)
        ]
        state_words: List[str] = []
        verb_found = False
        for w in cond_tokens:
            if not verb_found and (
                w in SPANISH_VERB_LEMMAS or w in ("tiene", "está", "esta", "es", "posee", "alcanza", "supera")
            ):
                verb_found = True
                continue
            if verb_found and w not in STOPWORDS_ES:
                state_words.append(w)

        if state_words:
            state_lemma = " ".join(state_words)
        else:
            filtered = [w for w in cond_tokens if w not in STOPWORDS_ES]
            state_lemma = " ".join(filtered[-2:]) if len(filtered) >= 2 else " ".join(filtered)

        # Cláusula de acción: Sujetos (incluyendo coordinados G6), Verbo y Objetos
        act_subjs, act_verb, act_objs = _extract_svo_all(action_clause)
        for s in act_subjs:
            _add(s, LELCategory.SUJETO)
        _add(act_verb, LELCategory.VERBO)
        for obj in act_objs:
            _add(obj, LELCategory.OBJETO)

        # Sujeto de la condición (ej. "cuenta") como OBJETO si aún no está registrado
        for cs in cond_subjs:
            _add(cs, LELCategory.OBJETO)
        # Estado de la condición (Guideline 3 y 4)
        _add(state_lemma, LELCategory.ESTADO)
    else:
        subjs, verb, objs = _extract_svo_all(sentence)
        # Oración copulativa de verificación de estado (ej. "El saldo es mayor o igual a cero."):
        # no contaminar el LEL con verbos copulativos ('ser'/'estar') ni umbrales numéricos ('cero')
        if verb in COPULAR_SUPPORT_VERBS:
            for s in subjs:
                if s not in NUMERIC_LITERAL_WORDS:
                    _add(s, LELCategory.OBJETO)
        else:
            for s in subjs:
                _add(s, LELCategory.SUJETO)
            _add(verb, LELCategory.VERBO)
            for obj in objs:
                if obj not in NUMERIC_LITERAL_WORDS:
                    _add(obj, LELCategory.OBJETO)

    return candidates


def build_lel_from_validated_ks(
    db: Session,
    kernel_sentences: Optional[List[KernelSentence]] = None,
    requirement_id: Optional[int] = None,
    require_analyst_approval: bool = True,
    project_id: Optional[int] = None,
) -> List[LELSymbol]:
    """
    Paso 2 del Pipeline Estricto: Construye y persiste símbolos del LEL y sus Respuestas Comportamentales
    EXCLUSIVAMENTE a partir de Kernel Sentences validadas, aislados por project_id cuando corresponde.
    """
    if kernel_sentences is None:
        query = db.query(KernelSentence).filter(KernelSentence.is_valid_nlp.is_(True))
        if require_analyst_approval:
            query = query.filter(KernelSentence.is_approved_analyst.is_(True))
        if requirement_id is not None:
            query = query.filter(KernelSentence.requirement_id == requirement_id)
        if project_id is not None:
            query = query.join(RawRequirement, KernelSentence.requirement_id == RawRequirement.id).filter(
                RawRequirement.project_id == project_id
            )
        kernel_sentences = query.all()
    else:
        for ks in kernel_sentences:
            if not isinstance(ks, KernelSentence):
                raise ValueError(
                    "Violación de pipeline estricto: Solo se pueden generar símbolos LEL desde objetos KernelSentence."
                )
            if not ks.is_valid_nlp:
                raise ValueError(
                    f"Violación de Guideline 1: La Kernel Sentence '{ks.sentence_text}' no pasó la validación NLP."
                )
            if require_analyst_approval and not ks.is_approved_analyst:
                raise ValueError(
                    f"Violación de pipeline: La Kernel Sentence '{ks.sentence_text}' no está aprobada por el analista."
                )

    if not kernel_sentences:
        raise ValueError(
            "No existen Kernel Sentences validadas para construir el Léxico Extendido del Lenguaje (LEL)."
        )

    touched_symbols: Dict[Tuple[Optional[int], str], LELSymbol] = {}

    for ks in kernel_sentences:
        ks_project_id = project_id
        if ks_project_id is None and ks.requirement is not None:
            ks_project_id = ks.requirement.project_id

        candidates = extract_lel_candidates_from_sentence(ks.sentence_text)
        for cand in candidates:
            lemma = cand["lemma_name"]
            sym_query = db.query(LELSymbol).filter(LELSymbol.lemma_name == lemma)
            if ks_project_id is not None:
                sym_query = sym_query.filter(LELSymbol.project_id == ks_project_id)
            else:
                sym_query = sym_query.filter(LELSymbol.project_id.is_(None))
            symbol = sym_query.first()

            if symbol is None:
                symbol = LELSymbol(
                    project_id=ks_project_id,
                    lemma_name=lemma,
                    category=cand["category"],
                    notion=cand["notion"],
                )
                db.add(symbol)
                db.flush()

            existing_link = (
                db.query(LELBehavioralResponse)
                .filter(
                    LELBehavioralResponse.symbol_id == symbol.id,
                    LELBehavioralResponse.kernel_sentence_id == ks.id,
                )
                .first()
            )
            if existing_link is None:
                link = LELBehavioralResponse(
                    symbol_id=symbol.id,
                    kernel_sentence_id=ks.id,
                )
                db.add(link)
                db.flush()

            touched_symbols[(ks_project_id, lemma)] = symbol

    db.commit()
    for sym in touched_symbols.values():
        db.refresh(sym)
    return list(touched_symbols.values())


def compute_lsa_similarity(
    documents: List[str],
    num_topics: int = 2,
) -> List[List[float]]:
    """
    Calcula una matriz de similitud semántica usando Latent Semantic Analysis (LSA / LSI) con gensim.
    """
    if not documents:
        return []
    if len(documents) == 1:
        return [[1.0]]

    tokenized = [
        [
            w.lower()
            for w in re.findall(r"[a-záéíóúñü]+", doc, flags=re.IGNORECASE)
            if w.lower() not in STOPWORDS_ES
        ]
        or ["documento"]
        for doc in documents
    ]

    dictionary = corpora.Dictionary(tokenized)
    corpus = [dictionary.doc2bow(tokens) for tokens in tokenized]

    effective_topics = max(1, min(num_topics, len(dictionary), len(documents) - 1))
    lsi = models.LsiModel(corpus, id2word=dictionary, num_topics=effective_topics)
    corpus_lsi = lsi[corpus]

    index = similarities.MatrixSimilarity(corpus_lsi, num_features=effective_topics)
    matrix: List[List[float]] = []
    for doc_lsi in corpus_lsi:
        sims = index[doc_lsi]
        matrix.append([abs(float(val)) for val in sims])
    return matrix


def compute_bow_cosine_similarity(documents: List[str]) -> List[List[float]]:
    """
    Calcula similitud coseno directa sobre vectores Bag-of-Words (sin compresión SVD),
    evitando falsos positivos de LSA en glosarios muy pequeños (< 5 símbolos).
    """
    if not documents:
        return []
    if len(documents) == 1:
        return [[1.0]]

    tokenized = [
        [
            w.lower()
            for w in re.findall(r"[a-záéíóúñü]+", doc, flags=re.IGNORECASE)
            if w.lower() not in STOPWORDS_ES
        ]
        or ["documento"]
        for doc in documents
    ]
    dictionary = corpora.Dictionary(tokenized)
    corpus = [dictionary.doc2bow(tokens) for tokens in tokenized]
    index = similarities.MatrixSimilarity(corpus, num_features=len(dictionary))
    return [[abs(float(val)) for val in index[doc_bow]] for doc_bow in corpus]


def find_similar_symbols_lsa(
    symbols: List[LELSymbol],
    threshold: float = 0.75,
) -> List[Dict[str, Any]]:
    """
    Detecta pares de símbolos del LEL potencialmente redundantes o sinónimos mediante LSA (gensim).
    Para glosarios pequeños (< 5 símbolos) utiliza similitud coseno BoW directa para evitar
    inflación espuria al comprimir a 1-2 tópicos SVD; con >= 5 símbolos aplica LsiModel (LSA).
    """
    if len(symbols) < 2:
        return []

    docs = []
    for sym in symbols:
        responses_text = " ".join(
            br.kernel_sentence.sentence_text
            for br in sym.behavioral_responses
            if br.kernel_sentence is not None
        )
        docs.append(f"{sym.lemma_name} {sym.notion or ''} {responses_text}".strip())

    if len(symbols) < 5:
        sim_matrix = compute_bow_cosine_similarity(docs)
    else:
        sim_matrix = compute_lsa_similarity(docs, num_topics=max(2, min(5, len(docs) - 1)))
    similar_pairs: List[Dict[str, Any]] = []

    for i in range(len(symbols)):
        for j in range(i + 1, len(symbols)):
            score = sim_matrix[i][j]
            if score >= threshold:
                similar_pairs.append(
                    {
                        "symbol_a": symbols[i].lemma_name,
                        "symbol_b": symbols[j].lemma_name,
                        "category_a": symbols[i].category.value,
                        "category_b": symbols[j].category.value,
                        "similarity": round(score, 4),
                    }
                )

    return similar_pairs
