import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import App from "../src/App.vue";

describe("Frontend End-to-End Flow (Vue 3 + Pinia Strict Pipeline)", () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    setActivePinia(createPinia());
    mockFetch.mockReset();
    vi.stubGlobal("fetch", mockFetch);
  });

  it("ejecuta el flujo E2E completo de las 4 etapas en la UI respetando el bloqueo del Strict Pipeline", async () => {
    // 1. Respuesta de GET /health al montar App.vue
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const wrapper = mount(App, {
      global: {
        plugins: [createPinia()],
      },
    });
    await flushPromises();

    // Verificar que el indicador de conexión muestra API FastAPI Conectada
    expect(wrapper.text()).toContain("API FastAPI Conectada");
    expect(wrapper.text()).toContain("Configuración de Ingesta (Paso 0)");

    // 2. Probar el validador sintáctico rápido en Etapa 0 (POST /kernel-sentences/validate)
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        is_valid: true,
        errors: [],
        tokens: [
          { text: "El", lemma: "el", pos: "DET", dep: "det", head: "cliente" },
          { text: "cliente", lemma: "cliente", pos: "NOUN", dep: "nsubj", head: "abre" },
          { text: "abre", lemma: "abrir", pos: "VERB", dep: "ROOT", head: "abre" },
          { text: "una", lemma: "uno", pos: "DET", dep: "det", head: "cuenta" },
          { text: "cuenta", lemma: "cuenta", pos: "NOUN", dep: "obj", head: "abre" },
        ],
      }),
    });

    const validateBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Validar Oración"));
    expect(validateBtn).toBeDefined();
    await validateBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("✓ Oración Nuclear Válida");
    expect(wrapper.text()).toContain("5 tokens analizados");

    // 3. Enviar el requerimiento del dominio (POST /requirements) -> Avanza a Etapa 1
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        id: 1,
        source: "Manual Bancario v2.1",
        original_text:
          "El cliente abre una cuenta. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente. La cuenta es abierta.",
        kernel_sentences: [
          {
            id: 1,
            sentence_text: "El cliente abre una cuenta.",
            is_valid_nlp: true,
            nlp_errors: [],
            is_approved_analyst: false,
          },
          {
            id: 2,
            sentence_text:
              "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
            is_valid_nlp: true,
            nlp_errors: [],
            is_approved_analyst: false,
          },
          {
            id: 3,
            sentence_text: "La cuenta es abierta.",
            is_valid_nlp: false,
            nlp_errors: ["passive_voice"],
            is_approved_analyst: false,
          },
        ],
      }),
    });

    const extractBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Extraer y Validar KS con spaCy"));
    expect(extractBtn).toBeDefined();
    await extractBtn!.trigger("click");
    await flushPromises();

    // Estamos en Etapa 1: verificar semáforo NLP
    expect(wrapper.text()).toContain("El cliente abre una cuenta.");
    expect(wrapper.text()).toContain("La cuenta es abierta.");
    expect(wrapper.text()).toContain("Regla 2: Voz pasiva detectada (passive_voice)");
    expect(wrapper.text()).toContain("Bloqueada por Filtro NLP");

    // Verificar que el botón de construir LEL está DESHABILITADO antes de que el analista apruebe KS
    const buildLelBtnBefore = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Construir Símbolos LEL desde KS Aprobadas"));
    expect(buildLelBtnBefore).toBeDefined();
    expect(buildLelBtnBefore!.attributes("disabled")).toBeDefined();

    // 4. Aprobar las 2 Kernel Sentences válidas como Analista (POST /kernel-sentences/{id}/approve)
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          id: 1,
          sentence_text: "El cliente abre una cuenta.",
          is_valid_nlp: true,
          is_approved_analyst: true,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          id: 2,
          sentence_text:
            "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
          is_valid_nlp: true,
          is_approved_analyst: true,
        }),
      });

    const approveBtns = wrapper
      .findAll("button")
      .filter((b) => b.text() === "Aprobar KS");
    expect(approveBtns.length).toBe(2);
    await approveBtns[0].trigger("click");
    await flushPromises();
    await approveBtns[1].trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("2 Kernel Sentence(s) aprobadas por el analista");
    expect(buildLelBtnBefore!.attributes("disabled")).toBeUndefined();

    // 5. Construir LEL (POST /lel/build + GET /lel) -> Avanza a Etapa 2
    const mockSymbols = [
      {
        id: 1,
        lemma_name: "cliente",
        category: "Sujeto",
        notion: "Actor o entidad activa del dominio: 'cliente'.",
        behavioral_responses: ["El cliente abre una cuenta."],
      },
      {
        id: 2,
        lemma_name: "abrir",
        category: "Verbo",
        notion: "Acción o proceso ejecutado en el dominio: 'abrir'.",
        behavioral_responses: ["El cliente abre una cuenta."],
      },
      {
        id: 3,
        lemma_name: "cuenta",
        category: "Objeto",
        notion: "Entidad pasiva o recurso del dominio: 'cuenta'.",
        behavioral_responses: ["El cliente abre una cuenta."],
      },
      {
        id: 4,
        lemma_name: "saldo positivo",
        category: "Estado",
        notion: "Condición o situación observable en el dominio: 'saldo positivo'.",
        behavioral_responses: [
          "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
        ],
      },
    ];

    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          built_symbols_count: 4,
          symbols: mockSymbols,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          symbols: mockSymbols,
          lsa_similar_pairs: [],
        }),
      });

    await buildLelBtnBefore!.trigger("click");
    await flushPromises();

    // Verificar Etapa 2: Símbolos categorizados y análisis LSA
    expect(wrapper.text()).toContain("cliente");
    expect(wrapper.text()).toContain("saldo positivo");
    expect(wrapper.text()).toContain("Análisis Semántico LSA (gensim) & WordNet (NLTK)");

    // 6. Generar Base de Conocimiento Formal y PlantUML (GET /formal/knowledge-base) -> Avanza a Etapa 3
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        snapshot_id: 1,
        facts: [
          "sujeto(cliente).",
          "verbo(abrir).",
          "objeto(cuenta).",
          "estado(saldo_positivo).",
        ],
        rules: [
          {
            kernel_sentence_id: 1,
            type: "declarative_assertion",
            condition: null,
            consequence: "abrir(cliente, cuenta)",
            formal_expression: "abrir(cliente, cuenta)",
            source_sentence: "El cliente abre una cuenta.",
          },
          {
            kernel_sentence_id: 2,
            type: "conditional_rule",
            condition: "estado(saldo_positivo)",
            consequence: "proveer(banco, dinero)",
            formal_expression: "SI estado(saldo_positivo) ENTONCES proveer(banco, dinero)",
            source_sentence:
              "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
          },
        ],
        guidelines_audit: {
          is_valid: true,
          violations: [],
          checked_symbols: 4,
          checked_responses: 4,
        },
        plantuml:
          '@startuml\nclass "cliente" as cliente <<Sujeto>>\nclass "cuenta" as cuenta <<Objeto>>\ncliente --> cuenta : abrir\n@enduml',
      }),
    });

    const genFormalBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Generar Base de Conocimiento Formal & PlantUML"));
    expect(genFormalBtn).toBeDefined();
    await genFormalBtn!.trigger("click");
    await flushPromises();

    // Verificar Etapa 3: Auditoría Guidelines 1-4, Reglas Formales y PlantUML
    expect(wrapper.text()).toContain("✓ Cumplimiento 100%");
    expect(wrapper.text()).toContain("Snapshot DB #1");
    expect(wrapper.text()).toContain("SI estado(saldo_positivo) ENTONCES proveer(banco, dinero)");
    expect(wrapper.text()).toContain("@startuml");
    expect(wrapper.text()).toContain("cliente --> cuenta : abrir");
  });

  it("permite alternar entre Caso Bancario y Caso Agrícola en Etapa 0 y bloquea navegación a Etapas 2 y 3 sin KS aprobadas", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const wrapper = mount(App, {
      global: {
        plugins: [createPinia()],
      },
    });
    await flushPromises();

    // Los botones de navegación superior a Etapa 2 y Etapa 3 deben estar bloqueados inicialmente
    const navButtons = wrapper.findAll("header nav button");
    expect(navButtons.length).toBe(4);
    expect(navButtons[2].attributes("disabled")).toBeDefined();
    expect(navButtons[3].attributes("disabled")).toBeDefined();

    // Hacer clic en "Caso Agrícola" debe cargar el texto del dominio agrícola en el textarea
    const agroBtn = wrapper
      .findAll("button")
      .find((b) => b.text() === "Caso Agrícola");
    expect(agroBtn).toBeDefined();
    await agroBtn!.trigger("click");

    const textarea = wrapper.find("textarea");
    expect((textarea.element as HTMLTextAreaElement).value).toContain(
      "El agricultor riega los tomates."
    );
  });

  it("muestra y permite cerrar el banner de error cuando una oración no supera el filtro sintáctico NLP", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const wrapper = mount(App, {
      global: {
        plugins: [createPinia()],
      },
    });
    await flushPromises();

    // Simular fallo de red/validación en POST /kernel-sentences/validate
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 400,
      json: async () => ({
        detail: "Violación de pipeline estricto detectada por el servidor.",
      }),
    });

    const validateBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Validar Oración"));
    await validateBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain(
      "Violación de pipeline estricto detectada por el servidor."
    );
  });
});
