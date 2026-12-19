# Sistema de Ingeniería de Requerimientos Asistido por IA (Strict Pipeline)

Sistema 100% Open Source y local para la elicitación, validación lingüística, construcción del **Léxico Extendido del Lenguaje (LEL)**, validación colaborativa (**Peer Review + SUS**) y **extracción formal de conocimiento** a partir de **Oraciones Nucleares (*Kernel Sentences*)**:

$$\text{Conocimiento del Dominio (LN)} \longrightarrow \text{Kernel Sentences (KS)} \longrightarrow \text{Léxico Extendido del Lenguaje (LEL)} \longrightarrow \text{Base de Conocimiento Formal } \langle C, R, P \rangle$$

---

## 1. Alcance, Marco Metodológico y Delimitaciones

El sistema implementa una arquitectura liviana en Python (`FastAPI` + `spaCy` + `NLTK` + `gensim` + `PlantUML`) con interfaz `Vue 3 + TypeScript + Tauri v2`, alineada con el marco teórico de **Oraciones Nucleares** (Harris, 1957; Chomsky, 1975), **LEL** (Leite & Franco, 1993) y **extracción formal de conocimiento** (Antonelli et al., 2021, 2022).

### Delimitaciones Explícitas
- **Dominio primero, sin contaminación técnica:** El LEL formaliza exclusivamente el vocabulario del dominio del problema sin introducir decisiones prematuras de diseño o implementación.
- **Semi-automatización con árbitro NLP bloqueante:** El filtro algorítmico NLP rechaza automáticamente oraciones con defectos sintácticos antes de la revisión humana, pero **nunca inventa información faltante** (p. ej., ante voz pasiva sin agente como *"La cuenta es abierta"*, exige que el experto del dominio recupere el agente).
- **Rol acotado del LLM local (Ollama):** Ollama (`llama3.1` / `qwen2.5`) es un asistente opcional de borrador y descomposición; **no valida ni aprueba** requisitos. Toda oración pasa por las reglas deterministas de NLP y validación humana.
- **Idioma y modelos requeridos:** El motor NLP está diseñado para **español** y requiere `spaCy` (`es_core_news_lg`) y `NLTK` (`wordnet` + `omw-1.4`) para ejecutar POS tagging, dependency parsing y desambiguación lexical (WSD) reales. Sin ellos opera únicamente en modo degradado de respaldo.
- **Fuera de alcance:** No utiliza motores pesados de investigación (Stanford CoreNLP, SVM-Light-TK, SRL profundo), no sustituye las entrevistas con *stakeholders* y no genera código fuente de la aplicación destino.

> **Estado de implementación:** Todas las fases del [`PLAN_DESARROLLO.md`](./docs/PLAN_DESARROLLO.md) (Fases 0 a 5) están implementadas y verificadas: entorno NLP real (`es_core_news_lg` + `WordNet/omw-1.4`), **6 reglas algorítmicas NLP**, **6 Guidelines (1–6)**, curación LEL con **8 preguntas guía** y **WSD**, **Reglas Formales 1–4** (`<c_1, r, c_2> RESTRICTED BY [Estado]`), validación colaborativa (roles + *Peer Review*) y evaluación psicométrica **SUS** (**50 tests backend** + **8 tests frontend** en verde).

---

## 2. Estructura del Proyecto

```text
requeriments-validation/
├── .antigravity/
│   ├── rule.MD                      # Reglas arquitectónicas, metodológicas y delimitaciones
│   └── rules.md                     # Copia sincronizada de las reglas del pipeline
├── app/
│   ├── __init__.py
│   ├── main.py                      # API REST en FastAPI con endpoints del pipeline
│   ├── models.py                    # Modelos SQLAlchemy (PostgreSQL / SQLite)
│   └── services/
│       ├── __init__.py
│       ├── nlp_validator.py         # Filtro sintáctico con spaCy (Oraciones Nucleares, Reglas NLP 1–5)
│       ├── llm_extractor.py         # Asistente opcional Ollama (JSON) + fallback determinístico
│       ├── lel_builder.py           # Construcción del LEL, preguntas guía, WSD (Regla NLP 6) y LSA
│       ├── formal_rules.py          # Auditoría Guidelines 1–6 + WSD, Reglas Formales 1–4 y PlantUML
│       └── sus_service.py           # Cuestionario SUS (10 ítems), fórmula Brooke y grados McLellan
├── bruno/                           # Colección lista para abrir en Bruno API Client
│   ├── bruno.json
│   ├── environments/
│   │   └── local.bru
│   └── 01-health.bru ... 18-update-lel-wsd.bru
├── docs/                            # Documentación técnica, plan de desarrollo y OpenAPI
│   ├── ARQUITECTURA_Y_METODOLOGIA.md
│   ├── PLAN_DESARROLLO.md           # Plan paso a paso por fases con criterios de aceptación
│   ├── GUIA_BRUNO_API.md
│   └── openapi.json
├── frontend/                        # Aplicación Vue 3 + TypeScript + Pinia + Tauri v2 (pnpm)
│   ├── .npmrc                       # Endurecimiento de seguridad (ignore-scripts=true, engine-strict=true)
│   ├── Dockerfile                   # Build Web multi-etapa con corepack + pnpm y Nginx
│   ├── package.json                 # Scripts Web y Desktop (bloquea ejecución accidental de npm/yarn)
│   ├── src/                         # Vistas del Strict Pipeline, store Pinia y cliente API
│   └── src-tauri/                   # Configuración nativa de escritorio con Tauri v2
├── tests/                           # Suite de pruebas unitarias, integración y E2E (50 tests pytest)
│   ├── test_pipeline.py             # Casos base de regresión (agrícola y bancario)
│   ├── test_methodology_compliance.py # Cumplimiento completo Fases 0–4 y caso bancario Sec. 5.2
│   ├── test_llm_extractor.py
│   ├── test_lel_builder.py
│   ├── test_formal_rules.py
│   ├── test_main.py
│   └── test_e2e_web_backend.py
├── .gitignore                       # Exclusiones de seguridad y artefactos temporales para GitHub
├── Dockerfile                       # Imagen de contenedor para la API FastAPI + NLP
├── docker-compose.yml               # Orquestación completa: PostgreSQL + API + Ollama + Frontend
├── .env.example                     # Variables de entorno (OLLAMA_URL, OLLAMA_MODEL, DATABASE_URL)
├── pyproject.toml                   # Configuración de pytest, Pyrefly y Pyright
└── requirements.txt                 # Dependencias fijadas del proyecto
```

---

## 3. Levantar Todo con Docker y LLM Local (Recomendado)

El proyecto incluye [`Dockerfile`](./Dockerfile), [`frontend/Dockerfile`](./frontend/Dockerfile) y [`docker-compose.yml`](./docker-compose.yml) listos para levantar **todo el ecosistema en un solo comando**: PostgreSQL 16, API FastAPI con `spaCy (es_core_news_lg)` + `NLTK (WordNet + OMW)`, Ollama con descarga automática del modelo LLM y Frontend Vue 3 servido por Nginx.

### Requisitos previos
- **Docker** y **Docker Compose v2** (`docker compose version`).
- Conexión a internet en el primer build para descargar `es_core_news_lg` (~568 MB), corpus `wordnet`/`omw-1.4` y el modelo LLM de Ollama (`llama3.1` o `qwen2.5`).

### Paso 1: Crear el archivo `.env` desde la plantilla
Desde la raíz del repositorio:
```bash
cp .env.example .env
```

Si deseas cambiar el modelo LLM o las credenciales de PostgreSQL, edita `.env`:
```env
OLLAMA_MODEL=llama3.1          # o qwen2.5
POSTGRES_USER=req_user
POSTGRES_PASSWORD=req_password
POSTGRES_DB=req_validation
```
> **Nota:** `docker-compose.yml` resuelve automáticamente los hostnames internos `db` y `ollama` e interpola las credenciales `POSTGRES_*`; no necesitas configurar `DATABASE_URL` ni `OLLAMA_URL` para Docker.

### Paso 2: Construir las imágenes y levantar los servicios
```bash
docker compose up -d --build
```

¿Qué ocurre automáticamente durante este comando?
1. **`db` (PostgreSQL 16):** Inicia en el puerto `5432` con volumen persistente (`postgres_data`) y healthcheck `pg_isready`.
2. **`ollama` + `ollama-pull`:** Levanta el servidor local de Ollama en el puerto `11434` con volumen persistente (`ollama_data`) y descarga automáticamente el modelo definido en `OLLAMA_MODEL`.
3. **`api` (FastAPI + NLP):** Construye la imagen instalando `wordnet`, `omw-1.4` (en `/usr/local/share/nltk_data`) y `es_core_news_lg`, ejecuta toda la suite `pytest -v` durante el build y expone la API en `http://localhost:8000` (con actualización incremental automática del esquema en `init_db()`).
4. **`frontend` (Vue 3 + TS + Nginx):** Compila el frontend con `pnpm`, ejecuta la suite completa de Vitest durante el build y publica la aplicación Web en `http://localhost:5173`.

### Paso 3: Monitorear el arranque y la descarga del modelo LLM
Comprueba el estado de salud de los contenedores:
```bash
docker compose ps
```
Para seguir el progreso de descarga del modelo en Ollama (solo tarda en la primera ejecución; luego queda cacheado en `ollama_data`):
```bash
docker compose logs -f ollama-pull
```

### Paso 4: Verificar que el sistema está operativo en modo NLP completo
Verifica la salud del backend y confirma que `spaCy (es_core_news_lg)` y `WordNet` están activos (`"nlp_mode": "full"`):
```bash
curl http://localhost:8000/health
```

### Paso 5: Acceder a las interfaces
- **Aplicación Web (Vue 3):** `http://localhost:5173`
- **API REST Base:** `http://localhost:8000`
- **Documentación Interactiva Swagger UI:** `http://localhost:8000/docs`
- **Documentación ReDoc:** `http://localhost:8000/redoc`

### Comandos útiles de operación y mantenimiento en Docker
- **Ver logs de la API o del Frontend:**
  ```bash
  docker compose logs -f api
  docker compose logs -f frontend
  ```
- **Ejecutar la suite completa de pruebas del backend dentro del contenedor:**
  ```bash
  docker compose exec api pytest -v
  ```
- **Detener los servicios conservando datos (BD y modelo Ollama):**
  ```bash
  docker compose down
  ```
- **Reinicio limpio desde cero (borra la base de datos `postgres_data` y la caché de modelos `ollama_data`):**
  ```bash
  docker compose down -v
  docker compose up -d --build
  ```

---

## 4. Instalación Manual sin Docker (Entorno Virtual Local)

### Paso 1: Crear el entorno virtual e instalar dependencias
```bash
python3 -m venv .venv
source .venv/bin/activate
.venv/bin/pip install -r requirements.txt
```

### Paso 2: Instalar modelos lingüísticos NLP (Requeridos para modo completo)
Para que el analizador ejecute POS tagging, dependency parsing (`ROOT`, `nsubj`, `auxpass`, `neg`) y desambiguación lexical (WSD) reales en español —y no solo el modo degradado de respaldo— instala:

1. **Modelo de spaCy en español (`es_core_news_lg`):**
   ```bash
   .venv/bin/python -m spacy download es_core_news_lg
   ```
2. **Corpus WordNet multilingüe en NLTK (`wordnet` + `omw-1.4`):**
   ```bash
   .venv/bin/python -c "import nltk; nltk.download('wordnet'); nltk.download('omw-1.4')"
   ```

### Paso 3 (Opcional): Servidor local Ollama (`llama3.1` o `qwen2.5`)
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.1
ollama serve
```
Si Ollama no está disponible, `llm_extractor.py` utiliza automáticamente el extractor determinístico local.

---

## 5. Ejecución de Pruebas (`pytest`)

```bash
.venv/bin/pytest -v
```

---

## 6. Iniciar el Servidor FastAPI (Modo Local)

```bash
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- **API Base URL:** `http://localhost:8000`
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

---

## 7. Uso Paso a Paso en Bruno

La colección nativa de **Bruno** en [`bruno/`](./bruno) contiene las **18 peticiones** ordenadas del flujo secuencial (`01-health.bru` a `18-update-lel-wsd.bru`).

1. Abre **Bruno** → **Open Collection** → selecciona `bruno/`.
2. Selecciona el entorno **`local`** (`baseUrl = http://localhost:8000`, `requirementId = 1`, `ksId = 1`, `symbolId = 1`, `projectId = 1`).
3. Ejecuta secuencialmente `01` → `18`. Ver ejemplos detallados de entrada/salida en [`docs/GUIA_BRUNO_API.md`](./docs/GUIA_BRUNO_API.md).

---

## 8. Frontend en Vue 3 + TypeScript (Web y Escritorio Tauri v2 con `pnpm`)

El directorio `./frontend` implementa el flujo secuencial de 4 etapas (`0. Dominio → 1. Kernel Sentences → 2. Léxico LEL → 3. Base Formal & UML`).

### Seguridad de Dependencias (`pnpm` obligatorio)
El uso de `npm` y `yarn` está bloqueado mediante `preinstall` y `.npmrc` (`ignore-scripts=true`, `engine-strict=true` y `onlyBuiltDependencies`).

```bash
cd frontend
pnpm install
pnpm run dev           # Modo Web en http://localhost:5173
pnpm run desktop:dev   # Modo Escritorio con Tauri v2 (requiere Rust + WebKitGTK)
pnpm run desktop:build # Instalador nativo (.deb / .AppImage / .exe / .dmg)
```

---

## 9. Documentación del Proyecto

- [**Arquitectura, Metodología, Delimitaciones y Reglas Formales**](./docs/ARQUITECTURA_Y_METODOLOGIA.md)
- [**Plan de Desarrollo Paso a Paso (Hoja de Ruta Completa)**](./docs/PLAN_DESARROLLO.md)
- [**Guía Detallada de Bruno y Casos de Prueba API**](./docs/GUIA_BRUNO_API.md)
- [**Especificación OpenAPI 3.1 (`openapi.json`)**](./docs/openapi.json)
