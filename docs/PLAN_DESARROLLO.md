# Plan de Desarrollo Paso a Paso (Cumplimiento Total de Metodología y Delimitaciones)

Este plan organiza en **6 fases incrementales (Fase 0 a Fase 5)** todo el trabajo necesario para que el sistema implemente fielmente las 5 secciones del marco teórico y sus delimitaciones explícitas, manteniendo en todo momento los **27 tests de regresión actuales en verde** (TDD continuo).

---

## Mapa General de Fases

| Fase | Objetivo Principal | Secciones del Documento Cubiertas | Estado |
| :--- | :--- | :--- | :---: |
| **Fase 0** | Entorno NLP real y visibilidad de delimitaciones | Sec. 3.2 y Delimitaciones | **Completada** |
| **Fase 1** | Motor completo de Oraciones Nucleares, 4 pasos de reescritura, Reglas NLP 1–5 y Guidelines 5–6 | Sec. 1.2, 1.3, 2.3 (G5–G6), 3.3 | **Completada** |
| **Fase 2** | Curación LEL con Preguntas Guía, WSD (Regla NLP 6), Red Hipertextual y Auditoría G1–G6 | Sec. 2.1, 2.2, 2.3, 3.3 (R2, R3, R6) | **Completada** |
| **Fase 3** | Motor Formal de Extracción (Reglas 1–4), Tuplas Restringidas, PlantUML fiel y Caso Sec. 5.2 | Sec. 5.1 y 5.2 | **Completada** |
| **Fase 4** | Alcance del Dominio, Roles, *Peer Review* Colaborativo y Evaluación SUS | Sec. 4.1 y 4.2 | **Completada** |
| **Fase 5** | Sincronización OpenAPI, colección Bruno y verificación integral (pytest + Vitest + Docker) | Transversal | **Completada** |

---

## Fase 0: Entorno NLP Real y Visibilidad de Delimitaciones

**Objetivo:** Eliminar los falsos positivos producidos por correr en modo degradado (`spacy.blank("es")` y sin `WordNet`) y hacer transparentes las delimitaciones del sistema en la API y la UI.

### Paso 0.1 — Instalación verificada de modelos lingüísticos
- Instalar en `.venv`:
  - `es_core_news_lg` (spaCy español).
  - `wordnet` y `omw-1.4` (NLTK WordNet multilingüe).
- En `Dockerfile`: eliminar `|| true` en las descargas de `es_core_news_lg` y `wordnet`/`omw-1.4` (o fallar explícitamente si `STRICT_NLP_BUILD=true`), garantizando que las imágenes de producción nunca arranquen sin parser real.

### Paso 0.2 — Diagnóstico NLP en `/health` y UI
- **Backend (`app/services/nlp_validator.py`, `app/main.py`):**
  - Añadir función `get_nlp_capabilities()` que devuelva: `spacy_model`, `has_pos_and_dep`, `wordnet_spa_available`, `nlp_mode` (`"full"` | `"degraded"`).
  - Enriquecer `GET /health` manteniendo `"status": "ok"` (retrocompatible) e incluyendo `"nlp": {...}` y `"scope": {"language": "es", "llm_role": "optional_assistant"}`.
- **Frontend (`frontend/src/App.vue`, `Stage0DomainView.vue`):**
  - Mostrar badge de estado NLP (`spaCy es_core_news_lg + WordNet` vs. `Modo Degradado`).
  - Mostrar un panel compacto de **Delimitaciones del Sistema** (solo lenguaje del dominio en español, filtro NLP bloqueante, LLM solo como borrador).

### Criterio de Aceptación (Fase 0)
- [x] `GET /health` reporta `nlp_mode: "full"` con `has_pos_and_dep: true` y `wordnet_spa_available: true`.
- [x] `.venv/bin/pytest -v` pasa al 100% ejecutando el parser real de `es_core_news_lg`.

---

## Fase 1: Motor Lingüístico Completo (Oraciones Nucleares, Reescritura y Reglas NLP 1–5)

**Objetivo:** Completar las 4 características gramaticales, el procedimiento de reescritura de 4 pasos (Sec. 1.3), la edición iterativa de KS rechazadas, la **Regla NLP 5 / Guideline 5 (negaciones)** y la **Guideline 6 (coordinación `"y"` restringida)**.

### Paso 1.1 — Completar `app/services/nlp_validator.py`
- **Verbo único y presencia de verbo:** Rechazar `verb_count == 0` con `missing_verb` también en oraciones no condicionales (actualmente solo valida `verb_count > 1`).
- **Estructura `S + V + O`:** Verificar presencia de complemento/objeto (`obj`, `iobj`, `obl` o atributo/predicativo en descripciones de `Estado`); emitir `missing_object` si la oración es un fragmento incompleto sin objeto.
- **Voz pasiva completa:** Detectar **pasiva refleja interna** (p. ej. *"La cuenta se abre."*, `se` con dependencia `expl:pass` o patrón `<NP> se <VERB>`), además de `auxpass` y `ser + participio`.
- **Declarativa estricta:** Rechazar oraciones interrogativas (`¿`, `?`), exclamativas (`¡`, `!`) e imperativas (`Mood=Imp`) con `non_declarative`.
- **Modales completos (Regla NLP 4):** Añadir `debe`, `deben`, `deberá`, `deberán`, `debe ser capaz de`, `tendría que` tanto por lema como por forma superficial; devolver pista de reformulación hacia `"Si [condición] entonces [acción]"`.
- **Negaciones rigurosas (Regla NLP 5 / Guideline 5):**
  - Detectar tokens con dependencia `neg` (`"no"`, `"nunca"`).
  - Permitir `"no"` **únicamente** cuando: (a) aparece en la subcláusula condicional `"Si ... no ... entonces ..."` invirtiendo una condición, o (b) expresa una prohibición funcional categórica explícita (`no abre`, `no permite`, `no transfiere`, `no autoriza`, `no está permitido`).
  - Rechazar negaciones vagas o doblemente negadas con `vague_negation` (p. ej. *"El cliente no autorizado no podrá operar"*).
- **Coordinación restringida con `"y"` (Guideline 6):**
  - Con dependency parser real, permitir `"y"` si coordina dos sujetos (`conj` de `nsubj`) o dos objetos (`conj` de `obj`/`obl`) bajo un **único verbo finito** (p. ej. *"El cliente deposita dinero y cheques."*).
  - Rechazar coordinaciones de verbos/predicados con `"y"` u `"o"` (`multiple_verbs`).
  - Corregir el fallback para que no bloquee erróneamente `"y"` entre sustantivos.
- **Guías de reescritura (`rewriting_hints`):** Retornar en `validate_kernel_sentence()` sugerencias concretas mapeadas a los 4 pasos de la Sección 1.3 para cada código de error detectado.

### Paso 1.2 — Mejorar extractor y reescritura (`app/services/llm_extractor.py`)
- Actualizar `KS_EXTRACTION_PROMPT_TEMPLATE` incorporando explícitamente los **4 pasos de reescritura** (descomposición `"y"`/`"o"`, pasiva→activa sin inventar agentes, condicionales `"Si... entonces"`, y negaciones → restricciones afirmativas/condicionales).
- En `extract_kernel_sentences_fallback()`: soportar descomposición de `" o "` entre verbos/predicados y preservar `"y"` cuando coordina objetos simples.

### Paso 1.3 — Ciclo de reescritura iterativa de KS (Backend + Frontend)
- **Backend (`app/main.py`):**
  - Añadir `PATCH /kernel-sentences/{ks_id}`: permite editar `sentence_text`, re-ejecuta `validate_kernel_sentence()`, actualiza `is_valid_nlp`, `nlp_errors`, `rewriting_hints` y resetea `is_approved_analyst = False`.
- **Frontend (`Stage1KernelSentencesView.vue`, `pipelineApi.ts`, `pipelineStore.ts`):**
  - Mostrar los nuevos códigos de error (`missing_verb`, `missing_object`, `non_declarative`, `vague_negation`) y sus `rewriting_hints` accionables.
  - Habilitar botón **"Editar y Revalidar"** sobre cualquier KS (especialmente las bloqueadas por NLP) para que el analista pueda reescribirla in-situ hasta superar el árbitro NLP.

### Criterio de Aceptación (Fase 1)
- [x] Todos los ejemplos válidos e inválidos de las Secciones 1.2 y 1.3 pasan sus tests parametrizados en `tests/test_pipeline.py` y `tests/test_methodology_compliance.py`.
- [x] Una KS rechazada por voz pasiva (*"La cuenta es abierta."*) puede reescribirse desde la UI/API a *"El cliente abre una cuenta."* y aprobarse tras pasar NLP.

---

## Fase 2: Curación LEL, Preguntas Guía, WSD (Regla NLP 6) y Auditoría de las 6 Guidelines

**Objetivo:** Convertir el LEL de una vista pasiva autogenerada en un glosario trazable, curable por expertos con las preguntas guía de la Tabla 2.2, con detección de polisemia (WSD) y auditoría integral de Guidelines 1–6.

### Paso 2.1 — Regla NLP 6 (WSD / Desambiguación Lexical) y Guideline 6 en `app/services/lel_builder.py`
- Implementar `analyze_notion_wsd(lemma, notion)` con NLTK WordNet (`lang="spa"` / `omw-1.4`):
  - Extraer los `synsets` disponibles para el símbolo y términos clave de `notion`.
  - Si existen múltiples acepciones (`len(synsets) > 1`) y el analista aún no confirmó/desambiguó el sentido (`is_disambiguated = False`), devolver alerta `polysemy_warning` con las acepciones candidatas.
- En `_extract_svo_from_simple_clause()`: extraer **todos** los sujetos coordinados (`nsubj` + `conj`) y objetos coordinados (`obj`/`iobj`/`obl` + `conj`) cumpliendo Guideline 6.
- Soportar registro de respuestas comportamentales específicas de verificación sobre símbolos `Estado` (ej. *"El saldo es mayor o igual a cero."*).

### Paso 2.2 — CRUD de curación LEL (`app/models.py`, `app/main.py`)
- Añadir en `LELSymbol`: `is_disambiguated: bool = False`, `selected_sense: Optional[str] = None` (acepción confirmada).
- Añadir endpoints:
  - `POST /lel/symbols`: crear símbolo manualmente con categoría, `notion` y respuestas comportamentales validadas (Guideline 1 obligatoria).
  - `PATCH /lel/symbols/{symbol_id}`: editar `notion`, `category`, confirmar desambiguación WSD (`is_disambiguated`, `selected_sense`).
  - `POST /lel/symbols/{symbol_id}/responses`: vincular una nueva KS validada como respuesta comportamental de un símbolo específico (permite asociar p. ej. una condicional al verbo `Retirar` o una verificación cuantitativa al estado `Saldo positivo`).
  - `DELETE /lel/symbols/{symbol_id}`: eliminar símbolo huérfano/redundante tras revisión LSA.

### Paso 2.3 — Auditoría completa de las 6 Guidelines (`app/services/formal_rules.py`)
- Actualizar `verify_lel_guidelines()` para auditar:
  1. **Guideline 1:** Toda respuesta comportamental referencia una KS con `is_valid_nlp = True`.
  2. **Guideline 2 (Regla NLP 2):** Extraer **todos** los lemas `NOUN`, `PROPN` y `VERB` vía spaCy en cada respuesta comportamental y reportar cualquier lema ausente en `lel_symbols`.
  3. **Guideline 3 (Regla NLP 3):** Verificar formato `"Si [condición] entonces [acción]"`, alertar conectores condicionales no normalizados (`cuando`, `siempre que`, `en caso de que`) y verificar uso apropiado en símbolos `Verbo`.
  4. **Guideline 4 (Regla NLP 3):** Verificar mediante análisis de la subcláusula condicional que referencie un símbolo registrado en `E_LEL` (`Estado`).
  5. **Guideline 5 (Regla NLP 5):** Verificar que cualquier negación (`neg`) cumpla restricción de inversión condicional o prohibición categórica.
  6. **Guideline 6:** Verificar que cualquier coordinación `"y"` en respuestas comportamentales una únicamente sujetos u objetos que comparten un único verbo.
  7. **WSD (Regla NLP 6):** Reportar alertas de polisemia pendientes en símbolos con `is_disambiguated == False` y `len(synsets) > 1`.

### Paso 2.4 — UI interactiva del LEL (`Stage2LELExplorerView.vue`)
- Mostrar las **8 preguntas guía de la Tabla 2.2** contextualizadas por categoría al crear/editar un símbolo.
- Renderizar cada término encontrado en las Respuestas Comportamentales como **hipervínculo navegable** hacia su símbolo LEL (resaltando en rojo términos sin definir — red hipertextual cerrada de Guideline 2).
- Panel de alertas WSD con selector de acepciones de WordNet y botón de confirmar desambiguación.

### Criterio de Aceptación (Fase 2)
- [x] `GET /formal/audit` evalúa y reporta explícitamente Guidelines 1 a 6 + alertas WSD.
- [x] Desde la UI/API se puede construir el glosario exacto de la Tabla 5.2 (`Cliente`, `Cuenta`, `Retirar`, `Saldo positivo`) con sus nociones y respuestas comportamentales propias.

---

## Fase 3: Motor Formal de Extracción (Reglas 1–4), Tuplas Restringidas y PlantUML Fiel

**Objetivo:** Alinear `app/services/formal_rules.py` con la formalización matemática exacta de la Sección 5.1 y reproducir paso a paso el caso práctico bancario de la Sección 5.2.

### Paso 3.1 — Implementación estricta de las Reglas 1 a 4 (`app/services/formal_rules.py`)
Mantener `facts` y `rules` para compatibilidad con tests existentes y añadir la estructura formal de la Sección 5:
- **Regla 1 (`concepts` — $C = S_{LEL} \cup O_{LEL}$):**
  - Extraer conjunto `concepts` exclusivamente de los símbolos `Sujeto` y `Objeto`.
- **Regla 2 (`relations` — $R \subseteq C \times C$):**
  - Por cada símbolo $v \in V_{LEL}$, inspeccionar las respuestas comportamentales donde aparece la acción verbal $v$ (en el propio verbo o en los sujetos/objetos vinculados).
  - Extraer relaciones dirigidas `r(c_1, c_2)` conectando el concepto origen $c_1 \in C$ (sujeto) con los conceptos destino $c_2 \in C$ (sin descartar complementos oblicuos como *"de la cuenta"* en *"El cliente retira dinero de la cuenta"* → `(Cliente) —Retirar→ (Cuenta)`).
- **Regla 3 (`conditions` — $P$):**
  - Por cada símbolo $e \in E_{LEL}$, derivar $P_e \in P$ incluyendo su expresión verificable extraída de la respuesta comportamental del estado (ej. `P_Saldo positivo ⇔ (Saldo ≥ 0)`).
- **Regla 4 (`restricted_tuples` — `<c_1, r, c_2> RESTRICTED BY [e]`):**
  - Recorrer las respuestas comportamentales **por cada símbolo `Verbo` $v \in V_{LEL}$** (sin perder la asociación al deduplicar KS).
  - Si alguna respuesta comportamental de $v$ contiene una condicional cuyo antecedente menciona un estado $e \in E_{LEL}$, restringir formalmente las relaciones $r(c_1, c_2)$ derivadas de $v$:
    ```json
    {
      "origin": "cliente",
      "relation": "retirar",
      "target": "cuenta",
      "condition_state": "saldo positivo",
      "formal_tuple": "<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]",
      "fol_notation": "<cliente, retirar, cuenta> | P_saldo_positivo"
    }
    ```
- Persistir la salida estructurada en `FormalKnowledgeSnapshot` (añadiendo columna `formal_model_json` o tabla `formal_tuples`).

### Paso 3.2 — PlantUML fiel al Grafo de Conocimiento Formal
- Actualizar `generate_plantuml_diagram()` en `app/services/formal_rules.py`:
  - Renderizar únicamente los **Conceptos ($C$)** como clases/entidades (`<<Sujeto>>` / `<<Objeto>>`).
  - Renderizar las **Relaciones ($R$)** como flechas dirigidas `c_1 --> c_2 : verbo`.
  - Cuando exista restricción (Regla 4), anotar la guarda de **Estado ($P_e$)** directamente sobre la relación: `cliente --> cuenta : retirar [saldo positivo]` (y nota opcional con $P_e$).

### Paso 3.3 — Preset, UI y Test E2E del Caso Bancario Completo (Sección 5.2)
- **Tests (`tests/test_formal_rules.py` y `tests/test_pipeline.py`):**
  - Añadir test canónico con los 4 símbolos exactos de la Sección 5.2 (`Cliente`, `Cuenta`, `Retirar`, `Saldo positivo`) verificando:
    1. `C = {"cliente", "cuenta"}` (o subconjunto exacto).
    2. Relación `(cliente) --retirar--> (cuenta)`.
    3. Condición `P_saldo_positivo` vinculada a `"El saldo es mayor o igual a cero."`.
    4. Tupla restringida `<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]`.
- **Frontend (`Stage3FormalKBView.vue`):**
  - Mostrar pestañas/bloques claros: **Auditoría Guidelines 1–6**, **Conjuntos Formales ($C, R, P$) y Tuplas Restringidas (Reglas 1–4)** y **PlantUML actualizado**.

### Criterio de Aceptación (Fase 3)
- [x] El caso práctico de la Sección 5.2 reproduce exactamente los 4 pasos y la tupla `<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]`.
- [x] El PlantUML generado muestra conceptos como nodos, verbos como aristas y estados como guardas `[Estado]`.

---

## Fase 4: Validación Colaborativa (Roles + Peer Review), Alcance del Dominio y Evaluación SUS

**Objetivo:** Implementar la dimensión sociotécnica y psicométrica descrita en la Sección 4 del documento.

### Paso 4.1 — Modelos de Proyecto, Roles, *Peer Review* y SUS (`app/models.py`)
- `DomainProject`: `id`, `name`, `scope_description`, `out_of_scope`, `lsa_threshold`, `strict_mode`, `created_at`.
- `User`: `id`, `username`, `display_name`, `role` (`admin` | `analyst`).
- En `KernelSentence` y `LELSymbol`: `author_id`, `review_status` (`draft` | `nlp_blocked` | `in_review` | `changes_requested` | `approved`), `approved_by_id`.
- `ReviewComment`: `id`, `target_type` (`ks` | `lel`), `target_id`, `author_id`, `decision` (`comment` | `request_changes` | `approve`), `comment_text`, `created_at`.
- `SUSEvaluation`: `id`, `project_id`, `participant_name`, `participant_role`, `q1..q10` (enteros 1–5), `sus_score` (float 0–100), `grade` (`Excelente`, `Bueno`, `Aceptable`, etc.), `created_at`.

### Paso 4.2 — Endpoints de Colaboración y SUS (`app/main.py`)
- **Proyectos / Alcance:** `POST /projects`, `GET /projects`, `PATCH /projects/{id}/config` (solo rol `admin`).
- **Usuarios / Rol activo:** `POST /users`, `GET /users` (cabecera `X-User-Id` o selector simple local sin complejidad innecesaria de OAuth, manteniendo el enfoque 100% local).
- **Peer Review:**
  - `POST /kernel-sentences/{ks_id}/reviews` (comentar, solicitar cambios o aprobar como par).
  - `GET /kernel-sentences/{ks_id}/reviews`.
  - Aprobación final del glosario / cambio de configuración reservado al rol `admin`.
  - En modo `strict_mode=True`, ignorar/bloquear `auto_approve_valid=True`.
- **Evaluación SUS (Sec. 4.2):**
  - `POST /sus`: valida 10 respuestas en rango `[1..5]`, calcula:
    $$\text{SUS} = 2.5 \times \left(\sum_{i \in \{1,3,5,7,9\}} (x_i - 1) + \sum_{j \in \{2,4,6,8,10\}} (5 - x_j)\right)$$
    clasifica según McLellan et al. (2012) (`85–100 = Excelente`, `70–84.9 = Bueno`, `50–69.9 = Aceptable`, `<50 = Deficiente`) y persiste.
  - `GET /sus/summary`: devuelve número de participantes, promedio ponderado SUS, desviación, clasificación grupal e historial.

### Paso 4.3 — Vistas Colaborativas y Módulo SUS en Frontend
- Selector de proyecto y rol activo (`Administrador del Proyecto` vs. `Experto del Dominio / Analista`) en `App.vue`.
- Panel de comentarios y decisiones de *Peer Review* en `Stage1KernelSentencesView.vue` y `Stage2LELExplorerView.vue`.
- Nueva vista `Stage4SUSView.vue` (accesible desde la barra superior como **Evaluación SUS**) con los **10 ítems exactos del cuestionario**, cálculo en vivo, tabla de participantes y comparativa con la referencia empírica del método (`88.5 / 100 — Excelente`).

### Criterio de Aceptación (Fase 4)
- [x] Test unitario verifica la fórmula SUS con vectores extremos (todo 5/1 → 100, todo 1/5 → 0) y con el promedio de referencia (`88.5 → Excelente`).
- [x] Un usuario con rol `analyst` no puede modificar parámetros del proyecto reservados al `admin`; las revisiones de pares quedan trazadas.

---

## Fase 5: Cierre de Contratos, Bruno y Verificación Integral

**Objetivo:** Garantizar sincronización total entre código, contratos API, colección Bruno, tests y contenedores.

### Paso 5.1 — Contratos API y Colección Bruno
- Regenerar `docs/openapi.json` automáticamente desde `app.openapi()`.
- Actualizar `bruno/` con peticiones para: edición de KS (`PATCH`), curación LEL, auditoría G1–G6, extracción formal Reglas 1–4, *Peer Review* y evaluación SUS.
- Actualizar `docs/GUIA_BRUNO_API.md` con ejemplos de los nuevos endpoints.

### Paso 5.2 — Suite de Verificación Completa
- Backend: `.venv/bin/pytest -v` (todos los tests originales + nuevos de Fases 0–4 en verde).
- Frontend: `cd frontend && pnpm run test && pnpm run build` (TypeScript + Vitest + bundle Vite sin errores).
- Docker: verificar build de `Dockerfile` comprobando que `es_core_news_lg` y `wordnet`/`omw-1.4` quedan operativos dentro del contenedor.

---

## Resumen de Orden Recomendado de Ejecución

1. **Fase 0** (entorno NLP real + visibilidad de delimitaciones) — *desbloquea todo el análisis sintáctico/semántico real*.
2. **Fase 1** (oraciones nucleares completas + reescritura + Reglas NLP 1–5 + G5–G6).
3. **Fase 2** (curación LEL + preguntas guía + WSD Regla NLP 6 + auditoría G1–G6).
4. **Fase 3** (Reglas Formales 1–4 + `<c_1, r, c_2> RESTRICTED BY [Estado]` + PlantUML + caso bancario Sec. 5.2).
5. **Fase 4** (alcance del dominio + roles + *Peer Review* + módulo SUS).
6. **Fase 5** (OpenAPI + Bruno + verificación integral).
