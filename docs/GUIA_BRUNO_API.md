# Guía Detallada de Uso en Bruno (API Reference & Casos de Prueba)

Esta guía documenta las **18 peticiones** incluidas en la colección [`bruno/`](../bruno), cubriendo todo el **Strict Pipeline** (Conocimiento del Dominio → Oraciones Nucleares → LEL → Base de Conocimiento Formal Reglas 1–4), además de la reescritura iterativa, curación LEL/WSD, *Peer Review* colaborativo y evaluación **SUS**.

---

## 1. Configuración Inicial en Bruno

1. Levanta el servidor local (o con Docker `docker compose up -d --build`):
   ```bash
   .venv/bin/uvicorn app.main:app --reload
   ```
2. En **Bruno**, haz clic en **Open Collection** y selecciona la carpeta `bruno/` del proyecto.
3. Selecciona el entorno **`local`** (definido en [`bruno/environments/local.bru`](../bruno/environments/local.bru)):
   - `baseUrl`: `http://localhost:8000`
   - `requirementId`: `1`
   - `ksId`: `1`
   - `symbolId`: `1`
   - `projectId`: `1`

> **Nota:** También puedes importar [`docs/openapi.json`](./openapi.json) (22 rutas OpenAPI 3.1) en Bruno, Postman o Insomnia.

---

## 2. Catálogo de Endpoints y Ejemplos (`01` a `18`)

### `01 - Health Check` (`GET /health`)
Devuelve el estado de la API, las capacidades NLP reales (`nlp_mode: "full" | "degraded"`) y las delimitaciones del sistema:
```json
{
  "status": "ok",
  "nlp": {
    "spacy_model": "es_core_news_lg",
    "spacy_pipes": ["tok2vec", "morphologizer", "parser", "attribute_ruler", "lemmatizer", "ner"],
    "has_pos_and_dep": true,
    "wordnet_spa_available": true,
    "nlp_mode": "full"
  },
  "scope": {
    "language": "es",
    "architecture": "lightweight_spacy_nltk_plantuml",
    "llm_role": "optional_draft_assistant",
    "human_in_the_loop": true
  }
}
```

---

### `02 - Validar Kernel Sentence (NLP)` (`POST /kernel-sentences/validate`)
Evalúa las 4 características gramaticales, Guidelines 1, 3, 5, 6 y las reglas algorítmicas NLP 1–5 devolviendo `errors` y `rewriting_hints`:

- **Casos Válidos:**
  - Simple S+V+O: `{"sentence": "El agricultor riega los tomates."}`
  - Condicional canónica: `{"sentence": "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente."}`
  - Coordinación G6 (objetos compartidos): `{"sentence": "El cliente deposita dinero y cheques."}`
  - Negación G5 (inversión condicional): `{"sentence": "Si el cliente no está autorizado entonces el sistema bloquea la operación."}`
  - Estado verificable: `{"sentence": "El saldo es mayor o igual a cero."}`
- **Casos Inválidos (con pistas de reescritura Sec. 1.3):**
  1. Múltiples verbos (`multiple_verbs`): `{"sentence": "El cliente deposita dinero y calcula intereses para la cuenta."}`
  2. Voz pasiva perifrástica / refleja (`passive_voice`): `{"sentence": "La cuenta es abierta."}` o `{"sentence": "La cuenta se abre."}`
  3. Verbo modal (`modal_verb`): `{"sentence": "El cliente podría retirar dinero."}` o `{"sentence": "El cliente debe ser capaz de operar."}`
  4. Falta de sujeto explícito (`missing_explicit_subject`): `{"sentence": "Se riega los tomates."}`
  5. Negación vaga (`vague_negation`): `{"sentence": "El cliente no autorizado no podrá operar."}`
  6. Sin objeto S+V+O (`missing_object`): `{"sentence": "El cliente duerme."}`
  7. No declarativa (`non_declarative`): `{"sentence": "¿El cliente abre una cuenta?"}`

---

### `03 - Crear Requerimiento y Extraer KS` (`POST /requirements`)
- **Cuerpo JSON:**
  ```json
  {
    "source": "Manual Bancario",
    "original_text": "El cliente abre una cuenta. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
    "model": "llama3.1",
    "auto_approve_valid": false
  }
  ```
- **Nota:** Si se vincula a un `project_id` con `strict_mode: true`, el servidor deshabilita `auto_approve_valid` para exigir revisión humana.

### `04 - Listar Requerimientos y KS` (`GET /requirements`)
Lista todos los requerimientos registrados con sus `kernel_sentences`, `nlp_errors`, `rewriting_hints` y `review_status`.

### `05 - Aprobar Kernel Sentence (Analista)` (`POST /kernel-sentences/{{ksId}}/approve`)
Aprueba una KS válida (`is_valid_nlp: true`). Si falló el filtro NLP, devuelve `400 Bad Request`.

### `06 - Construir LEL desde KS Aprobadas` (`POST /lel/build`)
Construye símbolos (`Sujeto`, `Objeto`, `Verbo`, `Estado`) y sus `Respuestas Comportamentales` (*Guideline 1*) desde KS validadas y aprobadas.

### `07 - Consultar Símbolos LEL, WSD y Similitud LSA` (`GET /lel`)
Devuelve todos los símbolos enriquecidos con `guiding_questions` (Tabla 2.2), diagnóstico de polisemia `wsd` (Regla NLP 6) y pares similares `lsa_similar_pairs` (`gensim`).

### `08 - Auditar Directrices del LEL (Guidelines 1–6 + WSD)` (`GET /formal/audit`)
Verifica el cumplimiento formal de las **6 Guidelines** y reporta alertas WSD pendientes:
```json
{
  "is_valid": true,
  "violations": [],
  "wsd_warnings": [],
  "audited_guidelines": [
    "Guideline 1", "Guideline 2", "Guideline 3",
    "Guideline 4", "Guideline 5", "Guideline 6"
  ],
  "checked_symbols": 4,
  "checked_responses": 6
}
```

### `09 - Generar Base de Conocimiento Formal (Reglas 1–4)` (`GET /formal/knowledge-base`)
Devuelve `formal_model` (Reglas 1–4 de la Sección 5.1), `facts`, `rules`, `guidelines_audit`, `snapshot_id` y `plantuml`:
```json
{
  "snapshot_id": 1,
  "formal_model": {
    "concepts": [{"id": "cliente", "lemma": "cliente", "display_name": "Cliente", "category": "Sujeto"}],
    "relations": [{"origin": "cliente", "relation": "retirar", "target": "cuenta", "arrow_notation": "(Cliente) —Retirar→ (Cuenta)"}],
    "conditions": [{"state": "saldo positivo", "predicate_id": "P_saldo_positivo", "formal_definition": "P_Saldo positivo ⇔ (El saldo es mayor o igual a cero)"}],
    "restricted_tuples": [
      {
        "formal_tuple": "<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]",
        "fol_notation": "<cliente, retirar, cuenta> | P_saldo_positivo"
      }
    ]
  },
  "guidelines_audit": {"is_valid": true, "violations": []},
  "plantuml": "@startuml\n...\ncliente --> cuenta : retirar [saldo positivo]\n@enduml"
}
```

### `10 - Obtener Diagrama PlantUML` (`GET /formal/plantuml`)
Devuelve el bloque `@startuml ... @enduml` con conceptos (`<<Sujeto>>`/`<<Objeto>>`), relaciones dirigidas y guardas de restricción `[Estado]`.

---

## 3. Endpoints de Reescritura, Curación LEL/WSD, Colaboración y SUS (`11` a `18`)

### `11 - Reescribir y Revalidar KS` (`PATCH /kernel-sentences/{{ksId}}`)
Permite corregir una KS rechazada (p. ej. pasar `"La cuenta es abierta."` → `"El cliente abre una cuenta."`) y re-ejecuta automáticamente el filtro NLP.

### `12 - Curar Símbolo LEL Manual` (`POST /lel/symbols`)
Crea un símbolo curado validando todas sus `behavioral_responses` contra Guideline 1 (rechaza con `400` cualquier respuesta que no sea una Oración Nuclear válida).

### `13 - Peer Review sobre Kernel Sentence` (`POST /kernel-sentences/{{ksId}}/reviews`)
Registra comentarios y decisiones de pares (`comment` | `request_changes` | `approve`). El árbitro NLP bloquea `approve` si `is_valid_nlp` es `false`.

### `14 - Registrar Evaluación SUS` (`POST /sus`)
Envía un vector de 10 puntuaciones Likert (`1..5`), calcula el puntaje normalizado Brooke (1996) y devuelve la clasificación normativa McLellan et al. (2012).

### `15 - Resumen y Benchmark SUS` (`GET /sus/summary`)
Devuelve cantidad de evaluaciones, promedio acumulado, grado global y comparativa frente al benchmark empírico del documento (`88.5 / 100 — Excelente`).

### `16 - Crear Proyecto y Alcance de Dominio (Rol Admin)` (`POST /projects`)
Define alcance del dominio, exclusiones, `lsa_threshold` y `strict_mode`. Requiere cabecera `X-User-Role: admin` (o `X-User-Id` de un usuario con rol `admin`; devuelve `403` para `analyst`).

### `17 - Preguntas Guía del LEL (Tabla 2.2)` (`GET /lel/guiding-questions`)
Devuelve las 8 preguntas guía oficiales (Noción y Respuestas Comportamentales) para `Sujeto`, `Objeto`, `Verbo` y `Estado`.

### `18 - Editar Noción y Confirmar Desambiguación WSD` (`PATCH /lel/symbols/{{symbolId}}`)
Permite actualizar `notion`, reclasificar `category` y confirmar la acepción de WordNet (`selected_sense`, `is_disambiguated: true`), resolviendo alertas de la Regla NLP 6.
