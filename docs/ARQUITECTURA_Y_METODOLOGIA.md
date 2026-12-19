# Arquitectura, Metodología, Delimitaciones y Reglas Formales

Este documento establece la fundamentación teórica, la arquitectura técnica, las **delimitaciones explícitas** y las garantías metodológicas del sistema, en estricta consonancia con [`.antigravity/rules.md`](../.antigravity/rules.md) y el [Plan de Desarrollo Paso a Paso](./PLAN_DESARROLLO.md).

---

## 1. Fundamentación Teórica y Propósito

El sistema aborda el problema económico y técnico de los defectos tempranos en la especificación de requisitos en lenguaje natural (ambigüedad, vaguedad, imprecisión y generalidad; Berry et al., 2003), cuyo costo de corrección tardía escala hasta **200×** en etapas posteriores del ciclo de vida (Boehm, 1997).

Para tender un puente formal entre el lenguaje natural accesible para los *stakeholders* y la verificación/extracción automatizada de conocimiento (Pohl, 1993), el sistema integra cuatro pilares:

1. **Oraciones Nucleares (*Kernel Sentences*)** (Harris, 1957; Chomsky, 1975): estructura sintáctica atómica $S \to NP + VP$, $VP \to V + NP$.
2. **Léxico Extendido del Lenguaje (LEL)** (Leite & Franco, 1993; Cysneiros & Leite, 2001): captura del vocabulario del dominio bajo la premisa *"comprender el lenguaje de un problema sin preocuparse por el problema"*.
3. **Filtrado Algorítmico NLP y Validación Colaborativa** (Antonelli et al., 2021, 2022; Brooke, 1996; McLellan et al., 2012): revisión sintáctica/semántica automatizada combinada con *Peer Review* y evaluación de usabilidad **SUS**.
4. **Extracción Formal de Conocimiento (Reglas 1–4)** (Antonelli, Lezoche & Delle Ville): derivación determinista de Conceptos ($C$), Relaciones Dirigidas ($R$), Condiciones Lógicas ($P$) y tuplas restringidas `<c_1, r, c_2> RESTRICTED BY P_e`.

---

## 2. Alcance y Delimitaciones del Sistema

Para garantizar fidelidad metodológica, el sistema define de forma explícita sus fronteras operativas:

| Dimensión | Qué SÍ hace el sistema | Delimitación / Qué NO hace el sistema |
| :--- | :--- | :--- |
| **Nivel de abstracción** | Modela el lenguaje del dominio (símbolos LEL, relaciones y restricciones). | No introduce diseño técnico, arquitectura de software ni código fuente de la aplicación destino. |
| **Naturaleza del proceso** | **Semi-automatizado:** el filtro NLP actúa como árbitro sintáctico objetivo y bloqueante antes del consenso humano. | No sustituye a los expertos del dominio ni inventa información ausente (p. ej., ante voz pasiva sin agente como *"La cuenta es abierta"*, bloquea y exige que el analista recupere el agente). |
| **Motor NLP** | Arquitectura liviana Open Source en Python (`spaCy` `es_core_news_lg`, `NLTK WordNet/omw-1.4`, `gensim` LSA, `PlantUML`). | No utiliza motores pesados de investigación citados como estado del arte general (Stanford CoreNLP, SVM-Light-TK, SRL profundo). |
| **Rol del LLM local (Ollama)** | Extensión asistiva opcional (`llama3.1` / `qwen2.5`) para proponer borradores de descomposición y reescritura inicial. | El LLM **no valida ni aprueba** requisitos. Toda salida pasa por las reglas deterministas de NLP y aprobación humana. |
| **Idioma** | Diseñado y parametrizado para **español** (`es_core_news_lg` + `omw-1.4`). | No garantiza precisión morfosintáctica ni desambiguación semántica fuera del español. |
| **Visibilidad de modo degradado** | Reporta explícitamente el estado de `spaCy` y `WordNet` en `/health` y en la interfaz. | No oculta fallos de carga de modelos bajo resultados aparentemente válidos. |

---

## 3. Arquitectura del Pipeline Estricto (Strict Pipeline)

```mermaid
flowchart LR
    A["Paso 0: Entrada de Datos<br/>Alcance del Dominio + RawRequirement<br/>(Entrevistas, minutas, normas)"] --> B["Paso 1: Oraciones Nucleares (KS)<br/>Reescritura (4 pasos) + Filtro NLP (6 reglas)<br/>+ Revisión Colaborativa (Peer Review)"]
    B --> C["Paso 2: Formalización LEL<br/>Símbolos (Sujeto, Objeto, Verbo, Estado)<br/>Noción (WSD) + Respuestas (Guidelines 1–6) + LSA"]
    C --> D["Paso 3: Extracción Formal (Reglas 1–4)<br/>C, R, P, Tuplas Restringidas<br/>+ PlantUML + Evaluación SUS"]
```

### Garantías de Orden Estricto
1. **Paso 0 → Paso 1:** Ningún texto informal genera símbolos del LEL sin pasar primero por atomización en Oraciones Nucleares y evaluación algorítmica NLP.
2. **Paso 1 → Paso 2:** `build_lel_from_validated_ks` rechaza con `ValueError` (HTTP `400`) cualquier oración con `is_valid_nlp == False` o sin aprobación humana (`is_approved_analyst == False`). Toda Respuesta Comportamental en el LEL debe referenciar una KS validada (*Guideline 1*).
3. **Paso 2 → Paso 3:** La derivación formal (`generate_formal_knowledge_base`) y la generación `PlantUML` exigen un LEL construido y auditado.

---

## 4. Oraciones Nucleares y Procedimiento de Reescritura

### 4.1 Las 4 Características Gramaticales

| # | Característica | Regla Sintáctica | Justificación |
| :--- | :--- | :--- | :--- |
| 1 | **Estructura Sintáctica Unívoca** | `Sujeto + Verbo + Objeto` (`S + V + O`) con sujeto explícito (`nsubj`) y complemento/objeto explícito. | Identifica agente ejecutor, operación y entidad receptora sin ambigüedad de responsabilidad. |
| 2 | **Verbo Único** | Exactamente 1 verbo principal conjugado (finito) por cláusula (`verb_count == 1`). | Evita coordinaciones multiverbales que mezclan responsabilidades de distintas entidades. |
| 3 | **Voz Activa** | Prohibición de voz pasiva perifrástica (`ser` + participio, `auxpass`) y pasiva refleja/impersonal (`Se ...`, `... se <verbo>`). | Impide elidir al agente ejecutor de la acción. |
| 4 | **Declarativa y Afirmativa** | Sin verbos modales de incertidumbre (`podría`, `debería`, `puede`, `debe`, `parece`), sin interrogativas/exclamativas/imperativas, y negación restringida. | Elimina incertidumbre deontológica y confina `"no"` a prohibiciones categóricas o inversión de condición. |

### 4.2 Procedimiento Algorítmico de Reescritura en 4 Pasos
1. **Descomposición de Coordinaciones (`"y"`, `"o"`):** Dividir múltiples verbos/predicados en $N$ oraciones nucleares propagando sujeto/objeto (ej. *"El cliente deposita y retira fondos"* → *"El cliente deposita fondos."* + *"El cliente retira fondos."*).
2. **Reestructuración de Voz (Pasiva → Activa):** Detectar `ser + participio` o pasiva refleja, recuperar el agente (desde el complemento agente o consultando al experto del dominio) y ubicarlo como sujeto explícito.
3. **Normalización de Subordinaciones Condicionales:** Estandarizar a `"Si [condición] entonces [acción]"`, asegurando que tanto la condición como la acción sean oraciones nucleares válidas.
4. **Gestión de Negaciones e Inversiones:** Reemplazar negaciones vagas por restricciones afirmativas o condicionales explícitas (ej. *"El cliente no autorizado no podrá operar"* → *"Si el cliente no está autorizado entonces el sistema bloquea la operación."*).

---

## 5. Léxico Extendido del Lenguaje (LEL)

### 5.1 Categorías y Preguntas Guía (Denotación vs. Connotación)

| Categoría | Pregunta Guía: Noción (Denotación estática) | Pregunta Guía: Respuestas Comportamentales (Connotación dinámica) |
| :--- | :--- | :--- |
| **Sujeto** | ¿Quién es el agente o actor activo del dominio? | ¿Qué acciones realiza activamente dentro del sistema? |
| **Objeto** | ¿Qué es el elemento pasivo o instrumento operado? | ¿Qué acciones o transformaciones recibe de otros símbolos? |
| **Verbo** | ¿Qué objetivo o meta funcional persigue la acción? | ¿Cómo se alcanza empíricamente dicho objetivo o qué pasos se ejecutan? |
| **Estado** | ¿Qué situación o condición representa en el sistema? | ¿Cómo se verifica, comprueba o valida cuantitativamente dicha situación? |

### 5.2 Las 6 Directrices Normativas (*Guidelines 1–6*)

| Directriz | Regla Normativa | Estado Actual |
| :--- | :--- | :--- |
| **Guideline 1** | Toda Respuesta Comportamental se redacta exclusivamente mediante Oraciones Nucleares validadas. | Implementado |
| **Guideline 2** | Todo sujeto, verbo, objeto y estado usado en una Respuesta Comportamental debe existir como símbolo lematizado en el LEL (red hipertextual cerrada). | Implementado |
| **Guideline 3** | Las condiciones en respuestas comportamentales de símbolos tipo `Verbo` deben usar `"Si [condición] entonces [acción]"`. | Implementado |
| **Guideline 4** | La cláusula condicional `"Si..."` debe incluir obligatoriamente un símbolo registrado bajo la categoría `Estado` como oración nuclear. | Implementado |
| **Guideline 5** | La partícula negativa `"no"` se restringe exclusivamente a inversión sintáctica de una condición o prohibiciones categóricas explícitas. | Implementado |
| **Guideline 6** | La conjunción `"y"` se permite solo para consolidar dos sujetos o dos objetos que ejecutan o reciben exactamente la misma acción simultáneamente. | Implementado |

---

## 6. Las 6 Reglas Algorítmicas del Filtro NLP

| # | Regla del Filtro | Código de Error / Alerta | Lógica Algorítmica | Estado Actual |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Voz Activa, Sujeto Explícito y Verbo Único** | `multiple_verbs`, `missing_verb`, `passive_voice`, `missing_explicit_subject`, `missing_object`, `non_declarative` | Dependency Parser (`spaCy`): exige 1 verbo finito (`ROOT`), `nsubj` explícito, objeto/complemento S+V+O, y rechaza `auxpass`, `ser + participio` y pasiva refleja. | Implementado |
| 2 | **Existencia de Símbolos en el Diccionario (G2)** | `Guideline 2` (`verify_lel_guidelines`) | Extrae lemas de `NOUN`, `PROPN` y `VERB` en cada respuesta comportamental y verifica su existencia exacta en `lel_symbols`. | Implementado |
| 3 | **Validación de Estados en Condicionales (G3–G4)** | `non_canonical_conditional`, `Guideline 3`, `Guideline 4` | Aísla la subcláusula entre `"Si"` y `"entonces"` y verifica la presencia de un lema registrado en `E_LEL`. | Implementado |
| 4 | **Normalización de Verbos Modales** | `modal_verb` | Detecta modales (`podría`, `debería`, `puede`, `debe`, `parece`, `debe ser capaz de`) y orienta reformulación determinista `"Si... entonces"`. | Implementado |
| 5 | **Reescritura Rigurosa de Negaciones (G5)** | `vague_negation`, `Guideline 5` | Detecta negaciones (`"no"`, `"nunca"`): valida si invierte condición o expresa prohibición categórica; bloquea negaciones vagas. | Implementado |
| 6 | **Desambiguación Lexical — WSD (Noción)** | `wsd_warnings` (`analyze_notion_wsd`) | Consulta `WordNet` (`omw-1.4`) sobre términos de `Noción`; si detecta múltiples acepciones (`senses`), requiere clarificación de contexto por el analista. | Implementado |

---

## 7. Validación Colaborativa y Evaluación SUS

### 7.1 Roles y *Peer Review*
- **Administrador del Proyecto:** Define el alcance del dominio (`DomainProject`), configura parámetros del filtro NLP/LSA, supervisa la completitud del glosario y ejerce la aprobación final.
- **Expertos del Dominio / Analistas:** Aportan conocimiento del negocio, redactan/editan Kernel Sentences y símbolos del LEL y ejecutan revisiones entre pares (*Peer Review*) con comentarios y rechazos trazables.

### 7.2 Escala de Usabilidad del Sistema — SUS
Cuestionario psicométrico estandarizado de 10 ítems (Likert 1–5; Brooke, 1996) con cálculo automático:

$$\text{Puntaje SUS} = 2.5 \times \left(\sum_{i \in \{1,3,5,7,9\}} (x_i - 1) + \sum_{j \in \{2,4,6,8,10\}} (5 - x_j)\right)$$

Interpretación normativa según McLellan et al. (2012): **85–100 = Excelente** (referencia empírica del método: **88.5 / 100**).

---

## 8. Reglas Formales de Extracción de Conocimiento (Reglas 1–4)

Sea el vocabulario del LEL particionado en $S_{LEL}$ (Sujetos), $O_{LEL}$ (Objetos), $V_{LEL}$ (Verbos) y $E_{LEL}$ (Estados):

1. **Regla 1 — Extracción de Conceptos ($C$):**
   $$C = S_{LEL} \cup O_{LEL} \quad \mid \quad \forall s \in S_{LEL} \Rightarrow s \in C \;\land\; \forall o \in O_{LEL} \Rightarrow o \in C$$
2. **Regla 2 — Extracción de Relaciones Dirigidas ($R$):**
   $$\forall v \in V_{LEL} \Rightarrow \exists r \in R \subseteq C \times C \text{ tal que } r(c_1, c_2) \text{ con } c_1, c_2 \in C$$
3. **Regla 3 — Extracción de Condiciones Lógicas ($P$):**
   $$\forall e \in E_{LEL} \Rightarrow \exists P_e \in P$$
   donde $P_e$ captura la definición verificable de la respuesta comportamental del estado $e$ (ej. $P_{\text{Saldo positivo}} \iff (\text{Saldo} \ge 0)$).
4. **Regla 4 — Restricción Formal de Relaciones por Condiciones:**
   $$\forall r \in R,\; (\text{mención}(e, v) \land e \in E_{LEL}) \Rightarrow \langle c_1, r, c_2 \rangle \text{ RESTRICTED BY } P_e \quad (\text{notación } \langle c_1, r, c_2 \rangle \mid P_e)$$

### Ejemplo Canónico de Referencia (Dominio Bancario — Caso de Verificación)
- **LEL de entrada:**
  - `Sujeto`: **Cliente** — *El cliente abre una cuenta. El cliente retira dinero de la cuenta.*
  - `Objeto`: **Cuenta** — *El banco calcula interés para la cuenta.*
  - `Verbo`: **Retirar** — *El banco reduce el saldo de la cuenta. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.*
  - `Estado`: **Saldo positivo** — *El saldo es mayor o igual a cero.*
- **Salida Formal generada y verificada en `tests/test_methodology_compliance.py`:**
  - $C = \{\text{Cliente}, \text{Cuenta}\}$
  - $R$: $(\text{Cliente}) \xrightarrow{\text{Retirar}} (\text{Cuenta})$
  - $P$: $P_{\text{Saldo positivo}} \iff (\text{Saldo} \ge 0)$
  - **Tupla restringida:** `<Cliente, Retirar, Cuenta> RESTRICTED BY [Saldo positivo]`

---

## 9. Modelo de Datos Relacional (`app/models.py`)

El esquema implementado en `app/models.py` soporta el flujo completo (`domain_projects`, `users`, `raw_requirements`, `kernel_sentences`, `lel_symbols`, `lel_behavioral_responses`, `formal_rules`, `formal_knowledge_snapshots`, `review_comments`, `sus_evaluations`), con actualización incremental segura en `init_db()`:

```mermaid
erDiagram
    DOMAIN_PROJECTS ||--o{ RAW_REQUIREMENTS : "delimita"
    RAW_REQUIREMENTS ||--o{ KERNEL_SENTENCES : "se descompone en"
    KERNEL_SENTENCES ||--o{ LEL_BEHAVIORAL_RESPONSES : "fundamenta (Guideline 1)"
    LEL_SYMBOLS ||--o{ LEL_BEHAVIORAL_RESPONSES : "posee"
    KERNEL_SENTENCES ||--o{ FORMAL_RULES : "deriva"
    USERS ||--o{ REVIEW_COMMENTS : "revisa (Peer Review)"
    DOMAIN_PROJECTS ||--o{ SUS_EVALUATIONS : "evalúa usabilidad"
```

---

## 10. Referencias Bibliográficas Clave

- Antonelli, L., Lezoche, M., & Delle Ville, J. *A Method to obtain a Knowledge Representation from a Natural Language Specification of the Domain using the Glossary LEL*. LIFIA-UNLP / Université de Lorraine.
- Antonelli, L. et al. (2021). *Specification Cases: a lightweight approach based on Natural Language*. WER.
- Antonelli, L. et al. (2022). *A Collaborative Approach to specify Kernel Sentences using Natural Language*. WER.
- Berry, D., Kamsties, E., & Krieger, M. (2003). *From Contract Drafting to Software Specification: Linguistic Sources of Ambiguity*.
- Boehm, B. W. (1997). *Software Engineering*. IEEE CS Press.
- Brooke, J. (1996). *SUS — A quick and dirty usability scale*.
- Chomsky, N. (1975). *The Logical Structure of Linguistic Theory*.
- Cysneiros, L. M., & Leite, J. C. S. P. (2001). *Using the Language Extended Lexicon to Support Non-Functional Requirements Elicitation*. WER.
- Harris, Z. S. (1957). *Co-occurrence and transformation in linguistic structure*. Language, 33(3).
- Leite, J. C. S. P., & Franco, A. P. M. (1993). *A Strategy for Conceptual Model Acquisition*. IEEE RE.
- McLellan, S., Muddimer, A., & Peres, S. C. (2012). *The effect of experience on System Usability Scale ratings*. JUS.
- Panigo, A., & Petkoff Bankoff, K. (2025). *Aplicación para la Asistencia en la Elicitación y en la Especificación de Requerimientos basada en Inteligencia Artificial*. UNLP.
- Pohl, K. (1993). *The Three Dimensions of Requirements Engineering*. CAiSE.
