import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from jinja2 import Template
from sqlalchemy.orm import Session

from app.models import (
    FormalKnowledgeSnapshot,
    FormalRuleRecord,
    KernelSentence,
    LELBehavioralResponse,
    LELCategory,
    LELSymbol,
)
from app.services.lel_builder import (
    STOPWORDS_ES,
    _extract_svo_all,
    _extract_svo_from_simple_clause,
    analyze_notion_wsd,
    extract_lel_candidates_from_sentence,
    normalize_noun_lemma,
    normalize_verb_lemma,
)
from app.services.nlp_validator import (
    NON_CANONICAL_CONDITIONALS,
    _count_conjugated_main_verbs,
    _has_vague_negation,
    _is_conditional_sentence,
    get_nlp,
)

# Auxiliares/copulativos que expresan estados o posesión dentro de cláusulas de Estado y no requieren verbo LEL propio
STATE_SUPPORT_VERBS = {"ser", "estar", "tener", "haber", "poseer"}


class StrictModeBlockedError(ValueError):
    """Error lanzado cuando strict_mode bloquea el Paso 3 por violaciones de Guidelines o polisemia WSD."""

    def __init__(self, message: str, guidelines_audit: Dict[str, Any]):
        super().__init__(message)
        self.guidelines_audit = guidelines_audit


def _query_lel_symbols(db: Session, project_id: Optional[int] = None) -> List[LELSymbol]:
    query = db.query(LELSymbol)
    if project_id is not None:
        query = query.filter(LELSymbol.project_id == project_id)
    return query.all()


def _query_lel_responses(db: Session, project_id: Optional[int] = None) -> List[LELBehavioralResponse]:
    query = db.query(LELBehavioralResponse)
    if project_id is not None:
        query = query.join(LELSymbol, LELBehavioralResponse.symbol_id == LELSymbol.id).filter(
            LELSymbol.project_id == project_id
        )
    return query.all()

PLANTUML_TEMPLATE = Template(
    """@startuml
skinparam classAttributeIconSize 0

{% for sym in concepts -%}
class "{{ sym.lemma_name }}" as {{ sym.safe_id }} <<{{ sym.stereotype }}>> {
{%- if sym.short_notion %}
  + nocion: {{ sym.short_notion }}
{%- endif %}
}
{% endfor %}
{% for st in states -%}
class "{{ st.lemma_name }}" as {{ st.safe_id }} <<Estado>> {
{%- if st.predicate %}
  + condicion: {{ st.predicate }}
{%- endif %}
}
{% endfor %}
{%- for edge in edges %}
{{ edge }}
{%- endfor %}
@enduml"""
)


def _sanitize_identifier(name: str) -> str:
    """Convierte un lema en un identificador formal válido (snake_case)."""
    clean = re.sub(r"[^a-záéíóúñü0-9_]+", "_", name.strip().lower())
    return clean.strip("_") or "simbolo"


def _title_symbol(name: str) -> str:
    """Formatea un símbolo LEL para notación formal legible (<Cliente, Retirar, Cuenta>)."""
    clean = name.strip()
    return clean[0].upper() + clean[1:] if clean else clean


def _check_guideline_6_coordination(sentence: str) -> bool:
    """
    Guideline 6: Permite 'y' únicamente para consolidar dos sujetos o dos objetos
    que ejecutan o reciben exactamente la misma acción simultáneamente.
    Devuelve True si cumple Guideline 6, False si hay coordinación inválida.
    """
    if not re.search(r"\by\b", sentence, flags=re.IGNORECASE):
        return True

    nlp = get_nlp()
    cond_parts = _is_conditional_sentence(sentence)
    clauses = list(cond_parts) if cond_parts else [sentence]

    for clause in clauses:
        if not re.search(r"\by\b", clause, flags=re.IGNORECASE):
            continue
        doc = nlp(clause)
        if _count_conjugated_main_verbs(doc) > 1:
            return False
        if doc.has_annotation("DEP") and doc.has_annotation("POS"):
            for token in doc:
                if token.text.lower() == "y" and token.dep_ == "cc":
                    conj_head = token.head
                    if conj_head.pos_ == "VERB":
                        return False
    return True


def verify_lel_guidelines(db: Session, project_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Audita formalmente el LEL almacenado según las 6 Directrices Normativas (Guidelines 1–6)
    y la Regla NLP 6 (WSD / Desambiguación Lexical):
    - Guideline 1: Toda Respuesta Comportamental referencia una Kernel Sentence validada.
    - Guideline 2 (Regla NLP 2): Todo sustantivo (NOUN/PROPN), verbo (VERB) o estado usado
      en una Respuesta Comportamental debe existir como símbolo lematizado en el LEL.
    - Guideline 3: Condicionales en formato canónico "Si [condición] entonces [acción]".
    - Guideline 4 (Regla NLP 3): La condición debe referenciar un símbolo de categoría Estado.
    - Guideline 5 (Regla NLP 5): Negación ('no') restringida a inversión de condición o prohibición categórica.
    - Guideline 6: Conjunción 'y' restringida únicamente a sujetos/objetos compartiendo una misma acción.
    - Regla NLP 6 (WSD): Alertas de polisemia para símbolos con múltiples acepciones en WordNet no confirmadas.
    """
    symbols = _query_lel_symbols(db, project_id=project_id)
    responses = _query_lel_responses(db, project_id=project_id)

    symbol_by_lemma: Dict[str, LELSymbol] = {
        s.lemma_name.strip().lower(): s for s in symbols
    }
    state_lemmas = {
        s.lemma_name.strip().lower()
        for s in symbols
        if s.category == LELCategory.ESTADO
    }
    # Tokens que forman parte de lemas compuestos (ej. "saldo" y "positivo" dentro de "saldo positivo")
    compound_subtokens: Set[str] = set()
    for lemma in symbol_by_lemma:
        if " " in lemma:
            for part in lemma.split():
                compound_subtokens.add(part)

    violations: List[Dict[str, str]] = []
    nlp = get_nlp()

    for resp in responses:
        ks: KernelSentence = resp.kernel_sentence
        # Guideline 1
        if ks is None:
            violations.append(
                {
                    "guideline": "Guideline 1",
                    "detail": f"La respuesta comportamental ID={resp.id} no referencia ninguna Kernel Sentence.",
                }
            )
            continue

        if not ks.is_valid_nlp:
            violations.append(
                {
                    "guideline": "Guideline 1",
                    "detail": f"La Kernel Sentence '{ks.sentence_text}' no está validada por NLP.",
                }
            )

        text = ks.sentence_text.strip()
        cond_match = _is_conditional_sentence(text)

        # Guideline 3 y 4
        if re.search(r"\bsi\b", text, flags=re.IGNORECASE) or NON_CANONICAL_CONDITIONALS.search(text):
            if cond_match is None:
                violations.append(
                    {
                        "guideline": "Guideline 3",
                        "detail": (
                            f"La oración condicional '{text}' no cumple el formato canónico "
                            "'Si [condición] entonces [acción]'."
                        ),
                    }
                )
            else:
                cond_clause = cond_match[0].strip().lower()
                has_state_ref = any(st in cond_clause for st in state_lemmas)
                if not has_state_ref:
                    violations.append(
                        {
                            "guideline": "Guideline 4",
                            "detail": (
                                f"La condición '{cond_clause}' en '{text}' no referencia "
                                "ningún símbolo de categoría Estado en el LEL."
                            ),
                        }
                    )

        # Guideline 5 (Regla NLP 5: Negaciones rigurosas)
        if cond_match is not None:
            if _has_vague_negation(nlp(cond_match[0]), is_conditional_antecedent=True) or _has_vague_negation(
                nlp(cond_match[1]), is_conditional_antecedent=False
            ):
                violations.append(
                    {
                        "guideline": "Guideline 5",
                        "detail": (
                            f"La negación en '{text}' es vaga; debe restringirse a inversión "
                            "condicional o prohibición categórica."
                        ),
                    }
                )
        else:
            if _has_vague_negation(nlp(text), is_conditional_antecedent=False):
                violations.append(
                    {
                        "guideline": "Guideline 5",
                        "detail": (
                            f"La negación en '{text}' es vaga; debe reescribirse como "
                            "restricción afirmativa o prohibición categórica."
                        ),
                    }
                )

        # Guideline 6 (Coordinación restringida con 'y')
        if not _check_guideline_6_coordination(text):
            violations.append(
                {
                    "guideline": "Guideline 6",
                    "detail": (
                        f"La conjunción 'y' en '{text}' coordina múltiples acciones/verbos; "
                        "solo se permite para consolidar sujetos u objetos con la misma acción."
                    ),
                }
            )

        # Guideline 2 (Regla NLP 2): Existencia de símbolos en el diccionario
        reported_missing: Set[str] = set()
        expected_candidates = extract_lel_candidates_from_sentence(text)
        for cand in expected_candidates:
            lemma = cand["lemma_name"].strip().lower()
            if lemma not in symbol_by_lemma and lemma not in reported_missing:
                reported_missing.add(lemma)
                violations.append(
                    {
                        "guideline": "Guideline 2",
                        "detail": (
                            f"El término lematizado '{lemma}' ({cand['category'].value}) usado en "
                            f"'{text}' no existe como símbolo en el LEL."
                        ),
                    }
                )

        # Comprobación adicional con spaCy sobre todos los NOUN/PROPN/VERB (Regla NLP 2 completa)
        doc = nlp(text)
        if doc.has_annotation("POS"):
            for token in doc:
                if token.is_punct or token.is_space:
                    continue
                if token.pos_ in ("NOUN", "PROPN"):
                    lemma = normalize_noun_lemma(token.lemma_ or token.text)
                    if (
                        lemma in STOPWORDS_ES
                        or lemma in symbol_by_lemma
                        or lemma in compound_subtokens
                        or lemma in reported_missing
                        or lemma in ("cero", "uno")
                    ):
                        continue
                    reported_missing.add(lemma)
                    violations.append(
                        {
                            "guideline": "Guideline 2",
                            "detail": (
                                f"El sustantivo lematizado '{lemma}' usado en '{text}' "
                                "no existe como símbolo en el LEL."
                            ),
                        }
                    )
                elif token.pos_ == "VERB":
                    lemma = normalize_verb_lemma(token.text, token.lemma_)
                    if (
                        lemma in STATE_SUPPORT_VERBS
                        or lemma in symbol_by_lemma
                        or lemma in reported_missing
                    ):
                        continue
                    reported_missing.add(lemma)
                    violations.append(
                        {
                            "guideline": "Guideline 2",
                            "detail": (
                                f"El verbo lematizado '{lemma}' usado en '{text}' "
                                "no existe como símbolo en el LEL."
                            ),
                        }
                    )

    # Regla NLP 6: Auditoría WSD (alertas de polisemia pendientes en Noción)
    wsd_warnings: List[Dict[str, Any]] = []
    for sym in symbols:
        wsd = analyze_notion_wsd(
            lemma=sym.lemma_name,
            category=sym.category,
            notion=sym.notion,
            is_disambiguated=bool(getattr(sym, "is_disambiguated", False)),
        )
        if wsd["needs_disambiguation"]:
            wsd_warnings.append(
                {
                    "symbol": sym.lemma_name,
                    "category": sym.category.value,
                    "sense_count": wsd["sense_count"],
                    "detail": wsd["warning"],
                }
            )

    return {
        "is_valid": len(violations) == 0,
        "violations": violations,
        "wsd_warnings": wsd_warnings,
        "audited_guidelines": [
            "Guideline 1",
            "Guideline 2",
            "Guideline 3",
            "Guideline 4",
            "Guideline 5",
            "Guideline 6",
        ],
        "checked_symbols": len(symbols),
        "checked_responses": len(responses),
    }


def _extract_formal_model(db: Session, symbols: List[LELSymbol]) -> Dict[str, Any]:
    """
    Ejecuta estrictamente las Reglas Formales 1 a 4 de la Sección 5.1 del documento:
    - Regla 1: Conceptos C = S_LEL ∪ O_LEL
    - Regla 2: Relaciones dirigidas r(c_1, c_2) ∈ R para cada v ∈ V_LEL
    - Regla 3: Condiciones lógicas P_e ∈ P para cada e ∈ E_LEL
    - Regla 4: Tuplas restringidas <c_1, r, c_2> RESTRICTED BY [e] (<c_1, r, c_2> | P_e)
    """
    # --- Regla 1: Conceptos C = S_LEL ∪ O_LEL ---
    concepts: List[Dict[str, Any]] = []
    concept_lemmas: Set[str] = set()
    for sym in symbols:
        if sym.category in (LELCategory.SUJETO, LELCategory.OBJETO):
            lemma_low = sym.lemma_name.strip().lower()
            concept_lemmas.add(lemma_low)
            concepts.append(
                {
                    "id": _sanitize_identifier(lemma_low),
                    "lemma": lemma_low,
                    "display_name": _title_symbol(lemma_low),
                    "category": sym.category.value,
                    "notion": sym.notion,
                }
            )

    # --- Regla 3: Condiciones Lógicas P para cada e ∈ E_LEL ---
    state_symbols = [s for s in symbols if s.category == LELCategory.ESTADO]
    conditions: List[Dict[str, Any]] = []
    state_by_lemma: Dict[str, Dict[str, Any]] = {}
    for st in state_symbols:
        st_lemma = st.lemma_name.strip().lower()
        pred_id = f"P_{_sanitize_identifier(st_lemma)}"
        # Preferir respuesta verificable no condicional (ej. "El saldo es mayor o igual a cero.")
        verification = None
        for br in st.behavioral_responses:
            if br.kernel_sentence and br.kernel_sentence.is_valid_nlp:
                sent = br.kernel_sentence.sentence_text.strip()
                if _is_conditional_sentence(sent) is None:
                    verification = sent
                    break
        if verification is None:
            verification = st.notion or f"estado({st_lemma})"

        cond_obj = {
            "state": st_lemma,
            "display_name": _title_symbol(st_lemma),
            "predicate_id": pred_id,
            "verification": verification,
            "formal_definition": f"P_{_title_symbol(st_lemma)} ⇔ ({verification.rstrip('.')})",
        }
        conditions.append(cond_obj)
        state_by_lemma[st_lemma] = cond_obj

    # Recolectar todas las KS válidas vinculadas en el LEL
    all_valid_ks: Dict[int, KernelSentence] = {}
    for sym in symbols:
        for br in sym.behavioral_responses:
            if br.kernel_sentence is not None and br.kernel_sentence.is_valid_nlp:
                all_valid_ks[br.kernel_sentence.id] = br.kernel_sentence

    # --- Regla 2: Relaciones dirigidas r(c_1, c_2) por cada verbo v ∈ V_LEL ---
    verb_symbols = [s for s in symbols if s.category == LELCategory.VERBO]
    relations: List[Dict[str, Any]] = []
    relations_by_verb: Dict[str, List[Dict[str, Any]]] = {}
    seen_rel_keys: Set[Tuple[str, str, str]] = set()

    for v_sym in verb_symbols:
        v_lemma = v_sym.lemma_name.strip().lower()
        relations_by_verb[v_lemma] = []

        # Examinar todas las KS del LEL donde el verbo principal coincida con v_lemma
        for ks in all_valid_ks.values():
            text = ks.sentence_text.strip()
            cond_parts = _is_conditional_sentence(text)
            action_clause = cond_parts[1] if cond_parts else text
            subjs, act_verb, objs = _extract_svo_all(action_clause)

            if act_verb != v_lemma:
                continue

            # Priorizar conceptos destino presentes en C = S_LEL ∪ O_LEL
            valid_origins = [s for s in subjs if s in concept_lemmas] or subjs
            valid_targets = [o for o in objs if o in concept_lemmas] or objs

            for orig in valid_origins:
                for targ in valid_targets:
                    key = (orig, v_lemma, targ)
                    if key in seen_rel_keys:
                        continue
                    seen_rel_keys.add(key)
                    rel_obj = {
                        "origin": orig,
                        "relation": v_lemma,
                        "target": targ,
                        "formal_expression": f"{_sanitize_identifier(v_lemma)}({_sanitize_identifier(orig)}, {_sanitize_identifier(targ)})",
                        "arrow_notation": f"({_title_symbol(orig)}) —{_title_symbol(v_lemma)}→ ({_title_symbol(targ)})",
                        "source_sentence": text,
                        "kernel_sentence_id": ks.id,
                    }
                    relations.append(rel_obj)
                    relations_by_verb[v_lemma].append(rel_obj)

    # --- Regla 4: Restricción Formal de Relaciones por Condiciones (<c_1, r, c_2> RESTRICTED BY [e]) ---
    restricted_tuples: List[Dict[str, Any]] = []
    seen_tuple_keys: Set[Tuple[str, str, str, str]] = set()

    for v_sym in verb_symbols:
        v_lemma = v_sym.lemma_name.strip().lower()
        # Buscar menciones de estados e ∈ E_LEL dentro de respuestas condicionales del símbolo verbo v
        # capturando también las entidades mencionadas para restringir prioritariamente las relaciones pertinentes
        mentioned_states: List[Tuple[str, str, int, Set[str]]] = []
        for br in v_sym.behavioral_responses:
            ks = br.kernel_sentence
            if ks is None or not ks.is_valid_nlp:
                continue
            text = ks.sentence_text.strip()
            cond_parts = _is_conditional_sentence(text)
            if cond_parts is None:
                continue
            cond_clause, action_clause = cond_parts
            cond_clause_low = cond_clause.lower()

            cond_subjs, _, cond_objs = _extract_svo_all(cond_clause)
            act_subjs, _, act_objs = _extract_svo_all(action_clause)
            mentioned_entities: Set[str] = set(cond_subjs + cond_objs + act_subjs + act_objs)

            for st_lemma in state_by_lemma:
                if st_lemma in cond_clause_low:
                    mentioned_states.append((st_lemma, text, ks.id, mentioned_entities))

        # Restringir prioritariamente relaciones que compartan origen/destino con entidades mencionadas
        # (fallback a todas las relaciones de v solo si no hay coincidencia explícita)
        verb_rels = relations_by_verb.get(v_lemma, [])
        for st_lemma, cond_source, cond_ks_id, mentioned_entities in mentioned_states:
            pred_id = state_by_lemma[st_lemma]["predicate_id"]
            matched_rels = [
                rel
                for rel in verb_rels
                if rel["origin"] in mentioned_entities or rel["target"] in mentioned_entities
            ]
            target_rels = matched_rels if matched_rels else verb_rels

            for rel in target_rels:
                t_key = (rel["origin"], v_lemma, rel["target"], st_lemma)
                if t_key in seen_tuple_keys:
                    continue
                seen_tuple_keys.add(t_key)
                restricted_tuples.append(
                    {
                        "origin": rel["origin"],
                        "relation": v_lemma,
                        "target": rel["target"],
                        "condition_state": st_lemma,
                        "predicate_id": pred_id,
                        "formal_tuple": (
                            f"<{_title_symbol(rel['origin'])}, {_title_symbol(v_lemma)}, "
                            f"{_title_symbol(rel['target'])}> RESTRICTED BY [{_title_symbol(st_lemma)}]"
                        ),
                        "fol_notation": (
                            f"<{_sanitize_identifier(rel['origin'])}, {_sanitize_identifier(v_lemma)}, "
                            f"{_sanitize_identifier(rel['target'])}> | {pred_id}"
                        ),
                        "condition_source_sentence": cond_source,
                        "kernel_sentence_id": cond_ks_id,
                    }
                )

    return {
        "concepts": concepts,
        "relations": relations,
        "conditions": conditions,
        "restricted_tuples": restricted_tuples,
    }


def generate_plantuml_diagram(
    db: Session,
    project_id: Optional[int] = None,
    enforce_strict: bool = False,
) -> str:
    """
    Genera código PlantUML fiel a la Sección 5:
    - Conceptos C = S_LEL ∪ O_LEL como clases (<<Sujeto>>, <<Objeto>>)
    - Estados E_LEL como clases de condición (<<Estado>>) con su predicado verificable
    - Verbos V_LEL como flechas dirigidas entre conceptos, anotadas con [Estado] cuando aplica Regla 4
    """
    symbols = _query_lel_symbols(db, project_id=project_id)
    if not symbols:
        raise ValueError(
            "Violación de pipeline estricto: No se puede generar diagrama PlantUML sin símbolos en el LEL."
        )

    if enforce_strict:
        audit = verify_lel_guidelines(db, project_id=project_id)
        if not audit["is_valid"] or len(audit["wsd_warnings"]) > 0:
            raise StrictModeBlockedError(
                "Modo estricto activo: resuelve las violaciones de Guidelines y/o alertas de polisemia WSD en el LEL (Paso 2) antes de generar PlantUML.",
                guidelines_audit=audit,
            )

    formal_model = _extract_formal_model(db, symbols)

    rendered_concepts = [
        {
            "lemma_name": c["lemma"],
            "safe_id": c["id"],
            "stereotype": c["category"],
            "short_notion": (c["notion"] or "").replace('"', "'"),
        }
        for c in formal_model["concepts"]
    ]

    rendered_states = [
        {
            "lemma_name": cond["state"],
            "safe_id": _sanitize_identifier(cond["state"]),
            "predicate": cond["verification"].replace('"', "'"),
        }
        for cond in formal_model["conditions"]
    ]

    # Mapear restricciones (origin, relation, target) -> [estados]
    restrictions_map: Dict[Tuple[str, str, str], List[str]] = {}
    for rt in formal_model["restricted_tuples"]:
        key = (rt["origin"], rt["relation"], rt["target"])
        restrictions_map.setdefault(key, []).append(rt["condition_state"])

    seen_edges: Set[str] = set()
    edges: List[str] = []
    concept_ids = {c["lemma"] for c in formal_model["concepts"]}

    for rel in formal_model["relations"]:
        if rel["origin"] not in concept_ids or rel["target"] not in concept_ids:
            continue
        orig_id = _sanitize_identifier(rel["origin"])
        targ_id = _sanitize_identifier(rel["target"])
        states = restrictions_map.get((rel["origin"], rel["relation"], rel["target"]), [])
        guard = f" [{', '.join(states)}]" if states else ""
        edge = f"{orig_id} --> {targ_id} : {rel['relation']}{guard}"
        if edge not in seen_edges:
            seen_edges.add(edge)
            edges.append(edge)
        for st in states:
            st_edge = f"{_sanitize_identifier(st)} ..> {targ_id} : restricts {rel['relation']}"
            if st_edge not in seen_edges:
                seen_edges.add(st_edge)
                edges.append(st_edge)

    return PLANTUML_TEMPLATE.render(
        concepts=rendered_concepts,
        states=rendered_states,
        edges=edges,
    ).strip()


def generate_formal_knowledge_base(
    db: Session,
    project_id: Optional[int] = None,
    enforce_strict: bool = False,
) -> Dict[str, Any]:
    """
    Paso 3 del Pipeline Estricto: Genera la Base de Conocimiento Formal (Reglas 1–4: C, R, P
    y tuplas restringidas <c_1, r, c_2> RESTRICTED BY [Estado]), hechos, reglas de producción,
    auditoría de las 6 Guidelines + WSD y diagrama PlantUML EXCLUSIVAMENTE desde el LEL validado.
    """
    symbols = _query_lel_symbols(db, project_id=project_id)
    if not symbols:
        raise ValueError(
            "Violación de pipeline estricto: No existen símbolos en el LEL para generar la Base de Conocimiento Formal."
        )

    audit = verify_lel_guidelines(db, project_id=project_id)
    if enforce_strict and (not audit["is_valid"] or len(audit["wsd_warnings"]) > 0):
        raise StrictModeBlockedError(
            "Modo estricto activo: corrige las violaciones de Guidelines y/o desambigua los símbolos polisémicos en el LEL (Paso 2) antes de generar la Base de Conocimiento Formal.",
            guidelines_audit=audit,
        )

    facts: List[str] = []
    for sym in symbols:
        cat_pred = _sanitize_identifier(sym.category.value)
        sym_id = _sanitize_identifier(sym.lemma_name)
        facts.append(f"{cat_pred}({sym_id}).")

    rules: List[Dict[str, Any]] = []
    seen_ks_ids: Set[int] = set()

    for sym in symbols:
        for br in sym.behavioral_responses:
            ks = br.kernel_sentence
            if ks is None or not ks.is_valid_nlp or ks.id in seen_ks_ids:
                continue
            seen_ks_ids.add(ks.id)

            text = ks.sentence_text.strip()
            cond_parts = _is_conditional_sentence(text)

            if cond_parts is not None:
                cond_clause, action_clause = cond_parts
                act_subj, act_verb, act_objs = _extract_svo_from_simple_clause(action_clause)

                referenced_state = None
                for s in symbols:
                    if s.category == LELCategory.ESTADO and s.lemma_name.lower() in cond_clause.lower():
                        referenced_state = _sanitize_identifier(s.lemma_name)
                        break
                if referenced_state is None:
                    referenced_state = _sanitize_identifier(cond_clause)

                subj_id = _sanitize_identifier(act_subj or "actor")
                verb_id = _sanitize_identifier(act_verb or "accion")
                obj_id = _sanitize_identifier(act_objs[0] if act_objs else "objeto")

                formal_expr = f"SI estado({referenced_state}) ENTONCES {verb_id}({subj_id}, {obj_id})"
                rules.append(
                    {
                        "kernel_sentence_id": ks.id,
                        "type": "conditional_rule",
                        "condition": f"estado({referenced_state})",
                        "consequence": f"{verb_id}({subj_id}, {obj_id})",
                        "formal_expression": formal_expr,
                        "source_sentence": text,
                    }
                )
            else:
                subj, verb, objs = _extract_svo_from_simple_clause(text)
                subj_id = _sanitize_identifier(subj or "actor")
                verb_id = _sanitize_identifier(verb or "accion")
                obj_id = _sanitize_identifier(objs[0] if objs else "objeto")

                formal_expr = f"{verb_id}({subj_id}, {obj_id})"
                rules.append(
                    {
                        "kernel_sentence_id": ks.id,
                        "type": "declarative_assertion",
                        "condition": None,
                        "consequence": formal_expr,
                        "formal_expression": formal_expr,
                        "source_sentence": text,
                    }
                )

    formal_model = _extract_formal_model(db, symbols)
    plantuml = generate_plantuml_diagram(db, project_id=project_id, enforce_strict=False)

    # Persistir reglas formales y snapshot completo
    for rule_data in rules:
        existing_rule = (
            db.query(FormalRuleRecord)
            .filter(
                FormalRuleRecord.kernel_sentence_id == rule_data["kernel_sentence_id"],
                FormalRuleRecord.formal_expression == rule_data["formal_expression"],
            )
            .first()
        )
        if existing_rule is None:
            db.add(
                FormalRuleRecord(
                    kernel_sentence_id=rule_data["kernel_sentence_id"],
                    rule_type=rule_data["type"],
                    condition_expr=rule_data["condition"],
                    consequence_expr=rule_data["consequence"],
                    formal_expression=rule_data["formal_expression"],
                )
            )

    snapshot = FormalKnowledgeSnapshot(
        project_id=project_id,
        facts_json=json.dumps(facts, ensure_ascii=False),
        formal_model_json=json.dumps(formal_model, ensure_ascii=False),
        guidelines_valid=audit["is_valid"],
        guidelines_audit_json=json.dumps(audit, ensure_ascii=False),
        plantuml_code=plantuml,
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)

    return {
        "snapshot_id": snapshot.id,
        "project_id": project_id,
        "facts": facts,
        "rules": rules,
        "formal_model": formal_model,
        "guidelines_audit": audit,
        "plantuml": plantuml,
    }
