import json
import os
import re
from typing import Any, Dict, List, Optional
import requests

from app.services.nlp_validator import validate_kernel_sentence

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
SUPPORTED_MODELS = ("llama3.1", "qwen2.5")

KS_EXTRACTION_PROMPT_TEMPLATE = """Eres un asistente experto en Ingeniería de Requerimientos.
Tu tarea es transformar el siguiente texto de conocimiento del dominio en una lista de Kernel Sentences (Oraciones Nucleares) puras.

Reglas obligatorias para cada Kernel Sentence:
1. Estructura sintáctica unívoca: Sujeto explícito + Verbo único conjugado + Objeto/Complemento (S + V + O).
2. Oración declarativa, afirmativa y en voz activa (sin voz pasiva perifrástica ni pasiva refleja 'se ...', sin interrogativas ni exclamativas).
3. Sin verbos modales de incertidumbre (podría, debería, puede, debe, debe ser capaz de, parece).
4. Negación restringida (Guideline 5): usar 'no' únicamente para invertir una condición o expresar una prohibición categórica explícita.
5. Coordinación restringida (Guideline 6): permitir 'y' únicamente para dos sujetos o dos objetos que comparten exactamente la misma acción; nunca coordinar múltiples verbos.

Procedimiento de reescritura obligatorio (4 pasos):
- Paso 1 (Coordinaciones 'y'/'o'): Divide oraciones con múltiples verbos en N oraciones atómicas propagando el sujeto.
- Paso 2 (Voz pasiva → activa): Convierte construcciones pasivas a voz activa solo si el agente está en el texto; NO inventes agentes inexistentes.
- Paso 3 (Condicionales): Normaliza toda condición estrictamente a: "Si [condición nuclear] entonces [acción nuclear]."
- Paso 4 (Negaciones): Reescribe negaciones vagas como condicionales explícitas (ej. "Si el cliente no está autorizado entonces el sistema bloquea la operación.").

Responde ÚNICAMENTE con un objeto JSON válido con la clave "kernel_sentences" que contenga una lista de strings.

Texto original:
\"\"\"{raw_text}\"\"\"
"""


def build_extraction_prompt(raw_text: str) -> str:
    """Construye el prompt exacto que se envía al modelo LLM local (Ollama)."""
    return KS_EXTRACTION_PROMPT_TEMPLATE.format(raw_text=raw_text.strip())


def call_ollama_json(
    prompt: str,
    model: str = DEFAULT_MODEL,
    url: str = OLLAMA_URL,
    timeout: int = 30,
) -> Dict[str, Any]:
    """
    Realiza una petición HTTP POST a Ollama local forzando salida en formato JSON.
    """
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
    }
    response = requests.post(url, json=payload, timeout=timeout)
    response.raise_for_status()
    data = response.json()

    raw_response = data.get("response", "{}")
    if isinstance(raw_response, dict):
        return raw_response
    return json.loads(raw_response)


def _extract_subject_prefix(clause: str) -> Optional[str]:
    """
    Extrae el sintagma nominal inicial (ej. 'El cliente', 'El agricultor', 'La cuenta')
    para propagarlo cuando una oración coordinada omite el sujeto en la segunda cláusula.
    """
    match = re.match(
        r"^((?:el|la|los|las|un|una|unos|unas)\s+[a-záéíóúñü]+)\s+",
        clause.strip(),
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(1)
    return None


def _split_verbal_coordinations(sentence: str) -> List[str]:
    """
    Divide coordinaciones (' y ', ' o ') solo cuando separan predicados/cláusulas
    (preservando 'y' entre dos objetos/sujetos simples bajo Guideline 6, y 'mayor o igual').
    """
    if re.search(r"\bmayor\s+o\s+igual\b|\bmenor\s+o\s+igual\b", sentence, flags=re.IGNORECASE):
        return [sentence]

    parts = re.split(r"\s+(?:y|o)\s+", sentence, flags=re.IGNORECASE)
    if len(parts) <= 1:
        return [sentence]

    # Si la segunda parte es una sola palabra nominal (ej. 'dinero y cheques'), mantenerla unida (Guideline 6)
    if len(parts) == 2 and len(parts[1].strip().split()) == 1:
        return [sentence]

    return parts


def extract_kernel_sentences_fallback(raw_text: str) -> List[str]:
    """
    Extractor determinístico de respaldo cuando Ollama no está disponible localmente.
    Divide oraciones compuestas ('y'/'o') y normaliza condicionales simples al formato Kernel Sentence.
    """
    if not raw_text or not raw_text.strip():
        return []

    results: List[str] = []
    raw_sentences = [
        s.strip()
        for s in re.split(r"[.;\n]+", raw_text.strip())
        if s.strip()
    ]

    for sent in raw_sentences:
        # Si ya tiene formato "Si ... entonces ..."
        if re.match(r"^si\s+.+\s+entonces\s+.+$", sent, flags=re.IGNORECASE):
            normalized = sent[0].upper() + sent[1:]
            if not normalized.endswith("."):
                normalized += "."
            results.append(normalized)
            continue

        # Separar coordinación verbal con " y " / " o " si corresponde
        parts = _split_verbal_coordinations(sent)
        inherited_subject = _extract_subject_prefix(parts[0]) if parts else None

        # Propagar objeto compartido hacia atrás cuando la 1ra cláusula es "<sujeto> <verbo>"
        # y la 2da cláusula es "<verbo> <objeto>" (ej. "El cliente deposita y retira fondos")
        if len(parts) == 2 and inherited_subject:
            first_rest = parts[0].strip()[len(inherited_subject):].strip().split()
            second_words = parts[1].strip().split()
            if len(first_rest) == 1 and len(second_words) >= 2 and not _extract_subject_prefix(parts[1]):
                shared_object = " ".join(second_words[1:])
                parts[0] = f"{parts[0].strip()} {shared_object}"

        for idx, part in enumerate(parts):
            clause = part.strip()
            if not clause:
                continue

            # Verificar si la cláusula contiene un condicional pospuesto ("<acción> si <condición>")
            cond_match = re.match(r"^(.+?)\s+si\s+(.+)$", clause, flags=re.IGNORECASE)
            if cond_match:
                action_part = cond_match.group(1).strip()
                cond_part = cond_match.group(2).strip()
                if idx > 0 and inherited_subject and not _extract_subject_prefix(action_part):
                    action_part = f"{inherited_subject} {action_part}"
                if inherited_subject and not _extract_subject_prefix(cond_part):
                    cond_part = f"{inherited_subject} {cond_part}"
                formatted = f"Si {cond_part} entonces {action_part}."
                results.append(formatted)
            else:
                if idx > 0 and inherited_subject and not _extract_subject_prefix(clause):
                    clause = f"{inherited_subject} {clause}"
                clause = clause[0].upper() + clause[1:]
                if not clause.endswith("."):
                    clause += "."
                results.append(clause)

    return results


def extract_kernel_sentences(
    raw_text: str,
    model: str = DEFAULT_MODEL,
    use_fallback_on_error: bool = True,
) -> List[str]:
    """
    Extrae Kernel Sentences candidatas a partir del texto del dominio usando Ollama (llama3.1 / qwen2.5)
    con salida forzada en JSON.
    """
    if not raw_text or not raw_text.strip():
        return []

    prompt = build_extraction_prompt(raw_text)
    try:
        parsed = call_ollama_json(prompt=prompt, model=model)
        sentences = parsed.get("kernel_sentences", [])
        if isinstance(sentences, list) and all(isinstance(s, str) for s in sentences):
            return [s.strip() for s in sentences if s.strip()]
    except (requests.RequestException, json.JSONDecodeError, KeyError, ValueError):
        if not use_fallback_on_error:
            raise

    return extract_kernel_sentences_fallback(raw_text)


def extract_and_validate_kernel_sentences(
    raw_text: str,
    model: str = DEFAULT_MODEL,
    use_fallback_on_error: bool = True,
) -> List[Dict[str, Any]]:
    """
    Paso 1 completo: Extrae Kernel Sentences candidatas desde el texto original y las valida
    sintácticamente con spaCy (nlp_validator.py).
    """
    candidates = extract_kernel_sentences(
        raw_text=raw_text,
        model=model,
        use_fallback_on_error=use_fallback_on_error,
    )
    validated_results: List[Dict[str, Any]] = []
    for sentence in candidates:
        validation = validate_kernel_sentence(sentence)
        validated_results.append(
            {
                "sentence_text": sentence,
                "is_valid_nlp": validation["is_valid"],
                "nlp_errors": validation["errors"],
                "rewriting_hints": validation.get("rewriting_hints", []),
            }
        )
    return validated_results
